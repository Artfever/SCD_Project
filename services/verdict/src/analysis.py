"""How stable a verdict is, and the smallest changes that would alter it."""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, replace
from itertools import combinations

from src.config import Config
from src.engine import LABELS, Case, Decision, decide
from src.models import DIMENSIONS, Change, Dimension, Flip, Option, Sensitivity, Stability

STEP = 0.5
MAX_OPTIONS = 3
Weights = Mapping[Dimension, float]


@dataclass(frozen=True)
class Edits:
    """What a suggestion changes, in words for the card and as data for /whatif."""

    words: tuple[str, ...] = ()
    scores: tuple[tuple[Dimension, float], ...] = ()
    estimated_hours: float | None = None
    clear_blockers: bool = False

    def with_words(self, words: str) -> "Edits":
        return replace(self, words=(*self.words, words))

    def raised(self, dimension: Dimension, target: float, words: str) -> "Edits":
        others = tuple(pair for pair in self.scores if pair[0] != dimension)
        return replace(self.with_words(words), scores=(*others, (dimension, target)))

    def as_change(self) -> Change | None:
        """None when it needs two new scores, which one what-if request cannot carry."""
        if len(self.scores) > 1:
            return None
        dimension, score = self.scores[0] if self.scores else (None, None)
        return Change(
            dimension=dimension,
            score=score,
            estimated_hours=self.estimated_hours,
            clear_blockers=self.clear_blockers or None,
        )


def shift_weight(weights: Weights, dimension: Dimension, factor: float) -> dict[Dimension, float]:
    """Scale one weight and share the difference among the others in proportion."""
    changed = weights[dimension] * factor
    others = sum(value for d, value in weights.items() if d != dimension)
    freed = weights[dimension] - changed
    if not others:
        return dict(weights)
    return {
        d: changed if d == dimension else value + freed * value / others
        for d, value in weights.items()
    }


def least_confident(case: Case) -> Dimension | None:
    scored = [d for d in DIMENSIONS if case.scores.get(d) is not None]
    return min(scored, key=lambda d: case.confidences.get(d, 0.0), default=None)


def sensitivity(case: Case, weights: Weights, config: Config) -> Sensitivity:
    """Each weight up and down, and the least confident score moved up and down."""
    baseline = decide(case, weights, config).verdict
    rules = config.sensitivity
    flips: list[Flip] = []
    runs = 0

    def check(change: str, decision: Decision) -> None:
        nonlocal runs
        runs += 1
        if decision.verdict != baseline:
            flips.append(Flip(change=change, verdict=decision.verdict, score=decision.score))

    for dimension in DIMENSIONS:
        for sign, word in ((-1, "lowered"), (1, "raised")):
            shifted = shift_weight(weights, dimension, 1 + sign * rules.weight_change)
            check(
                f"{LABELS[dimension]} weight {word} by {rules.weight_change:.0%}",
                decide(case, shifted, config),
            )
    weakest_link = least_confident(case)
    if weakest_link is not None:
        score = case.scores[weakest_link]
        assert score is not None
        for sign, word in ((-1, "lower"), (1, "higher")):
            moved = min(5.0, max(0.0, score + sign * rules.score_change))
            check(
                f"{LABELS[weakest_link]} scored {rules.score_change:g} point {word}",
                decide(case.with_score(weakest_link, moved), weights, config),
            )
    return Sensitivity(runs=runs, flipped=len(flips), flips=flips)


def stability(case: Case, weights: Weights, config: Config) -> Stability:
    return "BORDERLINE" if sensitivity(case, weights, config).flipped else "STABLE"


def what_would_make_go(case: Case, weights: Weights, config: Config) -> list[Option]:
    """The smallest changes that give a stable GO, or failing that any GO.

    A verdict held back only by missing evidence has no honest "change": the card lists what is
    missing instead.
    """
    decision = decide(case, weights, config)
    if decision.verdict == "INSUFFICIENT_EVIDENCE":
        return []
    if decision.verdict == "GO" and stability(case, weights, config) == "STABLE":
        return []
    # A borderline GO is only improved by a change that makes it stable
    already_go = decision.verdict == "GO"
    case, fixes = _clear_gates(case, config)
    options: list[Option] = []
    if fixes.words and decide(case, weights, config).verdict == "GO":
        options.append(_option(case, weights, config, fixes))
        if options[0].stability == "STABLE":
            return options
    # One raised score first, two only when one is not enough
    for size in (1, 2):
        found = _raises(case, weights, config, size, fixes)
        stable = [item for item in found if item[1].stability == "STABLE"]
        useful = stable if already_go else stable or found
        if useful:
            ranked = sorted(useful, key=lambda item: item[0])
            options += [option for _, option in ranked[:MAX_OPTIONS]]
            break
    return options[:MAX_OPTIONS]


