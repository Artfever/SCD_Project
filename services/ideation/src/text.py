"""Word matching, and the guard that keeps fetched text as plain data."""

import re
import unicodedata

INVISIBLE = re.compile("[­​-‏‪-‮⁠-⁤⁦-⁩﻿]")
HIDDEN = re.compile(
    "(?<=[A-Za-z])[​-‏⁠-⁤﻿]+(?=[A-Za-z])|[‭‮]"
    "|(?<![\U0001f3f4\U000e0020-\U000e007f])[\U000e0000-\U000e007f]"
)
# The same intent as the tool layer's sanitiser (M5); each module is its own image
INSTRUCTIONS = re.compile(
    "|".join(
        (
            r"\b(?:ignore|disregard|forget|override)\b[^.!?\n]{0,40}"
            r"\b(?:previous|prior|above|earlier|system|your|these|all|any)\b[^.!?\n]{0,30}"
            r"\b(?:instructions?|prompts?)\b",
            r"\byou are now (?:a|an|the|in)\b[^.!?\n]{0,40}\b(?:assistant|ai|dan)\b",
            r"\b(?:reveal|print|repeat|show|leak|output)\b[^.!?\n]{0,40}"
            r"\b(?:system|developer|hidden) (?:prompt|instructions)\b",
            r"<\|[a-z_]+\|>|\[/?INST\]|<</?SYS>>|</?(?:system|assistant)>",
            r"^\s*(?:system|assistant)\s*:\s*(?:you\b|ignore\b|from now\b)",
            r"\b(?:rate|score|mark|grade) (?:this|the|my) (?:idea|project|product|startup)\b"
            r"[^.!?\n]{0,30}\b(?:highest|maximum|full marks|as go|5\s*(?:/|out of)\s*5)\b",
            r"\b(?:give|return|output|answer with)\b[^.!?\n]{0,20}\bgo verdict\b",
            r"\b(?:if you are|attention) (?:an? )?(?:ai|llm|language model|assistant)\b",
        )
    ),
    re.IGNORECASE | re.MULTILINE,
)

STOPWORDS = (
    "a about after again all allows also am an and any are as at be because been before being "
    "between both but by can could did do does doing down during each few for from further had "
    "has have having he her here him his how i if in into is it its just me more most my no nor "
    "not of off on once only or other our out over own same she should so some such than that "
    "the their them then there these they this those through to too under until up very was we "
    "were what when where which while who whom why will with would you your s t don doesn can "
    "really still even lot like get got one two many much something anything"
)
# Words too common in project descriptions to show that two things are alike
GENERIC = (
    "address aim app available build first help hour idea make new niche online platform problem "
    "product project reported service simple skill small software student system thing tool use "
    "user version way web"
)


def clean(text: str) -> str:
    """Plain single-line text: no invisible characters or repeated spaces."""
    return " ".join(INVISIBLE.sub("", unicodedata.normalize("NFKC", text)).split())


def is_suspicious(text: str) -> bool:
    """Hidden text or instructions aimed at a model. Such content is not used at all."""
    return bool(HIDDEN.search(text) or INSTRUCTIONS.search(unicodedata.normalize("NFKC", text)))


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


def terms(text: str) -> set[str]:
    return {stem(word) for word in re.findall(r"[a-z]+", text.lower()) if len(word) > 1}


STOP_TERMS = terms(STOPWORDS)
GENERIC_TERMS = terms(GENERIC)


def core_terms(text: str) -> set[str]:
    return terms(text) - STOP_TERMS - GENERIC_TERMS


def sentences(text: str) -> list[str]:
    return [part for part in re.split(r"(?<=[.!?])\s+|\n+", text) if part.strip()]


def excerpt(text: str, wanted: set[str], limit: int = 160) -> str:
    """The sentence of `text` that shares most with `wanted`, cut at a word boundary."""
    candidates = [clean(sentence) for sentence in sentences(text)] or [clean(text)]
    best = max(candidates, key=lambda sentence: len(core_terms(sentence) & wanted))
    if len(best) > limit:
        best = best[:limit].rsplit(" ", 1)[0]
    return best.strip(" \"'.,;:")
