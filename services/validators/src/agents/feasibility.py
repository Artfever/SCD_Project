"""Fit with this student (hours, skills, compute) and learning value."""

import re

from src.agents.base import AgentResult, Context
from src.effort import COMPUTE_RANK, Estimate, estimate
from src.text import terms

# Work that ends in a document rather than something that runs
NOT_DEMONSTRABLE = re.compile(
    r"\b(literature review|survey paper|research report|essay|study of|analysis report)\b",
    re.IGNORECASE,
)


def feasibility_level(effort: Estimate, available: float, compute_ok: bool) -> float:
    ratio = effort.hours / available
    if ratio > 2:
        level = 0.0
    elif ratio > 1.15:
        level = 1.0
    elif ratio > 1:
        level = 2.0
    elif ratio > 0.75:
        level = 3.0
    elif ratio >= 0.5 or effort.skill_overlap < 0.5:
        level = 4.0
    else:
        level = 5.0
    if effort.required_skills and not effort.matched_skills:
        level = min(level, 3.0)
    return level if compute_ok else min(level, 2.0)


def learning_level(wanted: int, new: int, demonstrable: bool) -> float:
    if wanted >= 2 and new:
        level = 5.0
    elif wanted and new:
        level = 4.0
    elif wanted or new >= 2:
        level = 3.0
    else:
        level = 2.0 if new else 1.0
    return level if demonstrable else max(0.0, level - 1)


def assess_feasibility(context: Context) -> AgentResult:
    profile, idea = context.request.profile, context.idea
    effort = estimate(idea, profile, context.request.answers)
    available = profile.available_hours
    evidence = context.retrieve(context.text, f"{idea.title} open source built project")
    compute_ok = COMPUTE_RANK[profile.compute] >= COMPUTE_RANK[effort.compute_needed]

    topics = context.terms | terms(*effort.required_skills, *(c.key for c in effort.components))
    wanted = len(terms(*profile.interests) & topics)
    new_skills = sorted(set(effort.required_skills) - set(effort.matched_skills))
    demonstrable = not NOT_DEMONSTRABLE.search(context.text)

    result = AgentResult(
        evidence,
        facts={"estimated_hours": effort.hours, "available_hours": available},
    )
    result.add(
        context.judge(
            context.rubrics["feasibility"],
            evidence,
            {
                "estimated_hours": effort.hours,
                "available_hours": available,
                "skill_overlap": effort.skill_overlap,
                "compute_needed": effort.compute_needed,
                "components": [component.key for component in effort.components],
            },
            feasibility_level(effort, available, compute_ok),
        )
    )
    result.add(
        context.judge(
            context.rubrics["learning"],
            evidence,
            {
                "wanted_skill_overlap": wanted,
                "new_skills": new_skills,
                "demonstrable_output": demonstrable,
            },
            learning_level(wanted, len(new_skills), demonstrable),
        )
    )
    return result
