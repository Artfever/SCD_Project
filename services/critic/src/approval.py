"""Approval is required when an action would take a run over any budget cap."""

from src.models import ApprovalRequest, ApprovalResponse

FIELDS = ("tokens", "pages", "steps", "cost_usd")
# Floating point noise must not turn "exactly at the cap" into "over it"
TOLERANCE = 1e-9


def decide(request: ApprovalRequest) -> ApprovalResponse:
    over = []
    for name in FIELDS:
        spent = getattr(request.spent, name)
        extra = getattr(request.estimate, name)
        cap = getattr(request.budget, name)
        if spent + extra > cap + TOLERANCE:
            over.append(f"{name} ({spent:g} + {extra:g} > {cap:g})")
    reason = (
        f"{request.action} would go over budget for {', '.join(over)}"
        if over
        else f"{request.action} fits within the budget"
    )
    return ApprovalResponse(required=bool(over), reason=reason, estimate=request.estimate)
