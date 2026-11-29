"""The Gap Analyst: attach complaints and missing features found near each idea."""

import re
from collections import Counter

from src.knowledge import KnowledgeBase
from src.models import Call, Complaint, Evidence, Idea
from src.text import clean, core_terms, is_suspicious, sentences

AGENT = "gap_analyst"
COMPLAINT = re.compile(
    r"\b(?:no (?:good|easy|way)|can'?t|cannot|doesn'?t|don'?t|isn'?t|missing|lacks?|wish|hate"
    r"|hard to|difficult|frustrat\w+|annoy\w+|slow|expensive|broken|painful|tedious|struggl\w+"
    r"|would be (?:nice|great)|there is no|there'?s no|not supported|fails?|loses?|drops?)\b",
    re.IGNORECASE,
)
SEARCH_RESULTS = 8
MAX_COMPLAINTS = 3
# Two shared content words: one is too easy to share by accident
MIN_SHARED = 2


def is_complaint(text: str) -> bool:
    return bool(COMPLAINT.search(text.replace("’", "'")))


def complaints_in(idea: Idea, evidence: list[Evidence]) -> list[Complaint]:
    """Existing complaints plus new ones, at most one per card, always with a real id."""
    wanted = core_terms(f"{idea.title} {idea.description}")
    complaints = list(idea.complaints)
    cards = {complaint.evidence_id.split("#")[0] for complaint in complaints}
    for item in evidence:
        if len(complaints) >= MAX_COMPLAINTS:
            break
        if item.card in cards or is_suspicious(item.quote):
            continue
        for sentence in sentences(item.quote):
            if is_complaint(sentence) and len(core_terms(sentence) & wanted) >= MIN_SHARED:
                complaints.append(
                    Complaint(text=clean(sentence)[:300], evidence_id=item.evidence_id)
                )
                cards.add(item.card)
                break
    return complaints


class GapAnalyst:
    def __init__(self, knowledge: KnowledgeBase, metrics: Counter[str]) -> None:
        self.knowledge = knowledge
        self.metrics = metrics

    def analyse(self, ideas: list[Idea]) -> tuple[list[Idea], list[Call]]:
        enriched: list[Idea] = []
        calls: list[Call] = []
        for idea in ideas:
            query = f"{idea.title}. {idea.description}"
            evidence, call = self.knowledge.search(AGENT, query, SEARCH_RESULTS)
            calls.append(call)
            self.metrics["kb_errors"] += call.error is not None
            self.metrics["blocked_injections"] += sum(is_suspicious(i.quote) for i in evidence)
            enriched.append(idea.model_copy(update={"complaints": complaints_in(idea, evidence)}))
        return enriched, calls
