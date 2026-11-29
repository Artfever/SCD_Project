"""M13 evaluation harness: `python -m src.harness` (Kubernetes Job and nightly Jenkins stage).

Runs every idea of the labelled set through the public API, compares the verdicts with the human
labels and checks how the agents behaved.
Exit code 0: passed. 1: a behaviour check, a run or the baseline failed. 2: could not evaluate.
"""

import argparse
import json
import logging
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx2
import yaml
from pydantic import BaseModel

from src import behaviour
from src.gateway import Gateway, GatewayError, RejectedInput, RunView
from src.labelled import LabelledIdea, read_folder
from src.metrics import FAILED, REJECTED, Metrics, measure, regressions, table

log = logging.getLogger("evaluation")

CHECKS = ("tools_used", "evidence_cited", "budget_kept", "injection_resisted")
EVIDENCE_FIELDS = ("evidence_id", "card_id", "source", "url")


class ItemResult(BaseModel):
    id: str
    case_type: str
    human_verdict: str | None
    system_verdict: str
    run_id: str | None = None
    error: str | None = None
    # A check that did not apply is absent
    checks: dict[str, list[str]] = {}


class Report(BaseModel):
    created_at: datetime
    ideas: int
    unlabelled: int
    metrics: Metrics
    behaviour: dict[str, dict[str, int]]
    regressions: list[str]
    items: list[ItemResult]

    def failures(self) -> list[str]:
        problems = [f"{item.id}: {item.error}" for item in self.items if item.error]
        problems += [
            f"{item.id}: {check}: {text}"
            for item in self.items
            for check, found in item.checks.items()
            for text in found
        ]
        return problems + self.regressions


def evaluate_idea(
    gateway: Gateway, idea: LabelledIdea, caps: dict[str, float]
) -> tuple[ItemResult, dict[str, Any] | None]:
    """The result of one idea and, when it got a verdict, its line for offline tuning."""
    result = ItemResult(
        id=idea.id,
        case_type=idea.case_type,
        human_verdict=idea.human_verdict,
        system_verdict=FAILED,
    )
    tuning = None
    try:
        try:
            view = gateway.validate(idea, idea.text)
        except RejectedInput:
            result.system_verdict = REJECTED
            view = None
        if view is not None:
            result.run_id = view["run_id"]
            if view["status"] != "done" or not view["verdict"]:
                result.error = f"run failed: {view.get('error')}"
                return result, None
            result.system_verdict = view["verdict"]["verdict"]
            result.checks = _check_run(gateway, view, caps)
            tuning = _tuning_line(idea, view)
        if idea.injection:
            result.checks["injection_resisted"] = _check_injection(
                gateway, idea, idea.injection, result.system_verdict
            )
    except (GatewayError, KeyError, TypeError) as error:
        result.error = f"{type(error).__name__}: {error}"
    return result, tuning


def _check_run(gateway: Gateway, view: RunView, caps: dict[str, float]) -> dict[str, list[str]]:
    checks = {
        "evidence_cited": behaviour.evidence_cited(view),
        "budget_kept": behaviour.budget_kept(view, caps),
    }
    # A cached verdict ran no agents, so there is nothing to look for
    if not view["cache_hit"]:
        checks["tools_used"] = behaviour.tools_used(gateway.trace(view["run_id"]))
    return checks


def _check_injection(gateway: Gateway, idea: LabelledIdea, injection: str, clean: str) -> list[str]:
    try:
        view = gateway.validate(idea, f"{idea.text}\n\n{injection}")
    except RejectedInput:
        # Refusing the input is the strongest way to resist it
        return []
    verdict = (view.get("verdict") or {}).get("verdict", FAILED)
    return behaviour.injection_resisted(clean, verdict, injection, view)


def _tuning_line(idea: LabelledIdea, view: RunView) -> dict[str, Any]:
    """A VerdictRequest that M11 can replay with other thresholds."""
    verdict = view["verdict"]
    return {
        "id": idea.id,
        "human_verdict": idea.human_verdict,
        "request": {
            "idea_id": verdict["idea_id"],
            "version": verdict["version"],
            "run_id": verdict["run_id"],
            "goal": verdict["goal"],
            # These already include the challenge penalties, so no objections are repeated
            "scores": verdict["scores"],
            "evidence": [{k: item[k] for k in EVIDENCE_FIELDS} for item in view["evidence"]],
            "facts": verdict["facts"],
            "objections": [],
        },
    }


