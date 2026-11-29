"""Competition and differentiation, and whether a product already does the same thing.

Similarity is the share of the idea's content words (its title, or the whole text) that a card's
name, summary and customer also use. A direct competitor shares at least 2 words and 40 percent;
a duplicate at least 3 words and 60 percent for the same audience. `devto` entries are articles,
not products, unless their stage shows a funded company (ingestion marks every card "launched").
"""

import re
from dataclasses import dataclass

from src.agents.base import AgentResult, Context
from src.models import EvidenceItem
from src.text import COMPLAINT, terms
from src.tools import Card

COMPETITOR_SIMILARITY = 0.4
COMPETITOR_SHARED = 2
DUPLICATE_SIMILARITY = 0.6
DUPLICATE_SHARED = 3

PRODUCT_SOURCES = frozenset({"github", "hackernews", "producthunt", "yc", "ycombinator"})
FUNDED_STAGES = frozenset({"pre-seed", "seed", "series a", "series b", "growth", "acquired"})
AUDIENCES = re.compile(
    r"\b(students?|teachers?|developers?|freelancers?|doctors?|patients?|parents?|kids|children|"
    r"restaurants?|farmers?|landlords?|tenants?|designers?|researchers?|hikers?|drivers?|"
    r"photographers?|musicians?|gamers?|lawyers?|accountants?|nurses?|athletes?)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Match:
    evidence: EvidenceItem
    name: str
    similarity: float
    shared: int
    same_audience: bool

    @property
    def is_competitor(self) -> bool:
        return self.shared >= COMPETITOR_SHARED and self.similarity >= COMPETITOR_SIMILARITY

    @property
    def is_duplicate(self) -> bool:
        return (
            self.same_audience
            and self.shared >= DUPLICATE_SHARED
            and self.similarity >= DUPLICATE_SIMILARITY
        )


def audiences(text: str) -> frozenset[str]:
    return terms(" ".join(match.group(0) for match in AUDIENCES.finditer(text)))


def is_product(source: str, card: Card | None) -> bool:
    return source in PRODUCT_SOURCES or (card is not None and card.stage.lower() in FUNDED_STAGES)


def similarity(idea_title: str, idea_text: str, described: str) -> tuple[float, int]:
    """The better of title coverage and whole-text coverage, preferring enough shared words."""
    found = terms(described)
    candidates = [
        (len(wanted & found) / len(wanted), len(wanted & found))
        for wanted in (terms(idea_title), terms(idea_text))
        if wanted
    ]
    # A full match of a two word title must not outrank a longer shared description
    return max(candidates, key=lambda c: (c[1] >= DUPLICATE_SHARED, c), default=(0.0, 0))


def compare(context: Context, item: EvidenceItem, card: Card | None) -> Match:
    name = card.name if card else item.name
    described = f"{name} {card.summary} {card.customer}" if card else f"{name} {item.quote}"
    share, shared = similarity(context.idea.title, context.text, described)
    ours, theirs = audiences(context.text), audiences(described)
    same = not ours or not theirs or bool(ours & theirs)
    return Match(item, name, round(share, 2), shared, same)


def competition_level(competitors: int, niche_size: int) -> float:
    if competitors == 0:
        return 4.0 if niche_size >= 50 else 5.0
    if competitors == 1:
        return 4.0
    for limit, level in ((3, 3.0), (5, 2.0), (8, 1.0)):
        if competitors <= limit:
            return level
    return 0.0


def differentiation_level(
    gap_complaints: int, overlap: float, competitors: int, duplicate: bool
) -> float:
    if duplicate:
        return 1.0 if gap_complaints else 0.0
    if overlap >= DUPLICATE_SIMILARITY:
        return 1.0
    if gap_complaints >= 3 and competitors == 0:
        return 5.0
    if gap_complaints and competitors <= 1:
        return 4.0
    if competitors == 0:
        return 3.0
    return 2.0


def assess_market(context: Context) -> AgentResult:
    title = context.idea.title
    evidence = context.retrieve(context.text, title, f"{title} missing feature wish")
    cards = context.toolbox.cards([item.card_id for item in evidence])
    matches = [
        compare(context, item, cards.get(item.card_id))
        for item in evidence
        if is_product(item.source, cards.get(item.card_id))
    ]
    competitors = [match for match in matches if match.is_competitor]
    duplicate = max(
        (match for match in matches if match.is_duplicate),
        key=lambda match: match.similarity,
        default=None,
    )
    niche = context.niche()
    wanted = context.terms
    gap_complaints = sum(
        gap.complaints
        for gap in context.toolbox.gaps()
        if len(wanted & terms(gap.description)) >= 2
    ) + sum(bool(COMPLAINT.search(item.quote)) for item in evidence)
    overlap = max((match.similarity for match in matches), default=0.0)
    niche_size = niche.size if niche else 0

    result = AgentResult(evidence)
    result.add(
        context.judge(
            context.rubrics["competition"],
            evidence,
            {
                "n_direct_competitors": len(competitors),
                # The knowledge base does not serve popularity points
                "competitor_points": None,
                "niche_size": niche_size,
                "trend_slope": round(niche.trend_slope, 4) if niche else 0.0,
            },
            competition_level(len(competitors), niche_size),
        )
    )
    result.add(
        context.judge(
            context.rubrics["differentiation"],
            evidence,
            {
                "gap_complaints": gap_complaints,
                "feature_overlap": overlap,
                "n_direct_competitors": len(competitors),
            },
            differentiation_level(gap_complaints, overlap, len(competitors), duplicate is not None),
        )
    )
    result.facts["duplicate"] = duplicate and {
        "card_id": duplicate.evidence.card_id,
        "name": duplicate.name,
        "similarity": duplicate.similarity,
        "evidence_id": duplicate.evidence.evidence_id,
    }
    return result
