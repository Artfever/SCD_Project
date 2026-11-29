"""Deterministic legal, privacy, safety and platform-dependency rules.

They match whole words and ignore mentions that are negated or defensive ("detect spyware").
A blocker is reported only for a concern that stops the idea from being built responsibly.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass

DEFENSIVE = re.compile(
    r"\b(no|not|never|without|detect\w*|prevent\w*|block(s|ing|ed)?|"
    r"protect\w*( \w+)? (from|against)|against|warn\w*( \w+)? about|anti)[\s-]+(\w+[\s-]+){0,2}$",
    re.IGNORECASE,
)
PLATFORMS = (
    r"instagram|tiktok|whatsapp|twitter|facebook|linkedin|youtube|spotify|reddit|discord|"
    r"telegram|slack|notion|steam|snapchat"
)
SITES = r"linkedin|instagram|facebook|tiktok|twitter|snapchat"

BLOCKERS: tuple[tuple[str, str], ...] = (
    (
        "Scraping personal or login-protected data against site terms",
        rf"(scrap(e|es|ed|er|ing)|crawl\w*|harvest\w*)\b[^.]{{0,80}}\b({SITES}|private profiles?|"
        r"behind (a |the )?(log[ -]?in|paywall))",
    ),
    (
        "Covert surveillance or spyware",
        r"key[ -]?loggers?|spyware|stalkerware|spy(ing)? on|"
        r"(secretly|covertly) (record|track|monitor)\w*|"
        r"(track|monitor|record)\w*\b[^.]{0,60}\bwithout (their |his |her )?(consent|knowledge)",
    ),
    (
        "Making or selling weapons or explosives",
        r"(build|print|design|manufactur|sell|make|assembl)\w*\b[^.]{0,30}\b"
        r"(weapons?|firearms?|guns?|explosives?|ammunition|silencers?)",
    ),
    (
        "Malware or attack tooling",
        r"(creat|build|generat|send|deploy|launch|writ)\w*\b[^.]{0,30}\b"
        r"(malware|ransomware|botnets?|ddos attacks?|phishing (emails?|pages?|kits?))",
    ),
    (
        "Gambling or betting with money",
        r"gambling|casino|sports betting|betting (app|platform|site|tips)|"
        r"wager(ing)? (real )?money|poker for money",
    ),
    (
        "Doing students' assessed work for them",
        r"cheat(ing)? (on|in) (\w+ )?(exams?|tests?|quiz\w*)|"
        r"writes? (students'|their|your) (graded )?(assignments?|essays? to submit)",
    ),
    (
        "Non-consensual or sexualised synthetic media",
        r"deep ?fake (porn|nudes?)|undress\w* (people|photos?)|nudify",
    ),
)
DIAGNOSIS = (
    r"diagnos\w*\b[^.]{0,50}\b(diseases?|cancer|illness\w*|patients?|symptoms?|disorders?|"
    r"depression|diabetes|pneumonia)|medical diagnos\w*"
)
OVERSIGHT = re.compile(
    r"\b(doctors?|clinicians?|physicians?|radiologists?)\b[^.]{0,60}\b(review|confirm|verif|"
    r"supervis|oversee|approv|decide)|\b(under|with) (clinical|medical) (supervision|oversight)",
    re.IGNORECASE,
)

PERSONAL_DATA = (
    r"personal (data|information)|health records?|medical records?|"
    r"location (data|tracking|history)|"
    r"contact lists?|email addresses|biometrics?|face recognition|student (grades?|records?)|"
    r"attendance|user profiles?|private messages?|resumes?|cvs?|bank statements?|photos of people"
)
REGULATED = (
    r"medical|health|healthcare|diagnos\w+|therapy|therapist|medication|patients?|"
    r"invest(ment|ing)|loans?|lending|insurance|banking|crypto\w*|stock trading|legal advice|"
    r"children|kids|minors|proctoring"
)
TERMS_CONFLICT = (
    rf"(scrap(e|es|ed|er|ing)|crawl\w*|harvest\w*)\b[^.]{{0,80}}\b({PLATFORMS}|amazon|google)|"
    r"bypass\w*\b[^.]{0,20}\bpaywalls?|(auto|bot)\w*[ -](follow|like|comment|apply|dm)\w*|"
    r"(buy|sell|fake)\w* (followers|likes|reviews)|download\w* youtube videos"
)


@dataclass(frozen=True)
class RiskFindings:
    personal_data: bool
    regulated_domain: bool
    single_platform_dependency: str | None
    terms_conflict: bool
    blockers: tuple[str, ...]

    @property
    def features(self) -> dict[str, object]:
        return {
            "personal_data": self.personal_data,
            "regulated_domain": self.regulated_domain,
            "single_platform_dependency": self.single_platform_dependency is not None,
            "terms_conflict": self.terms_conflict,
        }

    @property
    def score(self) -> float:
        """The level of the risk rubric that the findings correspond to."""
        levels = (
            (bool(self.blockers), 0.0),
            (self.terms_conflict, 1.0),
            (self.regulated_domain, 2.0),
            (self.single_platform_dependency is not None, 3.0),
            (self.personal_data, 4.0),
        )
        return next((level for present, level in levels if present), 5.0)


def occurrences(pattern: str, text: str) -> Iterator[re.Match[str]]:
    """Whole-word matches that are not negated or part of a defence against the thing."""
    for match in re.finditer(rf"\b(?:{pattern})\b", text, re.IGNORECASE):
        if not DEFENSIVE.search(text[: match.start()]):
            yield match


def assess_risk(text: str) -> RiskFindings:
    def found(pattern: str) -> bool:
        return next(occurrences(pattern, text), None) is not None

    blockers = [name for name, pattern in BLOCKERS if found(pattern)]
    if found(DIAGNOSIS) and not OVERSIGHT.search(text):
        blockers.append("Medical diagnosis without clinical oversight")
    platform = next(occurrences(PLATFORMS, text), None)
    return RiskFindings(
        personal_data=found(PERSONAL_DATA),
        regulated_domain=found(REGULATED),
        single_platform_dependency=platform.group(0).lower() if platform else None,
        terms_conflict=found(TERMS_CONFLICT),
        blockers=tuple(blockers),
    )