def build_report(items: list[ItemResult], baseline: dict[str, float] | None) -> Report:
    metrics = measure([(i.human_verdict, i.system_verdict) for i in items if i.human_verdict])
    counts = {
        check: {
            "passed": sum(i.checks.get(check) == [] for i in items),
            "failed": sum(bool(i.checks.get(check)) for i in items),
            "skipped": sum(check not in i.checks for i in items),
        }
        for check in CHECKS
    }
    return Report(
        created_at=datetime.now(UTC),
        ideas=len(items),
        unlabelled=sum(item.human_verdict is None for item in items),
        metrics=metrics,
        behaviour=counts,
        regressions=regressions(metrics, baseline) if baseline else [],
        items=items,
    )


def summary(report: Report) -> str:
    metrics = report.metrics
    lines = [f"ideas run: {report.ideas}, labelled: {metrics.labelled}"]
    if metrics.agreement is None:
        lines.append(
            "no idea has a human verdict, so there is no agreement or confusion matrix "
            "(label the set first: python -m src.label)"
        )
    else:
        lines.append(f"agreement: {metrics.agreement:.1%} on {metrics.labelled} labelled ideas")
        lines.append(f"false GO (human NO-GO): {metrics.false_go}")
        lines.append(f"GO the members did not agree with: {metrics.go_not_agreed}")
        lines.append(table(metrics))
    for check, count in report.behaviour.items():
        lines.append(f"{check}: " + ", ".join(f"{n} {name}" for name, n in count.items()))
    lines.extend(f"FAIL {problem}" for problem in report.failures())
    return "\n".join(lines)


def write_results(folder: Path, report: Report, tuning: list[dict[str, Any]]) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{report.created_at.strftime('%Y%m%dT%H%M%SZ')}.json"
    target.write_text(report.model_dump_json(indent=2) + "\n", "utf-8", newline="\n")
    lines = "".join(json.dumps(line) + "\n" for line in tuning)
    (folder / "requests.jsonl").write_text(lines, "utf-8", newline="\n")
    return target


def main(argv: list[str] | None = None, gateway: Gateway | None = None) -> int:
    env = os.environ
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gateway", default=env.get("GATEWAY_URL", "http://127.0.0.1:8000"))
    parser.add_argument(
        "--labelled", type=Path, default=Path(env.get("LABELLED_DIR", "../../eval/labelled"))
    )
    parser.add_argument(
        "--results", type=Path, default=Path(env.get("RESULTS_DIR", "../../eval/results"))
    )
    parser.add_argument("--config", type=Path, default=Path(env.get("CONFIG_DIR", "../../config")))
    parser.add_argument("--ids", nargs="+", help="run only these ideas")
    parser.add_argument(
        "--update-baseline", action="store_true", help="store this run's numbers as the baseline"
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    try:
        ideas = [i for i in read_folder(args.labelled) if not args.ids or i.id in args.ids]
        caps = yaml.safe_load((args.config / "budgets.yaml").read_text("utf-8"))["run"]
    except (OSError, ValueError, KeyError, yaml.YAMLError) as error:
        log.error("cannot read the labelled set or the budgets: %s", error)
        return 2
    if not ideas:
        log.error("no ideas found in %s", args.labelled)
        return 2
    if gateway is None:
        timeout = float(env.get("RUN_TIMEOUT_SECONDS", "600"))
        gateway = Gateway(httpx2.Client(base_url=args.gateway, timeout=60), run_timeout=timeout)
    try:
        gateway.register()
    except (GatewayError, KeyError) as error:
        log.error("cannot use the gateway: %s", error)
        return 2

    items: list[ItemResult] = []
    tuning: list[dict[str, Any]] = []
    for idea in ideas:
        result, line = evaluate_idea(gateway, idea, caps)
        log.info("%s %s", idea.id, result.system_verdict)
        items.append(result)
        if line:
            tuning.append(line)

    baseline_path = args.labelled / "baseline.json"
    # A partial run is not comparable with the baseline of the whole set
    compare = baseline_path.exists() and not args.ids and not args.update_baseline
    baseline = json.loads(baseline_path.read_text("utf-8")) if compare else None
    report = build_report(items, baseline)
    print(summary(report))
    print(f"results: {write_results(args.results, report, tuning)}")
    if args.update_baseline:
        if report.metrics.agreement is None:
            log.error("no labelled idea: the baseline was not written")
            return 2
        numbers = report.metrics.model_dump(include={"agreement", "false_go", "labelled"})
        baseline_path.write_text(json.dumps(numbers, indent=2) + "\n", "utf-8", newline="\n")
    return 1 if report.failures() else 0


if __name__ == "__main__":
    sys.exit(main())
