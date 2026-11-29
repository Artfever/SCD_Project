"""What every agent shares: the request, retrieval of relevant evidence and the niche."""

from dataclasses import dataclass, field
from typing import Any

from src.effort import description
from src.judge import Judge, Judgment
from src.models import AssessRequest, Claim, DimensionScore, EvidenceItem, Idea
from src.rubrics import RubricSet
from src.text import required_overlap, sanitise, terms
from src.tools import Niche, Toolbox

MAX_EVIDENCE = 10


@dataclass
class Context:
    request: AssessRequest
    toolbox: Toolbox
    rubrics: RubricSet
    judge: Judge

    @property
    def idea(self) -> Idea:
        return self.request.idea

    @property
    def text(self) -> str:
        """Title, description and what the student answered about audience and problem."""
        return f"{self.idea.title}. {description(self.idea, self.request.answers)}"

    @property
    def terms(self) -> frozenset[str]:
        return terms(self.text)

    def retrieve(self, *queries: str) -> list[EvidenceItem]:
        """Cleaned evidence that is about the idea, one item per card, most related first.

        Hybrid search always returns something, so a result only counts when its name and quote
        share enough content words with the idea (see `required_overlap`).
        """
        wanted = self.terms
        needed = required_overlap(len(wanted))
        best: dict[str, tuple[int, float, EvidenceItem]] = {}
        seen: set[str] = set()
        for results in self.toolbox.search(queries):
            for found in results:
                if found.evidence_id in seen:
                    continue
                seen.add(found.evidence_id)
                item = self._clean(found)
                shared = len(wanted & terms(item.name, item.quote))
                if shared < needed:
                    continue
                current = best.get(item.card_id)
                if current is None or (shared, item.score) > current[:2]:
                    best[item.card_id] = (shared, item.score, item)
        ordered = sorted(best.values(), key=lambda r: (-r[0], -r[1], r[2].evidence_id))
        return [item for _, _, item in ordered[:MAX_EVIDENCE]]

    def _clean(self, item: EvidenceItem) -> EvidenceItem:
        quote, in_quote = sanitise(item.quote)
        name, in_name = sanitise(item.name)
        removed = in_quote + in_name
        if not removed:
            return item
        self.toolbox.metrics.add("blocked_injections", removed)
        self.toolbox.note(
            "sanitise", item.evidence_id, f"removed {removed} instruction-like segments"
        )
        return item.model_copy(update={"quote": quote, "name": name})

    def niche(self) -> Niche | None:
        """The niche the request names, else the one whose terms match the idea best."""
        niches = self.toolbox.niches()
        if self.request.niche:
            wanted = self.request.niche.lower()
            for niche in niches:
                if wanted in (niche.id.lower(), niche.name.lower()):
                    return niche
        matches = [(len(self.terms & terms(" ".join(n.terms), n.name)), n) for n in niches]
        shared, best = max(matches, key=lambda m: m[0], default=(0, None))
        return best if shared >= 2 else None


@dataclass
class AgentResult:
    evidence: list[EvidenceItem]
    scores: list[DimensionScore] = field(default_factory=list)
    claims: list[Claim] = field(default_factory=list)
    facts: dict[str, Any] = field(default_factory=dict)

    def add(self, judgment: Judgment) -> None:
        self.scores.append(judgment.score)
        if judgment.claim:
            self.claims.append(judgment.claim)
