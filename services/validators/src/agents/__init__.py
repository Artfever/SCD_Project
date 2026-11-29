"""The four validation agents, each with its own rubrics, tools and features."""

from collections.abc import Callable

from src.agents.base import AgentResult, Context
from src.agents.demand import assess_demand
from src.agents.feasibility import assess_feasibility
from src.agents.market import assess_market
from src.agents.risk import assess_risk_agent
from src.models import Agent

AGENTS: dict[Agent, Callable[[Context], AgentResult]] = {
    "demand": assess_demand,
    "market": assess_market,
    "feasibility": assess_feasibility,
    "risk": assess_risk_agent,
}

__all__ = ["AGENTS", "AgentResult", "Context"]
