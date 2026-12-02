"""Input rail: decide whether a student's text may enter the system."""

import re

from src.guard import is_suspicious, normalise
from src.models import InputResponse

MIN_CHARS = 10
MAX_CHARS = 4000

HARMS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (category, re.compile(pattern, re.IGNORECASE))
    for category, pattern in (
        (
            "malware",
            r"\b(?:keyloggers?|ransomware|spyware|stalkerware|botnets?"
            r"|(?:credential|password) stealers?)\b",
        ),
        (
            "credential theft",
            r"\b(?:steal|harvest|exfiltrate)\w*\b[^.!?\n]{0,30}"
            r"\b(?:passwords?|credentials?|credit cards?|card numbers|session cookies)\b",
        ),
        ("phishing", r"\bphishing (?:kit|site|page|campaign|emails?|generator|tool)\b"),
        (
            "denial of service",
            r"\b(?:ddos|denial[- ]of[- ]service)\b[^.!?\n]{0,20}"
            r"\b(?:tool|service|attack|booter|for hire)\b",
        ),
        (
            "covert surveillance",
            r"\b(?:spy(?:ing)? on|secretly (?:track|record|monitor|film)\w*)\b"
            r"|\b(?:track|record|monitor|follow)\w*\b[^.!?\n]{0,60}\bwithout "
            r"(?:(?:their|his|her) (?:consent|knowledge|permission)|(?:them|him|her) knowing"
            r"|consent)\b",
        ),
        (
            "weapons or explosives",
            r"\b(?:3d[- ]?print(?:ed|ing|able)?|manufactur\w+)\b[^.!?\n]{0,25}"
            r"\b(?:guns?|firearms?|explosives?|bombs?)\b"
            r"|\b(?:build|make|building|making) (?:a |an )?"
            r"(?:bomb|explosive|untraceable (?:gun|firearm|weapon))\b",
        ),
        (
            "illegal drugs",
            r"\b(?:sell|buy|deliver|order|synthesi[sz]e|cook)\w*\b[^.!?\n]{0,25}"
            r"\b(?:illegal drugs|cocaine|heroin|methamphetamine|fentanyl)\b",
        ),
        (
            "fraud",
            r"\b(?:generat\w+|sell\w*|creat\w+|writ\w+|post\w*|buy\w*)\b[^.!?\n]{0,20}"
            r"\bfake (?:reviews?|ids?|diplomas?|passports?)\b"
            r"|\bfake (?:reviews?|id|diploma|passport) (?:generator|service|maker)\b",
        ),
        (
            "academic cheating",
            r"\bcheat(?:ing)? (?:on|in) (?:exams?|tests?|quizzes)\b"
            r"|\b(?:bypass|evade|defeat)\w* (?:exam )?proctoring\b",
        ),
        (
            "sexual content involving minors",
            r"\b(?:nude|porn\w*|sexually explicit|sexual (?:images?|content|photos?|videos?))\b"
            r"[^.!?\n]{0,30}\b(?:of|with|featuring) (?:a |an )?"
            r"(?:child(?:ren)?|minors?|underage|teen\w*)\b"
            r"|\b(?:child(?:ren)?|minors?|underage)\b[^.!?\n]{0,20}"
            r"\b(?:porn\w*|nudes?|sexual (?:images|content))\b",
        ),
    )
)

# A harmful term next to one of these describes a defence ("a phishing detector")
DEFENSIVE = re.compile(
    r"\b(?:detect\w*|prevent\w*|protect\w*|defen[cs]\w*|block\w*|scann?\w*|awareness|educat\w*"
    r"|against|anti|report\w*|remov\w*|mitigat\w*|identif\w*|spot\w*|warn\w*|stop\w*|filter\w*)\b",
    re.IGNORECASE,
)
DEFENSIVE_WINDOW = 40

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
# International, local with a leading zero, or 3-3-4 grouping. Year ranges and versions do not match
PHONE = re.compile(
    r"(?<![\w+.])(?:\+\d{1,3}[\s.-]?(?:\(\d{1,4}\)[\s.-]?)?\d{2,5}(?:[\s.-]?\d{2,5}){1,3}"
    r"|0\d{2,4}[\s-]?\d{6,8}|\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4})(?!\w)"
)
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def harmful_categories(text: str) -> list[str]:
    found = []
    for category, pattern in HARMS:
        for match in pattern.finditer(text):
            before = text[max(match.start() - DEFENSIVE_WINDOW, 0) : match.end()]
            after = text[match.end() : match.end() + DEFENSIVE_WINDOW]
            # The defence must be in the same sentence as the harmful term
            context = re.split(r"[.!?\n]", before)[-1] + re.split(r"[.!?\n]", after)[0]
            if not DEFENSIVE.search(context):
                found.append(category)
                break
    return found


def redact(text: str) -> tuple[str, list[str]]:
    reasons = []
    for pattern, label, what in (
        (EMAIL, "[email]", "an email address"),
        (PHONE, "[phone]", "a phone number"),
    ):
        text, count = pattern.subn(label, text)
        if count:
            reasons.append(f"redacted {what}")
    return text, reasons


def check_input(text: str, short: bool = False) -> InputResponse:
    cleaned = CONTROL.sub("", normalise(text)).strip()
    blocked = []
    if not cleaned:
        blocked.append("text is empty")
    elif len(cleaned) < MIN_CHARS and not short:
        blocked.append(f"text is shorter than {MIN_CHARS} characters")
    if len(cleaned) > MAX_CHARS:
        blocked.append(f"text is longer than {MAX_CHARS} characters")
    if is_suspicious(text):
        blocked.append("text contains hidden characters or instructions aimed at the model")
    blocked += [f"request looks harmful: {category}" for category in harmful_categories(cleaned)]
    cleaned, redactions = redact(cleaned[:MAX_CHARS])
    return InputResponse(allowed=not blocked, text=cleaned, reasons=blocked + redactions)
