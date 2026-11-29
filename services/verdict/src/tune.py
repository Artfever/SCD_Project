"""Offline tuning of thresholds and weights against human labels (Guide section 10, issue #33).

Usage: python -m src.tune --requests eval/results/requests.jsonl --config config/verdict.yaml

The requests file is written by the evaluation harness, one `{id, human_verdict, request}` per line.
The same rules as the service are applied, so no running system and no model is needed.
"""

import argparse
import sys
from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from itertools import permutations, product
from pathlib import Path

import yaml
from pydantic import BaseModel, ValidationError

from src.config import Config, load_config
from src.engine import Case, decide
from src.models import DIMENSIONS, Goal, VerdictName, VerdictRequest
from src.service import apply_challenge, build_case

VERDICTS: tuple[VerdictName, ...] = ("GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE")
T_GO = (60.0, 62.5, 65.0, 67.5, 70.0, 72.5, 75.0, 77.5, 80.0)
T_NO = (40.0, 42.5, 45.0, 47.5, 50.0, 52.5, 55.0, 57.5, 60.0)
FLOORS = (0.5, 1.0, 1.5, 2.0, 2.5)
WEIGHT_STEP = 5
# A GO on an idea people rejected costs this much more than any other disagreement
FALSE_GO_PENALTY = 2
SMALL_SET = 20


class LabelledRequest(BaseModel):
    id: str
    human_verdict: VerdictName
    request: VerdictRequest


@dataclass(frozen=True)
class Item:
    goal: Goal
    expected: VerdictName
    case: Case


@dataclass(frozen=True)
class Result:
    matrix: Counter[tuple[str, str]]
    total: int

    @property
    def agreement(self) -> float:
        return sum(self.matrix[v, v] for v in VERDICTS) / self.total if self.total else 0.0

    @property
    def false_go(self) -> int:
        """Predicted GO where people said NO-GO."""
        return self.matrix["NO-GO", "GO"]

    @property
    def cost(self) -> int:
        errors = self.total - sum(self.matrix[v, v] for v in VERDICTS)
        return errors + FALSE_GO_PENALTY * self.false_go


def read_requests(path: Path, config: Config) -> list[Item]:
    items = []
    for number, line in enumerate(path.read_text("utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            entry = LabelledRequest.model_validate_json(line)
        except ValidationError as error:
            raise SystemExit(f"{path}:{number}: {error}") from error
        scores, _ = apply_challenge(entry.request, config)
        items.append(
            Item(entry.request.goal, entry.human_verdict, build_case(entry.request, scores))
        )
    return items


def measure(items: Sequence[Item], config: Config) -> Result:
    matrix: Counter[tuple[str, str]] = Counter()
    for item in items:
        predicted = decide(item.case, config.weights[item.goal], config).verdict
        matrix[item.expected, predicted] += 1
    return Result(matrix, len(items))


def distance(config: Config, start: Config) -> float:
    """How far from the starting values: the tie breaker that resists overfitting."""
    now, was = config.thresholds, start.thresholds
    thresholds = (
        abs(now.t_go - was.t_go) + abs(now.t_no - was.t_no) + 10 * abs(now.floor - was.floor)
    )
    weights = sum(
        abs(config.weights[goal][d] - start.weights[goal][d])
        for goal in start.weights
        for d in DIMENSIONS
    )
    return thresholds + weights


def _threshold_candidates(config: Config) -> Iterator[Config]:
    for t_go, t_no, floor in product(T_GO, T_NO, FLOORS):
        if t_no >= t_go:
            continue
        update = {"t_go": t_go, "t_no": t_no, "floor": floor}
        yield config.model_copy(update={"thresholds": config.thresholds.model_copy(update=update)})


def _weight_candidates(config: Config, goal: Goal) -> Iterator[Config]:
    """Move a few points from one dimension to another, keeping the total at 100."""
    for source, target in permutations(DIMENSIONS, 2):
        row = dict(config.weights[goal])
        if row[source] < WEIGHT_STEP:
            continue
        row[source] -= WEIGHT_STEP
        row[target] += WEIGHT_STEP
        yield config.model_copy(update={"weights": {**config.weights, goal: row}})


def tune(items: Sequence[Item], start: Config) -> Config:
    """Thresholds first, then at most one weight transfer per goal. Only strict gains are kept."""

    def rank(config: Config) -> tuple[int, float]:
        return measure(items, config).cost, distance(config, start)

    best = min([start, *_threshold_candidates(start)], key=rank)
    for goal in sorted({item.goal for item in items}):
        candidate = min(_weight_candidates(best, goal), key=rank, default=best)
        if measure(items, candidate).cost < measure(items, best).cost:
            best = candidate
    return best


def table(result: Result) -> str:
    lines = [
        "| human \\ system | " + " | ".join(VERDICTS) + " |",
        "| --- |" + " --- |" * len(VERDICTS),
    ]
    for expected in VERDICTS:
        counts = " | ".join(str(result.matrix[expected, predicted]) for predicted in VERDICTS)
        lines.append(f"| **{expected}** | {counts} |")
    lines.append("")
    lines.append(
        f"Agreement {result.agreement:.0%} on {result.total} ideas; "
        f"false GO (GO where people said NO-GO): {result.false_go}."
    )
    return "\n".join(lines)


def report(items: Sequence[Item], start: Config, tuned: Config) -> str:
    changed = {
        "thresholds": tuned.thresholds.model_dump(),
        "weights": {goal: dict(row) for goal, row in tuned.weights.items()},
    }
    parts = [
        "## Before",
        table(measure(items, start)),
        "## After",
        table(measure(items, tuned)),
        "## Proposed values for config/verdict.yaml",
        "```yaml\n" + yaml.safe_dump(changed, sort_keys=False).strip() + "\n```",
    ]
    if len(items) < SMALL_SET:
        parts.append(
            f"> Warning: only {len(items)} labelled ideas. Values fitted to so few are unreliable."
        )
    return "\n\n".join(parts) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Tune the verdict rules on labelled ideas")
    parser.add_argument("--requests", type=Path, required=True)
    parser.add_argument("--config", type=Path, help="default: verdict.yaml in CONFIG_DIR")
    parser.add_argument("--report", type=Path, help="also write the report to this file")
    args = parser.parse_args(argv)

    start = load_config(args.config)
    items = read_requests(args.requests, start)
    if not items:
        print("No labelled ideas: label eval/labelled first (issue #32).", file=sys.stderr)
        return 1
    text = report(items, start, tune(items, start))
    print(text)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(text, "utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
