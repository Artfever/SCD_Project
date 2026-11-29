"""Append-only JSON lines on a volume: one file per run, one for verdicts, one per drift report."""

import json
import logging
import re
import sys
import threading
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from src.models import RUN_ID_PATTERN, TraceRecord, VerdictRecord

log = logging.getLogger("agentops")

# The volume keeps everything; container logs only need enough to follow a run
LOG_PAYLOAD = 500


class RunTooLargeError(Exception):
    """The trace of one run grew past the limit."""


class TraceStore:
    def __init__(self, root: Path, max_run_bytes: int) -> None:
        self.root = root
        self.max_run_bytes = max_run_bytes
        self._lock = threading.Lock()
        # Parsed files, kept until their size or time of change moves
        self._cache: dict[Path, tuple[tuple[int, int], list[TraceRecord]]] = {}

    def check_writable(self) -> None:
        """Raise OSError when the volume cannot take a new record."""
        self.root.mkdir(parents=True, exist_ok=True)
        probe = self.root / f".probe-{uuid.uuid4().hex}"
        probe.write_text("ok", "utf-8")
        probe.unlink()

    def append(self, records: list[TraceRecord]) -> None:
        by_run: dict[str, list[TraceRecord]] = {}
        for record in records:
            by_run.setdefault(record.run_id, []).append(record)
        with self._lock:
            # Check every run first so a batch is stored whole or not at all
            blocks = {run: self._block(run, rows) for run, rows in by_run.items()}
            for run_id, block in blocks.items():
                path = self._run_path(run_id)
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("ab") as handle:
                    handle.write(block)
        for record in records:
            _log_line(record)

    def _block(self, run_id: str, records: list[TraceRecord]) -> bytes:
        block = "".join(record.model_dump_json() + "\n" for record in records).encode()
        path = self._run_path(run_id)
        size = path.stat().st_size if path.exists() else 0
        if size + len(block) > self.max_run_bytes:
            raise RunTooLargeError(f"trace of {run_id} is larger than {self.max_run_bytes} bytes")
        return block

    def records(self, run_id: str) -> list[TraceRecord]:
        """The records of one run in step order. Empty for an unknown or unsafe run id."""
        if not re.fullmatch(RUN_ID_PATTERN, run_id):
            return []
        return sorted(self._read(self._run_path(run_id)), key=lambda r: r.step_id)

    def runs(self) -> Iterator[tuple[str, list[TraceRecord]]]:
        for path in sorted((self.root / "traces").glob("*.jsonl")):
            if records := self._read(path):
                yield path.stem, records

    def add_verdict(self, verdict: VerdictRecord) -> None:
        entry = verdict.model_dump(mode="json") | {"received_at": _now()}
        with self._lock:
            self.root.mkdir(parents=True, exist_ok=True)
            with (self.root / "verdicts.jsonl").open("ab") as handle:
                handle.write((json.dumps(entry) + "\n").encode())

    def verdicts(self) -> list[VerdictRecord]:
        """The newest verdict of every run, idea and version."""
        latest: dict[tuple[str, str, int], VerdictRecord] = {}
        for line in _lines(self.root / "verdicts.jsonl"):
            try:
                verdict = VerdictRecord.model_validate_json(line)
            except ValidationError:
                log.warning("skipping a damaged verdict line")
                continue
            latest[(verdict.run_id, verdict.idea_id, verdict.version)] = verdict
        return list(latest.values())

    def add_drift(self, report: dict[str, Any]) -> None:
        folder = self.root / "drift"
        folder.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
        partial = folder / f"{stamp}.part"
        partial.write_text(json.dumps(report, indent=2), "utf-8")
        partial.replace(folder / f"{stamp}.json")

    def latest_drift(self) -> dict[str, Any] | None:
        for path in sorted((self.root / "drift").glob("*.json"), reverse=True):
            try:
                report: dict[str, Any] = json.loads(path.read_text("utf-8"))
            except (OSError, ValueError):
                log.warning("skipping a damaged drift report: %s", path.name)
                continue
            return report
        return None

    def _run_path(self, run_id: str) -> Path:
        return self.root / "traces" / f"{run_id}.jsonl"

    def _read(self, path: Path) -> list[TraceRecord]:
        try:
            stat = path.stat()
        except FileNotFoundError:
            return []
        state = (stat.st_mtime_ns, stat.st_size)
        cached = self._cache.get(path)
        if cached and cached[0] == state:
            return cached[1]
        records = []
        # A sender that retried may have written the same line twice
        for line in dict.fromkeys(_lines(path)):
            try:
                records.append(TraceRecord.model_validate_json(line))
            except ValidationError:
                log.warning("skipping a damaged line in %s", path.name)
        self._cache[path] = (state, records)
        return records


def _lines(path: Path) -> list[str]:
    try:
        text = path.read_text("utf-8")
    except FileNotFoundError:
        return []
    return [line for line in text.split("\n") if line]


def _log_line(record: TraceRecord) -> None:
    short = record.model_dump()
    short["input"] = record.input[:LOG_PAYLOAD]
    short["output"] = record.output[:LOG_PAYLOAD]
    sys.stdout.write(json.dumps(short) + "\n")
    sys.stdout.flush()


def _now() -> str:
    return datetime.now(UTC).isoformat()