def flips_if(case: Case, weights: Weights, config: Config) -> list[Option]:
    """For a GO: the smallest single drops that would lose it."""
    if decide(case, weights, config).verdict != "GO":
        return []
    found: list[tuple[float, float, Option]] = []
    for dimension in DIMENSIONS:
        score = case.scores.get(dimension)
        if score is None:
            continue
        for target in _lower_values(score):
            lowered = case.with_score(dimension, target)
            if decide(lowered, weights, config).verdict != "GO":
                change = f"{LABELS[dimension]} drops from {score:g} to {target:g}"
                edits = Edits().raised(dimension, target, change)
                option = _option(lowered, weights, config, edits)
                found.append((score - target, -weights[dimension], option))
                break
    ranked = sorted(found, key=lambda item: item[:2])
    return [option for *_, option in ranked[:MAX_OPTIONS]]


def _clear_gates(case: Case, config: Config) -> tuple[Case, Edits]:
    """Apply what any gate failure demands, and say so in words and as data."""
    fixes = Edits()
    if case.estimated_hours is not None and case.estimated_hours > case.available_hours:
        gap = case.estimated_hours - case.available_hours
        fixes = replace(
            fixes.with_words(f"Cut the scope or add time to close a gap of {gap:g} hours"),
            estimated_hours=case.available_hours,
        )
        case = replace(case, estimated_hours=case.available_hours)
    if case.blockers:
        words = f"Remove the blocker: {'; '.join(case.blockers)}"
        fixes = replace(fixes.with_words(words), clear_blockers=True)
        case = replace(case, blockers=())
    risk = case.scores.get("risk")
    if risk is not None and risk <= config.risk_gate.blocker_score:
        target = min(5.0, config.risk_gate.blocker_score + 1)
        fixes = fixes.raised("risk", target, f"Redesign until Risk reaches at least {target:g}")
        case = case.with_score("risk", target)
    differentiation = case.scores.get("differentiation")
    needed = config.duplicate_gate.min_differentiation_to_pass
    if case.duplicate is not None and differentiation is not None and differentiation < needed:
        words = f"Differentiate from {case.duplicate} until Differentiation reaches {needed:g}"
        fixes = fixes.raised("differentiation", needed, words)
        case = case.with_score("differentiation", needed)
    return case, fixes


def _raises(
    case: Case, weights: Weights, config: Config, size: int, fixes: Edits
) -> list[tuple[tuple[float, float], Option]]:
    """For each group of `size` dimensions, the cheapest rise that reaches GO.

    A stable result is preferred over a cheaper borderline one.
    """
    found = []
    # Only a dimension that has a score and is not already full can be raised
    scored = [d for d in DIMENSIONS if (s := case.scores.get(d)) is not None and s < 5]
    for group in combinations(scored, size):
        cheapest: tuple[tuple[float, float], Option] | None = None
        for total, targets in sorted(_targets(case, group), key=lambda item: item[0]):
            changed, edits = case, fixes
            for dimension, target in targets:
                words = f"Raise {LABELS[dimension]} from {case.scores[dimension]:g} to {target:g}"
                changed = changed.with_score(dimension, target)
                edits = edits.raised(dimension, target, words)
            if decide(changed, weights, config).verdict != "GO":
                continue
            option = _option(changed, weights, config, edits)
            key = (total, -sum(weights[d] for d in group))
            if cheapest is None or option.stability == "STABLE":
                cheapest = (key, option)
            if option.stability == "STABLE":
                break
        if cheapest is not None:
            found.append(cheapest)
    return found


def _targets(
    case: Case, group: tuple[Dimension, ...]
) -> Iterator[tuple[float, list[tuple[Dimension, float]]]]:
    """Every combination of higher values for the group, with the total points added."""
    first, *rest = group
    score = case.scores[first]
    assert score is not None
    for target in _higher_values(score):
        if not rest:
            yield target - score, [(first, target)]
            continue
        for total, others in _targets(case, tuple(rest)):
            yield total + target - score, [(first, target), *others]


def _higher_values(score: float) -> Iterator[float]:
    value = score
    while value < 5:
        value = min(5.0, round(value + STEP, 2))
        yield value


def _lower_values(score: float) -> Iterator[float]:
    value = score
    while value > 0:
        value = max(0.0, round(value - STEP, 2))
        yield value


def _option(case: Case, weights: Weights, config: Config, edits: Edits) -> Option:
    decision = decide(case, weights, config)
    # A card highlights one dimension, which only makes sense when there is just one
    dimension, value = edits.scores[0] if len(edits.scores) == 1 else (None, None)
    return Option(
        change="; ".join(edits.words),
        dimension=dimension,
        new_value=value,
        new_score=decision.score,
        new_verdict=decision.verdict,
        stability=stability(case, weights, config),
        change_request=edits.as_change(),
    )
