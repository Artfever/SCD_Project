"""The decision rules of Project section 5. Pure functions: the same input gives the same output.

Order: the four gates, then abstentions and confidence, then the weighted score and thresholds.
Sensitivity, what-if and tuning all call `decide`, so there is exactly one set of rules.
"""

from collections.abc import Mapping
from dataclasses import dataclass, replace

from src.config import Config
from src.models import DIMENSIONS, Dimension, Gates, VerdictName

# Learning has no floor, and a missing learning score does not stop a verdict
FLOOR_DIMENSIONS: tuple[Dimension, ...] = DIMENSIONS[:5]

LABELS: dict[Dimension, str] = {
    "demand_pain": "Demand and pain",
    "competition": "Competition",
    "differentiation": "Differentiation",
    "feasibility": "Feasibility",
    "risk": "Risk",
    "learning": "Learning and portfolio value",
}


@dataclass(frozen=True)
class Case:
    """Everything the rules look at, after challenge penalties."""

    scores: Mapping[Dimension, float | None]
    confidences: Mapping[Dimension, float]
    sources: int
    platforms: int
    estimated_hours: float | None
    available_hours: float
    blockers: tuple[str, ...] = ()
    duplicate: str | None = None

    def with_score(self, dimension: Dimension, score: float) -> "Case":
        return replace(self, scores={**self.scores, dimension: score})


@dataclass(frozen=True)
class Decision:
    verdict: VerdictName
    score: float | None
    confidence: float
    gates: Gates
    reason: str
    missing: tuple[str, ...] = ()
    weakest: Dimension | None = None


def weighted_score(case: Case, weights: Mapping[Dimension, float]) -> float | None:
    """0 to 100. Weights of dimensions without a score are left out and the rest rescaled."""
    scored = {d: s for d, s in case.scores.items() if s is not None}
    total_weight = sum(weights[d] for d in scored)
    if not total_weight:
        return None
    value = sum(weights[d] * s for d, s in scored.items()) / 5 * (100 / total_weight)
    # Rounding hides float noise, so a score that is exactly on a threshold counts as on it
    return round(value, 2)


def overall_confidence(case: Case, config: Config) -> float:
    rules = config.confidence
    mean = sum(case.confidences.get(d, 0.0) for d in DIMENSIONS) / len(DIMENSIONS)
    coverage = min(1.0, case.sources / rules.sources_for_full_credit)
    return round(rules.mean_weight * mean + rules.source_weight * coverage, 4)


def weakest_dimension(
    case: Case, weights: Mapping[Dimension, float], among: tuple[Dimension, ...] = DIMENSIONS
) -> Dimension | None:
    """Lowest score; on a tie the heavier dimension, then the order of the description."""
    scored = [d for d in among if case.scores.get(d) is not None]
    return min(scored, key=lambda d: (case.scores[d], -weights[d]), default=None)


def decide(case: Case, weights: Mapping[Dimension, float], config: Config) -> Decision:
    score = weighted_score(case, weights)
    confidence = overall_confidence(case, config)
    gates = Gates()

    def result(
        verdict: VerdictName,
        reason: str,
        missing: tuple[str, ...] = (),
        weakest: Dimension | None = None,
    ) -> Decision:
        return Decision(verdict, score, confidence, gates, reason, missing, weakest)

    rules = config.evidence_gate
    gaps = []
    if case.sources < rules.min_sources:
        gaps.append(f"independent sources: {case.sources} found, {rules.min_sources} needed")
    if case.platforms < rules.min_platforms:
        gaps.append(f"platforms: {case.platforms} found, {rules.min_platforms} needed")
    if gaps:
        gates.evidence = "fail"
        return result("INSUFFICIENT_EVIDENCE", "Not enough independent evidence.", tuple(gaps))
    gates.evidence = "pass"

    if case.estimated_hours is None:
        return result(
            "INSUFFICIENT_EVIDENCE",
            "The build effort could not be estimated.",
            ("an estimate of the build effort",),
        )
    if case.estimated_hours > case.available_hours:
        gates.feasibility = "fail"
        gap = case.estimated_hours - case.available_hours
        return result(
            "NO-GO",
            f"Needs about {case.estimated_hours:g} hours but {case.available_hours:g} are "
            f"available: {gap:g} hours short.",
            weakest="feasibility",
        )
    gates.feasibility = "pass"

    risk = case.scores.get("risk")
    blockers = case.blockers
    if not blockers and risk is not None and risk <= config.risk_gate.blocker_score:
        blockers = (f"risk scored {risk:g} of 5",)
    if blockers:
        gates.risk = "fail"
        return result("NO-GO", f"Blocker: {'; '.join(blockers)}.", weakest="risk")
    gates.risk = "pass"

    differentiation = case.scores.get("differentiation")
    needed = config.duplicate_gate.min_differentiation_to_pass
    if case.duplicate is not None and (differentiation is None or differentiation < needed):
        gates.duplicate = "fail"
        return result(
            "NO-GO",
            f"{case.duplicate} already offers the same core features and differentiation is "
            f"below {needed:g}.",
            weakest="differentiation",
        )
    gates.duplicate = "pass"

    abstained = tuple(d for d in FLOOR_DIMENSIONS if case.scores.get(d) is None)
    if abstained or score is None:
        return result(
            "INSUFFICIENT_EVIDENCE",
            "Some dimensions could not be scored from the evidence.",
            tuple(f"evidence to score {LABELS[d]}" for d in abstained),
        )
    thresholds = config.thresholds
    if confidence < thresholds.min_confidence:
        return result(
            "INSUFFICIENT_EVIDENCE",
            "The scores are not confident enough to decide.",
            (f"confidence is {confidence:.2f}, {thresholds.min_confidence:.2f} needed",),
        )

    breaches = tuple(d for d in FLOOR_DIMENSIONS if _below(case.scores[d], thresholds.floor))
    weakest = weakest_dimension(case, weights, breaches or DIMENSIONS)
    assert weakest is not None  # every floor dimension has a score here
    if score >= thresholds.t_go and not breaches:
        return result(
            "GO", f"Score {score:g} reaches {thresholds.t_go:g} with no weak spot.", weakest=weakest
        )
    if score >= thresholds.t_no:
        why = (
            f"{LABELS[weakest]} is below the floor of {thresholds.floor:g}"
            if breaches
            else f"score {score:g} is below {thresholds.t_go:g}"
        )
        return result("PIVOT", f"Change direction: {why}.", weakest=weakest)
    return result("NO-GO", f"Score {score:g} is below {thresholds.t_no:g}.", weakest=weakest)


def _below(score: float | None, floor: float) -> bool:
    return score is not None and score < floor
