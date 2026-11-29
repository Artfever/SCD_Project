"""Demand and pain: do independent sources show a recurring problem?"""

from src.agents.base import AgentResult, Context
from src.text import COMPLAINT


def demand_level(sources: int, platforms: int, complaints: int, growth: float) -> float:
    """The rubric level that the counts correspond to."""
    if sources >= 5 and platforms >= 2 and growth > 0:
        level = 5.0
    elif sources >= 4:
        level = 4.0 if platforms >= 2 else 3.0
    else:
        level = float(max(1, sources))
    # Sources that never describe a problem show a topic, not pain
    return level if complaints else min(level, 2.0)


def assess_demand(context: Context) -> AgentResult:
    title = context.idea.title
    evidence = context.retrieve(
        context.text,
        f"{title} problem frustrating hard slow",
        f"wish there was {title}",
    )
    niche = context.niche()
    sources = len({item.card_id for item in evidence})
    platforms = len({item.source for item in evidence})
    complaints = sum(bool(COMPLAINT.search(item.quote)) for item in evidence)
    growth = round(niche.trend_slope, 4) if niche else 0.0
    features = {
        "n_sources": sources,
        "n_platforms": platforms,
        "complaint_count": complaints,
        "trend_growth": growth,
    }
    result = AgentResult(evidence)
    result.add(
        context.judge(
            context.rubrics["demand_pain"],
            evidence,
            features,
            demand_level(sources, platforms, complaints, growth),
        )
    )
    return result
