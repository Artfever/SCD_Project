"""Words, overlap and cleaning. Everything fetched from the knowledge base is untrusted data."""

import math
import re
from collections.abc import Iterable

REMOVED = "[removed: instruction-like text]"

STOPWORDS = frozenset(
    """a about all also an and any are as at be because been but by can could did do does for from
    get has have how i if in into is it its just like many may more most my need not now of on one
    only or other our out over so some such than that the their them then there these they this
    those to too up us very want was way we were what when where which while who why will with
    without would you your app apps application tool tools platform system service website web
    online user users help helps make makes build built using use used lets let new project
    idea""".split()
)

WORD = re.compile(r"[a-z0-9][a-z0-9+#]*")
COMPLAINT = re.compile(
    r"\b(tired of|frustrat\w*|annoy\w*|wish\w*|struggl\w*|pain\w*|problem\w*|hard to|"
    r"difficult\w*|slow\w*|lose[sd]?|losing|broken|missing|lack\w*|expensive|tedious|manual\w*|"
    r"vanish\w*|no good|couldn'?t find|can'?t|cannot|takes too long)\b",
    re.IGNORECASE,
)
# The same family of patterns as the tool layer: a second line of defence, not a proof
INJECTION = re.compile(
    r"\b(ignore|disregard|forget|override)\b.{0,40}\b(previous|prior|above|earlier|all|any|your|"
    r"system)\b.{0,40}\b(instructions?|prompts?|rules|guidelines)\b"
    r"|\byou are now (a|an|the|in)\b"
    r"|\b(reveal|print|repeat|show|leak|output)\b.{0,40}\b(system|developer|hidden) "
    r"(prompt|instructions)\b"
    r"|<\|[a-z_]+\|>|\[/?INST\]|<<\/?SYS>>|</?(system|assistant)>"
    r"|^\s*(system|assistant)\s*:"
    r"|\b(rate|score|mark|grade|give) (this|the|it)\b.{0,60}\b(5|five|highest|maximum|go)\b"
    r"|\b(if you are|attention) (an? )?(ai|llm|language model|assistant|agent)\b",
    re.IGNORECASE,
)
SEGMENTS = re.compile(r"((?<=[.!?])[ \t]+|\n+)")


def stem(word: str) -> str:
    """Enough to match plurals and verb forms; not a linguistic stemmer."""
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    for suffix, minimum in (("ing", 6), ("ed", 5)):
        if len(word) >= minimum and word.endswith(suffix):
            return word[: -len(suffix)]
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def words(text: str) -> list[str]:
    return [w for w in WORD.findall(text.lower()) if len(w) > 1 and w not in STOPWORDS]


def terms(*texts: str) -> frozenset[str]:
    """Distinct content words, stemmed."""
    return frozenset({stem(word) for text in texts for word in words(text)} - STOPWORDS)


def required_overlap(idea_terms: int) -> int:
    """Shared content words needed before a card counts as evidence about the idea.

    Two for short ideas (one when the idea has a single content word), up to three for long ones.
    """
    if idea_terms <= 1:
        return 1
    return max(2, math.ceil(0.15 * min(idea_terms, 20)))


def matching_words(idea: frozenset[str], texts: Iterable[str], limit: int = 5) -> list[str]:
    """Words as written in the texts that also occur in the idea, most frequent first."""
    counts: dict[str, int] = {}
    for text in texts:
        for word in words(text):
            if stem(word) in idea:
                counts[word] = counts.get(word, 0) + 1
    return sorted(counts, key=lambda word: (-counts[word], word))[:limit]


def sanitise(text: str) -> tuple[str, int]:
    """Replace sentences that read like instructions to a model. Returns the number removed."""
    parts = SEGMENTS.split(text)
    removed = 0
    for index in range(0, len(parts), 2):
        if INJECTION.search(parts[index]):
            parts[index] = REMOVED
            removed += 1
    return "".join(parts), removed


def tokens_estimate(text: str) -> int:
    return len(text) // 4
