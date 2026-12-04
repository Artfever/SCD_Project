"""The Ideator: turn analyst gaps that fit the student into ideas that cite them."""

import hashlib
import re
from collections import Counter

from pydantic import BaseModel, Field

from src.llm import Model
from src.models import Call, Gap, Idea, IdeateRequest, Niche, Profile
from src.prompts import Prompt
from src.text import STOP_TERMS, clean, excerpt, is_suspicious, terms

AGENT = "ideator"
STATUS_BONUS = {"rising": 1.0, "flat": 0.25, "declining": -0.5, "saturated": -1.0}
HEAVY_COMPUTE = re.compile(r"\b(?:train(?:ing)?|gpus?|fine-?tun\w*)\b", re.IGNORECASE)
# Work that rarely fits in a small number of hours
LARGE_SCOPE = re.compile(r"\b(?:marketplace|payments?|mobile|real-?time|hardware)\b", re.IGNORECASE)
MODEL_WORDS = re.compile(r"\b(?:ai|ml|llms?|models?|agents?|agentic)\b", re.IGNORECASE)
SMALL_BUDGET_HOURS = 80
MOBILE_HOURS = 150
MOBILE_SKILLS = {"android", "kotlin", "swift", "flutter", "ios", "react native"}
WEB_SKILLS = {"react", "javascript", "typescript", "html", "css", "vue", "angular", "next.js"}

# Fillers that start a forum sentence and say nothing about the problem
LEAD = re.compile(
    r"^(?:(?:to my knowledge|honestly|also|but|and|so|i think|imo|unfortunately|currently"
    r"|right now|this also)[,:]?\s+)+",
    re.IGNORECASE,
)
PHRASES: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (prefix, re.compile(pattern, re.IGNORECASE))
    for prefix, pattern in (
        (
            "",
            r"\bthere(?: is|'s| are)(?: currently| still)? no (?:good |easy |simple |decent )?"
            r"(?P<phrase>[^.,;!?]+)",
        ),
        ("", r"\bi wish (?:there (?:was|were) |i could |i had )?(?:a |an )?(?P<phrase>[^.,;!?]+)"),
        ("Easier way to ", r"\bno (?:good|easy|simple|decent) way to (?P<phrase>[^.,;!?]+)"),
        ("Easier way to ", r"\b(?:hard|difficult|painful|tedious) to (?P<phrase>[^.,;!?]+)"),
        ("Help with ", r"\bstrugg\w+ (?:with|to) (?P<phrase>[^.,;!?]+)"),
        ("", r"\b(?:need|needs|want|looking for) (?:a |an )(?P<phrase>[^.,;!?]+)"),
    )
)
# Words a title must not end with
TRAILING = set(
    "a about above an and are as at be below but by for from if in into is my of on or so than "
    "that the to under which with without your".split()
)
PHRASE_WORDS = 8
TITLE_LIMIT = 80


class Draft(BaseModel):
    title: str = Field(min_length=3, max_length=TITLE_LIMIT)
    description: str = Field(min_length=20, max_length=600)
    evidence_ids: list[str] = Field(min_length=1)


def shape(profile: Profile) -> str:
    """The kind of first version the student's skills and hours allow."""
    skills = {skill.lower() for skill in profile.skills}
    if profile.available_hours < SMALL_BUDGET_HOURS:
        return "A single-page web app" if skills & WEB_SKILLS else "A command-line tool"
    if skills & MOBILE_SKILLS and profile.available_hours >= MOBILE_HOURS:
        return "A mobile app"
    if skills and not skills & WEB_SKILLS:
        return "A command-line tool with a small API"
    return "A web app"


def niche_label(niche: Niche | None, gap: Gap) -> str:
    # Analyst niche names look like "coding / agentic / models"
    name = clean(niche.name if niche else gap.niche_id)
    return ", ".join(part.strip() for part in name.split("/") if part.strip()) or "general"


def title_from(problem: str, niche: str) -> str:
    """A short readable title from a raw complaint sentence."""
    text = LEAD.sub("", clean(problem).replace("’", "'"))
    for prefix, pattern in PHRASES:
        if match := pattern.search(text):
            words = match["phrase"].split()[:PHRASE_WORDS]
            while words and words[-1].lower() in TRAILING:
                words.pop()
            if len(words) >= 2:
                title = prefix + " ".join(words)
                return (title[0].upper() + title[1:])[:TITLE_LIMIT]
    # No known phrasing: the start of the problem reads better than a list of its keywords
    words = re.split(r"[.,;:!?(]", text)[0].split()[:PHRASE_WORDS]
    while words and words[-1].lower() in TRAILING:
        words.pop()
    if len(words) >= 3:
        title = " ".join(words)
        return (title[0].upper() + title[1:])[:TITLE_LIMIT]
    return f"{niche.split(',')[0].strip().capitalize()}: open problem"[:TITLE_LIMIT]


