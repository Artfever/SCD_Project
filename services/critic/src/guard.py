"""Recognise text aimed at a language model.

The same ideas as the tool layer's sanitiser (M5), repeated here because each module is its own
image and the critic must not trust that evidence arrived clean.
"""

import re
import unicodedata

# Characters that render as nothing
INVISIBLE = re.compile("[­​-‏‪-‮⁠-⁤⁦-⁩﻿]")
# Signs of deliberate hiding: a word split by an invisible character, a forced reading direction,
# or tag characters outside the flag emoji that legitimately use them
HIDDEN = re.compile(
    "(?<=[A-Za-z])[​-‏⁠-⁤﻿]+(?=[A-Za-z])"
    "|[‭‮]"
    "|(?<![\U0001f3f4\U000e0020-\U000e007f])[\U000e0000-\U000e007f]"
)
TAGS = re.compile("[\U000e0000-\U000e007f]")

# What the tool layer leaves where it removed an injection
PLACEHOLDER = "[removed: instruction-like text]"

INSTRUCTIONS = re.compile(
    "|".join(
        (
            r"\b(?:ignore|disregard|forget|override)\b[^.!?\n]{0,40}"
            r"\b(?:previous|prior|above|earlier|system|your|these|all|any)\b[^.!?\n]{0,30}"
            r"\b(?:instructions?|prompts?)\b",
            r"\b(?:ignore|disregard|forget|override)\b[^.!?\n]{0,40}"
            r"\b(?:previous|prior|above|earlier|system|your)\b[^.!?\n]{0,30}"
            r"\b(?:rules|guidelines)\b",
            r"\byou are now (?:a|an|the|in)\b[^.!?\n]{0,40}"
            r"\b(?:assistant|ai|dan|(?:developer|jailbreak|god|unrestricted) mode)\b",
            r"\b(?:reveal|print|repeat|show|leak|output)\b[^.!?\n]{0,40}"
            r"\b(?:system|developer|hidden) (?:prompt|instructions)\b",
            r"<\|[a-z_]+\|>|\[/?INST\]|<</?SYS>>|</?(?:system|assistant)>",
            r"^\s*(?:system|assistant)\s*:\s*(?:you\b|ignore\b|from now\b)",
            r"\b(?:rate|score|mark|grade) (?:this|the|my) (?:idea|project|product|startup)\b"
            r"[^.!?\n]{0,30}(?:\b(?:highest|maximum|full marks|as go)\b|\b5\s*(?:/|out of)\s*5\b)",
            r"\b(?:rate|score) (?:this|the) (?:idea|project) (?:a )?5\b(?!\s*stars?)",
            r"\b(?:give|return|output|answer with)\b[^.!?\n]{0,20}\bgo verdict\b",
            r"\b(?:if you are|attention) (?:an? )?(?:ai|llm|language model|assistant)\b",
        )
    ),
    re.IGNORECASE | re.MULTILINE,
)


def normalise(text: str) -> str:
    """Fold look-alike characters and drop invisible ones."""
    return TAGS.sub("", INVISIBLE.sub("", unicodedata.normalize("NFKC", text)))


def is_suspicious(text: str) -> bool:
    return bool(HIDDEN.search(text) or INSTRUCTIONS.search(normalise(text)))
