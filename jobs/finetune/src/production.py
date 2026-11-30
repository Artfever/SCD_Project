"""What the scoring model receives in production, computed by services/validators itself.

The validators choose the evidence and compute features for every dimension. Training rows must
carry the same inputs, so the validators' code runs here (in a subprocess: its package is also
called src) and stops where it would call the model.
"""

import json
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

Row = dict[str, Any]
# Takes jobs {"idea", "profile", "evidence"?, "exclude"?} and returns, for each,
# {dimension: {"evidence": [...], "features": {...}}}
Assess = Callable[[list[Row]], list[Row]]

# Runs inside the validators folder
SCRIPT = """
import json, os, sys
from pathlib import Path
from types import SimpleNamespace

import httpx2

from src.agents import AGENTS, Context
from src.models import AssessRequest, EvidenceItem
from src.rubrics import load_rubrics
from src.tools import Endpoints, Metrics, Toolbox

data = json.load(sys.stdin)
rubrics = load_rubrics(Path(data["rubrics"]))
endpoints = Endpoints(kb=data["kb"], analyst=data["analyst"])
client = httpx2.Client(timeout=60)


class Dataset(Context):
    given = None
    exclude = None

    def retrieve(self, *queries):
        if self.given is not None:
            return list(self.given)
        return [item for item in super().retrieve(*queries) if item.card_id != self.exclude]


results = []
for job in data["jobs"]:
    seen = {}

    def judge(rubric, evidence, features, feature_score):
        seen[rubric.dimension] = {
            "evidence": [item.model_dump() for item in evidence],
            "features": features,
        }
        return SimpleNamespace(score=None, claim=None)

    request = AssessRequest(idea=job["idea"], profile=job["profile"], run_id="dataset")
    metrics = Metrics()
    for name, assess in AGENTS.items():
        toolbox = Toolbox(name, client, endpoints, metrics)
        context = Dataset(request, toolbox, rubrics, judge)
        context.exclude = job.get("exclude")
        if job.get("evidence") is not None:
            context.given = [EvidenceItem(**item) for item in job["evidence"]]
        assess(context)
        # A missing service would silently give empty features: stop instead
        failed = [call for call in toolbox.calls if call.kind == "tool_call" and call.error]
        if failed:
            sys.exit(f"{failed[0].tool} failed: {failed[0].error}")
    results.append(seen)
print(json.dumps(results))
"""


def validators(folder: Path, rubrics: Path, kb_url: str, analyst_url: str) -> Assess:
    def assess(jobs: list[Row]) -> list[Row]:
        data = {
            "jobs": jobs,
            "rubrics": str(rubrics.resolve()),
            "kb": kb_url.rstrip("/"),
            "analyst": analyst_url.rstrip("/"),
        }
        done = subprocess.run(
            [sys.executable, "-c", SCRIPT],
            cwd=folder,
            input=json.dumps(data),
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=os.environ | {"PYTHONIOENCODING": "utf-8"},
        )
        if done.returncode != 0:
            raise RuntimeError(f"the validators failed: {done.stderr.strip()[-800:]}")
        results: list[Row] = json.loads(done.stdout)
        return results

    return assess


def split_idea(text: str) -> Row:
    """Title and description from a training row's "title. description" text."""
    title, _, rest = text.partition(". ")
    return {"title": title[:200] or "idea", "description": (rest or text).ljust(10)[:4000]}
