"""Model judgment combined with computed features (M10 behind M9).

The model scores under the rubric; the final score is a weighted mean with the score computed from
features. An abstention is never overridden. An unusable answer is retried once, and when the model
cannot be used at all the score comes from the features alone, with low confidence.
"""

import logging
import time
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import httpx2
from pydantic import ValidationError

from src.models import Call, Claim, DimensionScore, EvidenceItem, Idea
from src.rubrics import Rubric
from src.text import matching_words, sanitise, terms, tokens_estimate
from src.tools import Toolbox, clip, elapsed_ms

log = logging.getLogger("validators")

FALLBACK_MODEL = "features-fallback@v1"
FALLBACK_MAX_CONFIDENCE = 0.4
ATTEMPTS = 2


class InvalidAnswer(Exception):
    """The scorer gave nothing that can be used."""


@dataclass(frozen=True)
class Judgment:
    score: DimensionScore
    claim: Claim | None


class Judge:
    def __init__(self, toolbox: Toolbox, idea: Idea, model_weight: float) -> None:
        self.toolbox = toolbox
        self.idea = idea
        self.model_weight = model_weight

    def __call__(
        self,
        rubric: Rubric,
        evidence: Sequence[EvidenceItem],
        features: dict[str, Any],
        feature_score: float,
    ) -> Judgment:
        if not evidence:
            return self._abstain(rubric, features, "No relevant evidence was found.", "none")
        try:
            answer = self._ask(rubric, evidence, features)
        except InvalidAnswer as error:
            return self._fallback(rubric, evidence, features, feature_score, str(error))
        if answer.abstained or answer.score is None:
            reason = sanitise(answer.reason)[0] or "The model could not score from this evidence."
            return self._abstain(rubric, features, reason, answer.model)
        blended = self.model_weight * answer.score + (1 - self.model_weight) * feature_score
        reason = sanitise(answer.reason)[0]
        return self._scored(
            rubric,
            score=round(min(5.0, max(0.0, blended)), 1),
            confidence=answer.confidence,
            evidence_ids=answer.evidence_ids,
            features=features | {"model_score": answer.score, "feature_score": feature_score},
            reason=reason,
            model=answer.model,
            claim=reason or self._grounded_claim(evidence),
        )

    def _ask(
        self, rubric: Rubric, evidence: Sequence[EvidenceItem], features: dict[str, Any]
    ) -> DimensionScore:
        body = {
            "rubric": rubric.model_dump(mode="json"),
            "idea": f"{self.idea.title}. {self.idea.description}"[:4000],
            "evidence": [
                {"evidence_id": e.evidence_id, "quote": e.quote[:4000], "source": e.source}
                for e in evidence[:20]
            ],
            "features": features,
        }
        if self.toolbox.run_id:
            body["run_id"] = self.toolbox.run_id
        given = {item.evidence_id for item in evidence}
        problem = ""
        for attempt in range(ATTEMPTS):
            call = Call(
                agent=self.toolbox.agent,
                kind="llm_call",
                tool="score",
                input=clip(body),
                retries=attempt,
            )
            call.tokens_in = tokens_estimate(call.input)
            started = time.perf_counter()
            try:
                response = self.toolbox.client.post(
                    f"{self.toolbox.endpoints.scorer}/score",
                    json=body,
                    timeout=self.toolbox.endpoints.scorer_timeout,
                )
            except httpx2.HTTPError as error:
                # Unreachable or too slow: asking again would only double the wait
                self._record(call, started, error=f"{type(error).__name__}: {error}")
                raise InvalidAnswer(f"scorer unreachable ({type(error).__name__})") from error
            if response.status_code == 502:
                # The scorer has already retried and tried its own fallback model
                self._record(call, started, error="scorer answered 502")
                raise InvalidAnswer("no model behind the scorer answered")
            try:
                answer = self._parse(response, rubric, given)
            except InvalidAnswer as error:
                problem = str(error)
                self.toolbox.metrics.add("invalid_outputs")
                self._record(call, started, output=response.text, error=problem)
                continue
            call.model = answer.model
            self._record(call, started, output=response.text)
            return answer
        raise InvalidAnswer(problem)

    @staticmethod
    def _parse(response: httpx2.Response, rubric: Rubric, given: set[str]) -> DimensionScore:
        if response.status_code != 200:
            raise InvalidAnswer(f"scorer answered {response.status_code}")
        try:
            answer = DimensionScore.model_validate_json(response.content)
        except ValidationError as error:
            raise InvalidAnswer("scorer answer does not match the schema") from error
        if answer.dimension != rubric.dimension:
            raise InvalidAnswer("scorer answered for another dimension")
        if answer.abstained:
            return answer
        if answer.score is None:
            raise InvalidAnswer("scorer gave neither a score nor an abstention")
        if not answer.evidence_ids or not set(answer.evidence_ids) <= given:
            raise InvalidAnswer("scorer cited missing or unknown evidence ids")
        return answer

    def _record(self, call: Call, started: float, output: str = "", error: str = "") -> None:
        call.latency_ms = elapsed_ms(started)
        call.output = clip(output)
        call.tokens_out = tokens_estimate(call.output)
        call.error = error[:300] or None
        self.toolbox.add(call)

    def _fallback(
        self,
        rubric: Rubric,
        evidence: Sequence[EvidenceItem],
        features: dict[str, Any],
        feature_score: float,
        problem: str,
    ) -> Judgment:
        self.toolbox.metrics.add("fallbacks")
        log.warning("%s: feature fallback for %s: %s", self.toolbox.agent, rubric.label, problem)
        self.toolbox.add(
            Call(
                agent=self.toolbox.agent,
                kind="tool_call",
                tool="feature_fallback",
                input=clip(features),
                output=str(feature_score),
                model=FALLBACK_MODEL,
                error=problem,
            )
        )
        cited = [item.evidence_id for item in evidence]
        claim = self._grounded_claim(evidence)
        return self._scored(
            rubric,
            score=feature_score,
            confidence=round(min(FALLBACK_MAX_CONFIDENCE, 0.2 + 0.05 * len(cited)), 2),
            evidence_ids=cited,
            features=features | {"feature_score": feature_score},
            reason=(
                "The model could not be used, so this comes from computed features only. "
                f"{claim} [{', '.join(cited)}]"
            ),
            model=FALLBACK_MODEL,
            claim=claim,
        )

    def _grounded_claim(self, evidence: Sequence[EvidenceItem]) -> str:
        """A statement made only of words the evidence itself uses, so it can be checked."""
        idea = terms(self.idea.title, self.idea.description)
        shared = matching_words(idea, (f"{item.name} {item.quote}" for item in evidence))
        return f"Related sources mention {', '.join(shared) or 'this topic'}."

    def _scored(
        self,
        rubric: Rubric,
        *,
        score: float,
        confidence: float,
        evidence_ids: list[str],
        features: dict[str, Any],
        reason: str,
        model: str,
        claim: str,
    ) -> Judgment:
        self.toolbox.metrics.add("scores")
        return Judgment(
            DimensionScore(
                dimension=rubric.dimension,
                score=score,
                confidence=confidence,
                evidence_ids=evidence_ids,
                features=features,
                reason=reason,
                rubric_version=rubric.label,
                model=model,
                abstained=False,
            ),
            Claim(dimension=rubric.dimension, claim=claim, evidence_ids=evidence_ids),
        )

    def _abstain(
        self, rubric: Rubric, features: dict[str, Any], reason: str, model: str
    ) -> Judgment:
        self.toolbox.metrics.add("abstentions")
        score = DimensionScore(
            dimension=rubric.dimension,
            score=None,
            confidence=0.0,
            evidence_ids=[],
            features=features,
            reason=reason,
            rubric_version=rubric.label,
            model=model,
            abstained=True,
        )
        return Judgment(score, None)
