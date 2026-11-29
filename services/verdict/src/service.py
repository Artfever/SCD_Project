"""Turn a request into a verdict record: penalties, decision, stability and options."""

from src import analysis
from src.config import Config
from src.engine import Case, decide
from src.models import (
    DIMENSIONS,
    Change,
    Dimension,
    DimensionScore,
    EvidenceRef,
    Penalty,
    Thresholds,
    Verdict,
    VerdictRequest,
    Versions,
)

ENGINE_VERSION = "m11@v1"


class ChangeError(ValueError):
    """The requested what-if cannot be applied."""


def apply_challenge(
    request: VerdictRequest, config: Config
) -> tuple[list[DimensionScore], list[Penalty]]:
    """Lower the scores for objections the critic accepted. Unsupported ones are discarded."""
    rules = config.challenge
    by_dimension = {score.dimension: score for score in request.scores}
    scores, penalties = [], []
    for dimension in DIMENSIONS:
        score = by_dimension[dimension]
        # The same claim raised twice is still one objection
        claims = list(
            dict.fromkeys(
                o.claim
                for o in request.objections
                if o.dimension == dimension and o.supported and o.evidence_ids
            )
        )
        if score.score is None or not claims:
            scores.append(score)
            continue
        lower = min(rules.score_penalty * len(claims), rules.max_score_penalty, score.score)
        less_sure = min(rules.confidence_penalty * len(claims), score.confidence)
        penalties.append(
            Penalty(
                dimension=dimension,
                score_penalty=round(lower, 2),
                confidence_penalty=round(less_sure, 2),
                claims=claims,
            )
        )
        scores.append(
            score.model_copy(
                update={
                    "score": round(score.score - lower, 2),
                    "confidence": round(score.confidence - less_sure, 4),
                }
            )
        )
    return scores, penalties


def cited_evidence(request: VerdictRequest, scores: list[DimensionScore]) -> list[EvidenceRef]:
    cited = {i for score in scores if not score.abstained for i in score.evidence_ids}
    # One entry per id, in the order given
    return list({i.evidence_id: i for i in request.evidence if i.evidence_id in cited}.values())


def build_case(request: VerdictRequest, scores: list[DimensionScore]) -> Case:
    """Only evidence that a score actually cites counts towards the evidence gate."""
    used = cited_evidence(request, scores)
    facts = request.facts
    return Case(
        scores={score.dimension: score.score for score in scores},
        confidences={s.dimension: 0.0 if s.abstained else s.confidence for s in scores},
        sources=len({item.card_id for item in used}),
        platforms=len({item.source for item in used}),
        estimated_hours=facts.estimated_hours,
        available_hours=facts.available_hours,
        blockers=tuple(facts.blockers),
        duplicate=facts.duplicate.name if facts.duplicate else None,
    )


def evaluate(request: VerdictRequest, config: Config) -> Verdict:
    scores, penalties = apply_challenge(request, config)
    case = build_case(request, scores)
    weights = config.weights[request.goal]
    decision = decide(case, weights, config)
    stability = analysis.sensitivity(case, weights, config)
    return Verdict(
        idea_id=request.idea_id,
        version=request.version,
        run_id=request.run_id,
        goal=request.goal,
        verdict=decision.verdict,
        stability="BORDERLINE" if stability.flipped else "STABLE",
        score=decision.score,
        confidence=decision.confidence,
        gates=decision.gates,
        reason=decision.reason,
        missing=list(decision.missing),
        weights=weights,
        thresholds=Thresholds(
            T_go=config.thresholds.t_go,
            T_no=config.thresholds.t_no,
            floor=config.thresholds.floor,
        ),
        scores=scores,
        evidence=cited_evidence(request, scores),
        facts=request.facts,
        weakest_dimension=decision.weakest,
        what_would_make_go=analysis.what_would_make_go(case, weights, config),
        flips_if=analysis.flips_if(case, weights, config),
        sensitivity=stability,
        challenge=penalties,
        versions=Versions(
            engine=ENGINE_VERSION,
            rubrics=",".join(sorted({score.rubric_version for score in request.scores})),
            profile_weights=f"w{config.version}",
        ),
    )


def apply_change(request: VerdictRequest, change: Change) -> VerdictRequest:
    """A copy of the request with the hypothetical change made."""
    facts = {}
    if change.available_hours is not None:
        facts["available_hours"] = change.available_hours
    if change.estimated_hours is not None:
        facts["estimated_hours"] = change.estimated_hours
    updated = request.model_copy(
        update={
            "facts": request.facts.model_copy(
                update=facts | ({"blockers": []} if change.clear_blockers else {})
            )
        }
    )
    if change.dimension is None:
        return updated
    return updated.model_copy(
        update={"scores": [_changed(s, change.dimension, change.score) for s in updated.scores]}
    )


def _changed(score: DimensionScore, dimension: Dimension, value: float | None) -> DimensionScore:
    if score.dimension != dimension:
        return score
    # A score without evidence must never appear, not even hypothetically
    if score.abstained:
        raise ChangeError(f"{dimension} has no evidence, so no score can be assumed for it")
    return score.model_copy(update={"score": value})
