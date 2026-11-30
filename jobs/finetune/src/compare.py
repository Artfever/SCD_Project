"""Score the test rows through a model server, with the request the scoring service sends (#27).

python -m src.compare --url http://127.0.0.1:8089/v1 --out out/cpu-tuned.jsonl
python -m src.compare --url https://.../v1beta/openai --model <name> --key-env FALLBACK_API_KEY \\
    --max-tokens 2048 --delay 4 --out out/hosted.jsonl

An interrupted run continues where it stopped. Compare the files with `python -m src.train report`.
"""

import argparse
import json
import os
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx2

from src.dataset import Row, read_rows, write_rows
from src.train import given_ids, judge, metrics, target, usable

SCORER = Path(__file__).resolve().parents[3] / "services" / "scorer"
# Run inside the scorer's folder: its package is also called src
FORMATS = """
import json, sys
from types import SimpleNamespace as Item
from src.scoring import answer_format
groups = json.load(sys.stdin)
requests = [Item(evidence=[Item(evidence_id=i) for i in ids]) for ids in groups]
print(json.dumps([answer_format(request) for request in requests]))
"""
ATTEMPTS = 3


def response_formats(rows: list[Row]) -> list[Row]:
    """The schema the scoring service would ask the server to enforce, from its own code."""
    result = subprocess.run(
        [sys.executable, "-c", FORMATS],
        cwd=SCORER,
        input=json.dumps([sorted(given_ids(row)) for row in rows]),
        capture_output=True,
        text=True,
        check=True,
    )
    formats: list[Row] = json.loads(result.stdout)
    return formats


def ask(
    client: httpx2.Client,
    url: str,
    body: Row,
    key: str | None,
    pause: float,
    sleep: Callable[[float], None],
) -> tuple[str, float]:
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    problem = ""
    for attempt in range(ATTEMPTS):
        if attempt:
            sleep(max(pause, 5.0) * attempt)
        started = time.perf_counter()
        try:
            response = client.post(
                f"{url.rstrip('/')}/chat/completions", headers=headers, json=body
            )
            response.raise_for_status()
            content = str(response.json()["choices"][0]["message"]["content"])
            return content, time.perf_counter() - started
        except (httpx2.HTTPError, KeyError, IndexError, TypeError, ValueError) as error:
            status = getattr(getattr(error, "response", None), "status_code", "")
            problem = f"{type(error).__name__} {status}".strip()
    raise SystemExit(f"stopped after {ATTEMPTS} failed requests ({problem}). Run again to resume.")


def run(
    data: Path,
    out: Path,
    url: str,
    client: httpx2.Client,
    model: str = "scorer",
    key: str | None = None,
    max_tokens: int = 400,
    delay: float = 0.0,
    sleep: Callable[[float], None] = time.sleep,
    structured: bool = True,
) -> dict[str, float | int | None]:
    rows = usable(read_rows(data))
    records = read_rows(out) if out.exists() else []
    done = {(r["idea_id"], r["dimension"]) for r in records}
    waiting = [row for row in rows if (row["idea_id"], row["dimension"]) not in done]
    for row, answer_format in zip(waiting, response_formats(waiting), strict=True):
        body: dict[str, Any] = {
            "model": model,
            "messages": row["messages"][:2],
            "temperature": 0,
            "max_tokens": max_tokens,
            # The second form is what the service sends with STRUCTURED_OUTPUT=off
            "response_format": answer_format if structured else {"type": "json_object"},
        }
        output, seconds = ask(client, url, body, key, delay, sleep)
        records.append(
            judge(row, output)
            | {
                "idea_id": row["idea_id"],
                "dimension": row["dimension"],
                "expected": target(row),
                "seconds": round(seconds, 3),
                "output": output,
            }
        )
        # Saved after every row, so that nothing is paid for twice
        write_rows(out, records)
        sleep(delay)
    return metrics(records)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/test.jsonl"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--url", required=True, help="API root, including /v1")
    parser.add_argument("--model", default="scorer")
    parser.add_argument("--key-env", help="environment variable that holds the API key")
    parser.add_argument("--max-tokens", type=int, default=400)
    parser.add_argument("--delay", type=float, default=0.0, help="seconds between requests")
    parser.add_argument("--unstructured", action="store_true", help="ask for any JSON object")
    args = parser.parse_args(argv)
    key = os.environ.get(args.key_env) if args.key_env else None
    if args.key_env and not key:
        raise SystemExit(f"{args.key_env} is not set")
    with httpx2.Client(timeout=180) as client:
        result = run(
            args.data,
            args.out,
            args.url,
            client,
            args.model,
            key,
            args.max_tokens,
            args.delay,
            structured=not args.unstructured,
        )
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
