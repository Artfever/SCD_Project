"""Caps on steps, tokens, pages and cost per run, checked before each step."""

from src.api import Spent
from src.config import Estimate, RunLimits


class Budget:
    def __init__(self, limits: RunLimits, price_per_1k_tokens: float) -> None:
        self.base = limits
        self.limits = limits.model_copy()
        self.price = price_per_1k_tokens
        self.spent = Spent()

    def spend(self, steps: int = 0, tokens: int = 0, pages: int = 0) -> float:
        """Count what was used and return the estimated cost of the tokens."""
        cost = tokens / 1000 * self.price
        self.spent.steps += steps
        self.spent.tokens += tokens
        self.spent.pages += pages
        self.spent.cost_usd = round(self.spent.cost_usd + cost, 6)
        return cost

    def exceeded_by(self, steps: int = 0, pages: int = 0) -> str | None:
        """Why the next step would not fit, or None. Token use is only known afterwards."""
        spent, limits = self.spent, self.limits
        if spent.steps + steps > limits.max_steps:
            return f"steps ({spent.steps} used of {limits.max_steps})"
        if pages and spent.pages + pages > limits.max_pages:
            return f"pages ({spent.pages} used of {limits.max_pages})"
        if spent.tokens > limits.max_tokens or (steps and spent.tokens >= limits.max_tokens):
            return f"tokens ({spent.tokens} used of {limits.max_tokens})"
        if spent.cost_usd > limits.max_cost_usd:
            return f"cost (${spent.cost_usd:.4f} used of ${limits.max_cost_usd:.4f})"
        return None

    def extension(self, steps: int, pages: int) -> Estimate:
        """One more slice of the budget: a quarter, and at least what the next step needs."""
        return Estimate(
            steps=max(steps, self.base.max_steps // 4),
            tokens=self.base.max_tokens // 4,
            pages=pages,
            cost_usd=round(self.base.max_cost_usd / 4, 6),
        )

    def extend(self, estimate: Estimate) -> None:
        """Make room for an approved estimate on top of what is already used."""
        limits, spent = self.limits, self.spent
        limits.max_steps = max(limits.max_steps, spent.steps + estimate.steps)
        limits.max_tokens = max(limits.max_tokens, spent.tokens + estimate.tokens)
        limits.max_pages = max(limits.max_pages, spent.pages + estimate.pages)
        limits.max_cost_usd = max(limits.max_cost_usd, spent.cost_usd + estimate.cost_usd)