def fit(profile: Profile, gap: Gap, niche: Niche | None) -> tuple[float, str]:
    """How well a gap suits the student, and the reason in words."""
    niche_text = " ".join([niche.name, *niche.terms]) if niche else ""
    text = f"{niche_text} {gap.description}"
    found = terms(text) - STOP_TERMS
    interests = [value for value in profile.interests if terms(value) & found]
    skills = [value for value in profile.skills if terms(value) & found]
    status = niche.status if niche else "flat"
    score = 3.0 * len(interests) + 1.5 * len(skills) + STATUS_BONUS.get(status, 0.0)
    score += min(gap.score * 10, 1.0) + min(gap.sources, 3) * 0.2
    if profile.compute == "laptop" and HEAVY_COMPUTE.search(text):
        score -= 1.0
    if profile.available_hours < SMALL_BUDGET_HOURS and LARGE_SCOPE.search(text):
        score -= 1.0
    reasons = []
    if interests:
        reasons.append(f"matches your interest in {', '.join(interests[:3])}")
    if skills:
        reasons.append(f"uses your {', '.join(skills[:3])} skills")
    reasons.append(f"the niche is {status}")
    reasons.append(f"about {profile.available_hours} hours are available")
    sentence = "; ".join(reasons)
    return score, sentence[0].upper() + sentence[1:] + "."


def compute_note(profile: Profile, text: str) -> str:
    if not MODEL_WORDS.search(text):
        return ""
    return {
        "laptop": " Use small models that run on a laptop.",
        "free_gpu": " Use models that fit a free GPU.",
        "paid": " A hosted model may be used.",
    }[profile.compute]


def template_draft(profile: Profile, problem: str, niche: str, evidence_ids: list[str]) -> Draft:
    skills = ", ".join(profile.skills[:3]) or "your current skills"
    description = (
        f'{shape(profile)} for the {niche} niche that addresses this reported problem: "'
        f'{excerpt(problem, terms(problem), 200)}".{compute_note(profile, f"{niche} {problem}")} '
        f"Keep the first version within {profile.available_hours:g} hours, the time you have, "
        f"using {skills}."
    )
    return Draft(
        title=title_from(problem, niche),
        description=description[:600],
        evidence_ids=evidence_ids,
    )


class Ideator:
    def __init__(self, model: Model | None, prompt: Prompt | None, metrics: Counter[str]) -> None:
        self.model = model
        self.prompt = prompt
        self.metrics = metrics

    def propose(self, request: IdeateRequest) -> tuple[list[Idea], list[Call]]:
        profile = request.profile
        niches = {niche.id: niche for niche in request.niches}
        ranked = sorted(
            ((fit(profile, gap, niches.get(gap.niche_id)), gap) for gap in request.gaps),
            key=lambda pair: (-pair[0][0], -pair[1].score, pair[1].id),
        )
        taken = {title.casefold().strip() for title in request.exclude_titles}
        ideas: list[Idea] = []
        calls: list[Call] = []
        for (_, reason), gap in ranked:
            if len(ideas) >= request.count:
                break
            evidence_ids = list(dict.fromkeys(value for value in gap.evidence_ids if value.strip()))
            if is_suspicious(gap.description):
                self.metrics["blocked_injections"] += 1
                self.metrics["dropped_gaps"] += 1
                continue
            # No evidence, no idea
            if not evidence_ids or not clean(gap.description):
                self.metrics["dropped_gaps"] += 1
                continue
            niche = niche_label(niches.get(gap.niche_id), gap)
            draft = template_draft(profile, gap.description, niche, evidence_ids)
            # Excluding by the template title also skips gaps used in earlier rounds
            if draft.title.casefold() in taken:
                continue
            if self.model is not None and self.prompt is not None:
                phrased, made = self._phrase(
                    profile, gap, niche, evidence_ids, taken, request.run_id
                )
                calls += made
                draft = phrased or draft
            taken.add(draft.title.casefold())
            digest = hashlib.sha256(f"{gap.id}|{draft.title}".encode()).hexdigest()[:10]
            ideas.append(
                Idea(
                    ref=f"idea_{digest}",
                    title=draft.title,
                    description=draft.description,
                    niche_id=gap.niche_id,
                    gap_id=gap.id,
                    gap_evidence_ids=list(dict.fromkeys(draft.evidence_ids)),
                    fit_reason=reason,
                )
            )
        self.metrics["ideas"] += len(ideas)
        return ideas, calls

    def _phrase(
        self,
        profile: Profile,
        gap: Gap,
        niche: str,
        evidence_ids: list[str],
        taken: set[str],
        run_id: str,
    ) -> tuple[Draft | None, list[Call]]:
        assert self.model is not None and self.prompt is not None
        messages = self.prompt.messages(
            problem=clean(gap.description),
            niche=niche,
            shape=shape(profile),
            hours=str(profile.available_hours),
            skills=", ".join(profile.skills) or "not stated",
            evidence_ids=", ".join(evidence_ids),
        )

        def accept(draft: Draft) -> bool:
            return (
                set(draft.evidence_ids) <= set(evidence_ids)
                and draft.title.casefold().strip() not in taken
                and not is_suspicious(f"{draft.title}\n{draft.description}")
            )

        return self.model.ask(AGENT, messages, Draft, accept, run_id)
