"""Legal, privacy, safety and platform-dependency concerns."""

from src.agents.base import AgentResult, Context
from src.risk_rules import assess_risk


def assess_risk_agent(context: Context) -> AgentResult:
    # The rules read the student's own idea only: evidence cannot add or remove a blocker
    findings = assess_risk(context.text)
    title = context.idea.title
    evidence = context.retrieve(context.text, f"{title} privacy legal terms API limits")
    result = AgentResult(evidence, facts={"blockers": list(findings.blockers)})
    result.add(context.judge(context.rubrics["risk"], evidence, findings.features, findings.score))
    return result
