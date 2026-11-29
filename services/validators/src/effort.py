"""A deterministic, explainable estimate of the hours the first version needs.

A base for any small working product plus a fixed cost per component the text asks for. Knowing at
least half of the needed skills takes 15 percent off; knowing none adds 25 percent. Team size is
not applied here because it already multiplies the available hours.
"""

import re
from dataclasses import dataclass

from src.models import Compute, Idea, Profile, Question
from src.text import terms

BASE_HOURS = 40.0
COMPUTE_RANK: dict[Compute, int] = {"laptop": 0, "free_gpu": 1, "paid": 2}
SHORT_IDEA_TERMS = 5
AUDIENCE_QUESTION = "audience_problem"
MAX_COMPONENT_QUESTIONS = 3


@dataclass(frozen=True)
class Component:
    key: str
    label: str
    hours: float
    pattern: str
    skill: str | None = None
    compute: Compute = "laptop"
    # Whether a first version could reasonably be built without it
    optional: bool = False


COMPONENTS = (
    Component(
        "accounts",
        "user accounts and login",
        12,
        r"log[ -]?in|sign[ -]?(up|in)|accounts?|authentication",
        "web",
        optional=True,
    ),
    Component(
        "mobile",
        "a mobile app",
        50,
        r"mobile|android|ios|iphone|smartphone app",
        "mobile",
        optional=True,
    ),
    Component(
        "payments",
        "payments",
        25,
        r"payments?|billing|subscriptions?|checkout|stripe",
        "web",
        optional=True,
    ),
    Component(
        "realtime",
        "real-time features",
        25,
        r"real[ -]?time|live chat|chat rooms?|messaging|websockets?|collaborative",
        "web",
        optional=True,
    ),
    Component("web", "a web interface", 15, r"web ?(app|site|page)|website|dashboard", "web"),
    Component("llm", "language model features", 20, r"llms?|gpt|chat ?bots?|rag|ai|summari[sz]\w+"),
    Component(
        "training",
        "training a model",
        60,
        r"train(s|ing)? (a |an |our |my )?(\w+ ){0,3}models?|fine[ -]?tun\w+|"
        r"machine learning model",
        "ml",
        "free_gpu",
    ),
    Component(
        "large_model",
        "training a large model from scratch",
        600,
        r"train(s|ing)? (a |an |our |my )?(large|foundation) (\w+ )?models?|from scratch llm",
        "ml",
        "paid",
    ),
    Component(
        "vision",
        "computer vision",
        40,
        r"computer vision|image recognition|object detection|face recognition|ocr",
        "ml",
    ),
    Component(
        "hardware",
        "hardware",
        50,
        r"hardware|sensors?|arduino|raspberry|iot|drones?|robots?",
        "hardware",
    ),
    Component("scraping", "collecting data by scraping", 25, r"scrap(e|es|ed|er|ing)|crawl\w*"),
    Component("marketplace", "a two-sided marketplace", 60, r"marketplace|buyers and sellers"),
    Component(
        "extension",
        "an extension or third-party integration",
        15,
        r"browser extension|plug-?in|integrat\w+",
        optional=True,
    ),
    Component("blockchain", "blockchain", 50, r"blockchain|smart contracts?|web3", "blockchain"),
)

SKILLS: dict[str, frozenset[str]] = {
    "web": frozenset(
        {"web", "react", "javascript", "typescript", "node", "node.js", "html", "css", "django"}
        | {"flask", "fastapi", "vue", "angular", "next.js", "php", "rails"}
    ),
    "mobile": frozenset(
        {"mobile", "android", "ios", "kotlin", "swift", "flutter", "react native", "dart"}
    ),
    "ml": frozenset(
        {"ml", "ai", "machine learning", "deep learning", "pytorch", "tensorflow", "data science"}
    ),
    "hardware": frozenset(
        {"hardware", "arduino", "raspberry pi", "embedded", "electronics", "iot"}
    ),
    "blockchain": frozenset({"blockchain", "solidity", "web3"}),
}

NEGATED = re.compile(r"\b(no|not|without|never)\s+(\w+\s+)?$", re.IGNORECASE)
DECLINED = re.compile(r"^\s*(no\b|nope|not\b|n\b|without|skip|later)", re.IGNORECASE)


@dataclass(frozen=True)
class Estimate:
    hours: float
    components: tuple[Component, ...]
    required_skills: tuple[str, ...]
    matched_skills: tuple[str, ...]
    compute_needed: Compute

    @property
    def skill_overlap(self) -> float:
        if not self.required_skills:
            return 1.0
        return round(len(self.matched_skills) / len(self.required_skills), 2)


def description(idea: Idea, answers: dict[str, str]) -> str:
    """The idea with what the student added when asked about audience and problem."""
    extra = answers.get(AUDIENCE_QUESTION, "").strip()[:500]
    return f"{idea.description} {extra}".strip()


def mentioned(pattern: str, text: str) -> bool:
    """The pattern occurs as whole words and not only negated ("no payments")."""
    return any(
        not NEGATED.search(text[: match.start()])
        for match in re.finditer(rf"\b({pattern})\b", text, re.IGNORECASE)
    )


def detected(idea: Idea, answers: dict[str, str]) -> list[Component]:
    text = f"{idea.title}. {description(idea, answers)}"
    return [
        component
        for component in COMPONENTS
        if mentioned(component.pattern, text)
        and not (component.optional and DECLINED.match(answers.get(f"needs_{component.key}", "")))
    ]


def estimate(idea: Idea, profile: Profile, answers: dict[str, str]) -> Estimate:
    components = detected(idea, answers)
    required = sorted({c.skill for c in components if c.skill})
    known = {skill.strip().lower() for skill in profile.skills}
    matched = [category for category in required if known & SKILLS[category]]
    hours = BASE_HOURS + sum(component.hours for component in components)
    if required and len(matched) / len(required) >= 0.5:
        hours *= 0.85
    elif required and not matched:
        hours *= 1.25
    least: Compute = "laptop"
    compute = max((c.compute for c in components), key=COMPUTE_RANK.__getitem__, default=least)
    return Estimate(
        float(round(hours)), tuple(components), tuple(required), tuple(matched), compute
    )


def questions(idea: Idea, profile: Profile, answers: dict[str, str]) -> list[Question]:
    """Only what can change the result: what is searched for, or whether the effort fits."""
    asked: list[Question] = []
    too_short = len(terms(idea.title, idea.description)) < SHORT_IDEA_TERMS
    if too_short and not answers.get(AUDIENCE_QUESTION, "").strip():
        asked.append(
            Question(
                id=AUDIENCE_QUESTION,
                question="Who is it for, and what problem does it solve for them?",
                why="The description is too short to find reliable evidence.",
            )
        )
    available = profile.available_hours
    current = estimate(idea, profile, answers)
    open_parts = [c for c in current.components if c.optional and f"needs_{c.key}" not in answers]
    if current.hours <= available or not open_parts:
        return asked
    declined_all = answers | {f"needs_{c.key}": "no" for c in open_parts}
    if estimate(idea, profile, declined_all).hours > available:
        return asked
    for component in sorted(open_parts, key=lambda c: -c.hours)[:MAX_COMPONENT_QUESTIONS]:
        asked.append(
            Question(
                id=f"needs_{component.key}",
                question=f"Does the first version need {component.label}? (yes or no)",
                why=(
                    f"With everything the estimate is {current.hours:.0f} hours and you have "
                    f"{available:.0f}; leaving parts out can make it fit."
                ),
            )
        )
    return asked
