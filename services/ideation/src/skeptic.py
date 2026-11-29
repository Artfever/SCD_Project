"""The Skeptic: argue against an idea, only with evidence.

Accepted objections lower scores and a fatal one drops an idea, so the rules are conservative:
an unrelated card never objects, at most one objection is raised per dimension, and "fatal" needs
an existing product with the same core features for the same user.

Each claim is a short framing sentence followed by words quoted from the evidence, so that the
critic can check it against that evidence.
"""

import re
from collections import Counter
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, Field

from src.gap_analyst import is_complaint
from src.knowledge import KnowledgeBase
from src.llm import Model
from src.models import Call, Dimension, Evidence, IdeaText, Objection, SkepticRequest
from src.prompts import Prompt
from src.text import clean, core_terms, excerpt, is_suspicious, terms

AGENT = "skeptic"
SEARCH_RESULTS = 10
# Sources whose cards describe things that exist, not articles or discussions
PRODUCT_SOURCES = {"github", "hackernews", "producthunt", "yc"}
RELEVANT_SHARED = 2
STRONG_SHARED = 3
FATAL_COVERAGE = 0.75
PARTIAL_COVERAGE = 0.5
CROWDED = 3
SINGLE_PLATFORM_CARDS = 2
MAX_CITED = 3
RISK = re.compile(
    r"\b(?:api (?:was |is |has been )?(?:shut ?down|deprecated|revoked)|terms of service|banned"
    r"|cease and desist|privacy (?:concern|violation)\w*|gdpr|lawsuit)\b",
    re.IGNORECASE,
)
AUDIENCE = re.compile(r"\bfor (?!the\b|about\b)([a-z][a-z' -]{2,40})", re.IGNORECASE)


class Phrasing(BaseModel):
    claim: str = Field(min_length=10, max_length=300)


@dataclass(frozen=True)
class Match:
    """One piece of evidence and how much of the idea it covers."""

    item: Evidence
    shared: frozenset[str]
    coverage: float  # share of the title's content words
    product: bool
    same_user: bool

    @property
    def duplicate(self) -> bool:
        return (
            self.product
            and self.same_user
            and self.coverage >= FATAL_COVERAGE
            and len(self.shared) >= STRONG_SHARED
        )


@dataclass(frozen=True)
class Concern:
    dimension: Dimension
    severity: Literal["fatal", "minor"]
    framing: str
    cited: list[Match]


def audience(idea: IdeaText) -> set[str]:
    """Who the idea is for: the words after "for", from the title first."""
    for text in (idea.title, idea.description):
        if match := AUDIENCE.search(text):
            return terms(" ".join(match[1].split()[:2])) - terms("the niche hour version my our")
    return set()


def match_evidence(idea: IdeaText, items: list[Evidence]) -> list[Match]:
    """Relevant evidence only, closest first."""
    wanted = core_terms(f"{idea.title} {idea.description}")
    title = core_terms(idea.title)
    people = audience(idea)
    # The cards that describe the problem itself are not competitors
    problem_cards = {value.split("#")[0] for value in idea.gap_evidence_ids}
    matches = []
    for item in items:
        text = f"{item.name} {item.quote}"
        found = core_terms(text)
        shared = frozenset(wanted & found)
        if len(shared) < RELEVANT_SHARED:
            continue
        matches.append(
            Match(
                item=item,
                shared=shared,
                coverage=len(title & found) / len(title) if title else 0.0,
                product=item.source in PRODUCT_SOURCES
                and item.card not in problem_cards
                and not is_complaint(item.quote),
                same_user=not people or bool(people & terms(text)),
            )
        )
    return sorted(matches, key=lambda m: (-m.coverage, -len(m.shared), m.item.evidence_id))


def one_per_card(matches: list[Match]) -> list[Match]:
    unique: dict[str, Match] = {}
    for match in matches:
        unique.setdefault(match.item.card, match)
    return list(unique.values())


def differentiation(matches: list[Match]) -> Concern | None:
    for match in matches:
        if match.duplicate:
            return Concern("differentiation", "fatal", "already does this", [match])
    for match in matches:
        partial = match.coverage >= PARTIAL_COVERAGE and len(match.shared) >= STRONG_SHARED
        if match.product and match.same_user and partial:
            return Concern("differentiation", "minor", "A similar product overlaps", [match])
    return None


def competition(matches: list[Match], found: Concern | None) -> Concern | None:
    named = {m.item.card for m in found.cited} if found and found.severity == "fatal" else set()
    products = one_per_card([m for m in matches if m.product and m.item.card not in named])
    if len(products) < CROWDED:
        return None
    return Concern(
        "competition", "minor", "Several similar products exist, for example", products[:MAX_CITED]
    )


