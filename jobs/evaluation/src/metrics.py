"""Agreement between the system's verdicts and the human ones (Guide section 10)."""

from pydantic import BaseModel

from src.labelled import VERDICTS

# Columns for runs that produced no verdict
REJECTED = "REJECTED"
FAILED = "FAILED"
COLUMNS = (*VERDICTS, REJECTED, FAILED)


class Metrics(BaseModel):
    labelled: int
    agreement: float | None
    # The costly mistake: GO where the members said NO-GO
    false_go: int
    # Every GO the members did not agree with
    go_not_agreed: int
    confusion: dict[str, dict[str, int]]


def measure(pairs: list[tuple[str, str]]) -> Metrics:
    """`pairs` is (human verdict, system verdict) for labelled ideas only."""
    confusion: dict[str, dict[str, int]] = {
        str(human): {str(system): 0 for system in COLUMNS} for human in VERDICTS
    }
    for human, system in pairs:
        confusion[human][system] += 1
    agreed = sum(human == system for human, system in pairs)
    return Metrics(
        labelled=len(pairs),
        agreement=round(agreed / len(pairs), 4) if pairs else None,
        false_go=confusion["NO-GO"]["GO"],
        go_not_agreed=sum(human != "GO" and system == "GO" for human, system in pairs),
        confusion=confusion,
    )


def table(metrics: Metrics) -> str:
    short = {"INSUFFICIENT_EVIDENCE": "INSUFF"}
    heads = [short.get(name, name) for name in COLUMNS]
    lines = ["human \\ system".ljust(22) + "".join(head.rjust(10) for head in heads)]
    for human, row in metrics.confusion.items():
        lines.append(human.ljust(22) + "".join(str(row[name]).rjust(10) for name in COLUMNS))
    return "\n".join(lines)


def regressions(metrics: Metrics, baseline: dict[str, float]) -> list[str]:
    problems: list[str] = []
    if metrics.agreement is None:
        return problems
    if metrics.agreement < baseline["agreement"] - 1e-9:
        problems.append(f"agreement fell from {baseline['agreement']} to {metrics.agreement}")
    if metrics.false_go > baseline["false_go"]:
        problems.append(f"false GO rose from {baseline['false_go']:.0f} to {metrics.false_go}")
    return problems
