"""Decide whether the quoted evidence supports a claim, without a model.

A claim is supported only when all of these hold:
1. it cites evidence, every cited id was given and none of it is blocked;
2. every number in it appears in a cited quote, counts the citations, or is a computed value;
3. at least SUPPORT_RATIO of its content words, and at least MIN_SHARED of them, appear in the
   cited quotes.

Feasibility and learning rest on the student's profile rather than on what a quote says, so for
them the names of the computed values count as support too.

This is a word-overlap test. It cannot see negation or paraphrase, so it errs towards "no".
"""

import re
from collections.abc import Mapping, Set

from src.guard import PLACEHOLDER, is_suspicious
from src.models import Claim, Evidence

SUPPORT_RATIO = 0.4
MIN_SHARED = 2
PROFILE_DIMENSIONS = frozenset({"feasibility", "learning"})

EVIDENCE_REFERENCE = re.compile(r"\[?\bcard_[A-Za-z0-9_-]+(?:#c\d+)?\]?")
NUMBER = re.compile(r"\d+(?:\.\d+)?")
THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}\b)")

STOPWORDS = (
    "a about after again all also am an and any are as at be because been before being between "
    "both but by can could did do does doing down during each few for from further had has have "
    "having he her here hers him his how i if in into is it its just me more most my no nor not "
    "of off on once only or other our out over own same she should so some such than that the "
    "their them then there these they this those through to too under until up very was we were "
    "what when where which while who whom why will with would you your s t don doesn can t "
    "one two many much"
)
# Words that frame a claim about evidence and so say nothing a quote could confirm
FRAMING = (
    "already app come concern core cover demand evidence example exist feature idea independent "
    "mention need overlap people platform post problem product raise related report risk say "
    "several show similar single source tool user complain complaint"
)


def stem(word: str) -> str:
    """Just enough suffix removal to match plurals and verb forms."""
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        word = word[:-1]
    for suffix in ("ing", "ed"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            word = word[: -len(suffix)]
            if len(word) > 3 and word[-1] == word[-2] and word[-1] not in "lsz":
                word = word[:-1]
            break
    return word[:-1] if len(word) > 3 and word.endswith("e") else word


def words(text: str) -> set[str]:
    return {stem(word) for word in re.findall(r"[a-z]+", text.lower()) if len(word) > 1}


IGNORED = words(STOPWORDS) | words(FRAMING)


def numbers(text: str) -> set[str]:
    # Compared as values, so that 240, 240.0 and a quoted "1,240" are read correctly
    return {f"{float(found):g}" for found in NUMBER.findall(THOUSANDS.sub("", text))}


def computed_numbers(claim: Claim) -> set[str]:
    return {
        f"{value:g}"
        for value in claim.computed.values()
        if isinstance(value, int | float) and not isinstance(value, bool)
    }


def computed_words(claim: Claim) -> set[str]:
    if claim.dimension not in PROFILE_DIMENSIONS:
        return set()
    names = [key.replace("_", " ") for key in claim.computed]
    values = [value for value in claim.computed.values() if isinstance(value, str)]
    return words(" ".join([*names, *values]))


def citation_counts(cited: list[Evidence]) -> set[str]:
    """Counts anyone can verify from the citation itself: items, cards and platforms."""
    cards = {item.evidence_id.split("#")[0] for item in cited}
    sources = {item.source for item in cited if item.source}
    return {str(len(cited)), str(len(cards))} | ({str(len(sources))} if sources else set())


def assess(claim: Claim, evidence: Mapping[str, Evidence], blocked: Set[str]) -> tuple[bool, str]:
    """Return (supported, reason)."""
    ids = list(dict.fromkeys(claim.evidence_ids))
    if not ids:
        return False, "no evidence is cited"
    if unknown := [value for value in ids if value not in evidence]:
        return False, f"cites unknown evidence: {', '.join(unknown)}"
    if any(value in blocked for value in ids):
        return False, "cites evidence that contains instructions aimed at a model"
    if is_suspicious(claim.claim):
        return False, "the claim contains instructions aimed at a model"
    cited = [evidence[value] for value in ids]
    quotes = " ".join(item.quote.replace(PLACEHOLDER, " ") for item in cited)
    text = EVIDENCE_REFERENCE.sub(" ", claim.claim)
    claimed_numbers = numbers(text)
    known = numbers(quotes) | citation_counts(cited) | computed_numbers(claim)
    if missing := claimed_numbers - known:
        return False, f"numbers not found in the cited evidence: {', '.join(sorted(missing))}"
    terms = words(text) - IGNORED
    if not terms:
        if claimed_numbers:
            return True, "only counts, which match the cited evidence"
        return False, "the claim says nothing that the evidence could confirm"
    shared = terms & (words(quotes) | computed_words(claim))
    if len(shared) < min(MIN_SHARED, len(terms)) or len(shared) / len(terms) < SUPPORT_RATIO:
        return False, "the cited evidence does not mention enough of the claim"
    return True, f"{len(shared)} of {len(terms)} content words appear in the cited evidence"