def demand(matches: list[Match]) -> Concern | None:
    cards = one_per_card([m for m in matches if m.item.source])
    if len(cards) < SINGLE_PLATFORM_CARDS or len({m.item.source for m in cards}) != 1:
        return None
    return Concern(
        "demand_pain", "minor", "Demand evidence comes from a single platform", cards[:MAX_CITED]
    )


def risk(matches: list[Match]) -> Concern | None:
    for match in matches:
        if RISK.search(match.item.quote):
            return Concern("risk", "minor", "A related risk is reported", [match])
    return None


def concerns(matches: list[Match], scored: set[str] | None) -> list[Concern]:
    """`scored` holds the dimensions that have a score to lower; None when nothing is scored yet."""
    first = differentiation(matches)
    raised = [first, competition(matches, first), demand(matches), risk(matches)]
    return [
        concern
        for concern in raised
        if concern is not None and (scored is None or concern.dimension in scored)
    ]


def template_claim(concern: Concern, wanted: set[str]) -> str:
    item = concern.cited[0].item
    quote = excerpt(item.quote, wanted)
    name = clean(item.name)
    # A number in a name that the quote does not contain could not be verified
    if not name or (re.search(r"\d", name) and name not in item.quote):
        name = "A product"
    if concern.severity == "fatal":
        return f'{name} {concern.framing}: "{quote}"'
    if concern.dimension == "competition":
        return f'{concern.framing} {name}: "{quote}"'
    return f'{concern.framing}: "{quote}"'


class Skeptic:
    def __init__(
        self,
        knowledge: KnowledgeBase,
        model: Model | None,
        prompt: Prompt | None,
        metrics: Counter[str],
    ) -> None:
        self.knowledge = knowledge
        self.model = model
        self.prompt = prompt
        self.metrics = metrics

    def object_to(
        self, request: SkepticRequest
    ) -> tuple[list[Objection], list[Evidence], list[Call]]:
        idea = request.idea
        query = f"{idea.title}. {idea.description}"
        searched, call = self.knowledge.search(AGENT, query, SEARCH_RESULTS)
        calls = [call]
        self.metrics["kb_errors"] += call.error is not None
        items: dict[str, Evidence] = {}
        for item in [*request.evidence, *searched]:
            if is_suspicious(item.quote) or is_suspicious(item.name):
                self.metrics["blocked_injections"] += 1
                continue
            items.setdefault(item.evidence_id, item)

        matches = match_evidence(idea, list(items.values()))
        scored = (
            {score.dimension for score in request.scores if score.score is not None}
            if request.scores
            else None
        )
        wanted = core_terms(query)
        objections: list[Objection] = []
        cited: dict[str, Evidence] = {}
        for concern in concerns(matches, scored):
            claim = template_claim(concern, wanted)
            if self.model is not None and self.prompt is not None:
                phrased, made = self._phrase(idea, concern, wanted)
                calls += made
                claim = phrased or claim
            objections.append(
                Objection(
                    dimension=concern.dimension,
                    claim=claim,
                    evidence_ids=[m.item.evidence_id for m in concern.cited],
                    severity=concern.severity,
                )
            )
            cited.update({m.item.evidence_id: m.item for m in concern.cited})
        self.metrics["objections"] += len(objections)
        self.metrics["fatal_objections"] += sum(o.severity == "fatal" for o in objections)
        return objections, list(cited.values()), calls

    def _phrase(
        self, idea: IdeaText, concern: Concern, wanted: set[str]
    ) -> tuple[str | None, list[Call]]:
        """The model words the claim; the ids, dimension and severity stay as decided above."""
        assert self.model is not None and self.prompt is not None
        item = concern.cited[0].item
        quote = excerpt(item.quote, wanted)
        messages = self.prompt.messages(idea=idea.title, concern=concern.framing, quote=quote)
        allowed = core_terms(f"{item.name} {quote}")
        numbers = set(re.findall(r"\d+", f"{item.name} {quote}"))

        def accept(answer: Phrasing) -> bool:
            claimed = core_terms(answer.claim)
            return (
                not is_suspicious(answer.claim)
                and set(re.findall(r"\d+", answer.claim)) <= numbers
                and bool(claimed)
                and len(claimed & allowed) / len(claimed) >= 0.5
            )

        answer, calls = self.model.ask(AGENT, messages, Phrasing, accept)
        return (answer.claim if answer else None), calls
