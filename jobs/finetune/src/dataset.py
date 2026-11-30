"""Training data for the scoring model (Guide section 6.1).

python -m src.dataset draft  --ideas 60 --out data/drafts.jsonl   # labels drafted by M10
python -m src.dataset review --file data/drafts.jsonl             # check rows by hand
python -m src.dataset split  --file data/drafts.jsonl --out data  # train.jsonl and test.jsonl
python -m src.dataset report --file data/drafts.jsonl

Drafting needs the knowledge base, the niche analyst and the scorer.
"""

import argparse
import hashlib
import json
import os
import sys
import time
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx2
import yaml

from src.production import Assess, split_idea, validators

DIMENSIONS = (
    "demand_pain",
    "competition",
    "differentiation",
    "feasibility",
    "risk",
    "learning",
)
MIN_ROWS = 300
MIN_CHECKED = 60
TEST_SHARE = 0.2
# Failures in a row after which drafting stops, for example when a daily quota is used up
MAX_FAILURES = 8
# Queries spread over the card collection so that ideas differ
TOPICS = (
    "productivity",
    "developer tools",
    "education",
    "finance",
    "health",
    "games",
    "security",
    "data",
    "design",
    "automation",
    "music",
    "travel",
    "writing",
    "communication",
    "hardware",
)

Row = dict[str, Any]

# Varied students: from one with a few free hours to a team with many
PROFILES: tuple[Row, ...] = tuple(
    {
        "user_id": f"sample_{number}",
        "skills": skills,
        "hours_per_week": hours,
        "weeks_available": weeks,
        "team_size": team,
        "compute": compute,
        "goal": "portfolio",
        "interests": interests,
        "version": 1,
    }
    for number, (skills, hours, weeks, team, compute, interests) in enumerate(
        [
            (["python", "react"], 15, 12, 2, "laptop", ["education", "productivity"]),
            ([], 2, 6, 1, "laptop", ["games"]),
            (["excel"], 4, 8, 1, "laptop", ["finance"]),
            (["python", "machine learning"], 10, 10, 1, "free_gpu", ["ai", "data"]),
            (["javascript"], 6, 8, 1, "laptop", ["web", "design"]),
            (["python", "react", "docker", "kubernetes"], 25, 16, 2, "paid", ["devtools"]),
        ]
    )
)


def read_rows(path: Path) -> list[Row]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text("utf-8").split("\n") if line]


def write_rows(path: Path, rows: list[Row]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".part")
    text = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    partial.write_text(text, "utf-8", newline="\n")
    partial.replace(path)


def load_rubrics(folder: Path) -> dict[str, Any]:
    return {d: yaml.safe_load((folder / f"{d}.yaml").read_text("utf-8")) for d in DIMENSIONS}


def training_row(idea_id: str, dimension: str, messages: list[Row], answer: Row) -> Row:
    """One line in chat format plus the fields needed for review and splitting."""
    # Same keys and order as the scorer asks a model for
    if answer.get("abstained"):
        target = {"reason": answer["reason"], "evidence_ids": [], "score": 0, "confidence": 0}
    else:
        target = {k: answer[k] for k in ("reason", "evidence_ids", "score", "confidence")}
    target["abstain"] = bool(answer.get("abstained"))
    reply = {"role": "assistant", "content": json.dumps(target, ensure_ascii=False)}
    return {
        "idea_id": idea_id,
        "dimension": dimension,
        "checked": False,
        "checked_by": None,
        "labelled_by": answer["model"],
        "messages": [*messages, reply],
    }


def sample_ideas(kb: httpx2.Client, count: int, excluded: set[str]) -> list[Row]:
    ideas: dict[str, Row] = {}
    # Ask for more when many cards are excluded
    per_topic = (count + len(excluded)) // len(TOPICS) + 2
    for topic in TOPICS:
        response = kb.post("/search", json={"query": topic, "k": min(per_topic, 50)})
        response.raise_for_status()
        for hit in response.json()["results"]:
            if hit["card_id"] not in excluded:
                ideas.setdefault(hit["card_id"], hit)
    # A fixed pseudo random order: the same cards give the same sample
    ordered = sorted(ideas, key=lambda card: hashlib.sha256(card.encode()).hexdigest())
    return [ideas[card] for card in ordered[:count]]


def student_of(idea_id: str) -> Row:
    """The same sample student for the same idea."""
    return PROFILES[int(hashlib.sha256(idea_id.encode()).hexdigest(), 16) % len(PROFILES)]


def draft(
    kb: httpx2.Client,
    scorer: httpx2.Client,
    assess: Assess,
    rubrics: dict[str, Any],
    path: Path,
    count: int,
    excluded: set[str],
    delay: float = 0.0,
    sleep: Callable[[float], None] = time.sleep,
    written: list[Row] | None = None,
) -> Counter[str]:
    """Append drafted rows. Safe to stop and run again: finished pairs are skipped.

    The evidence and features of each request are what the validators would send. An abstention of
    the labelling model is kept as a row, so that the scoring model learns to abstain.
    `delay` seconds pass between two requests, to stay under the rate limit of a hosted model.
    """
    rows = read_rows(path)
    done = {(row["idea_id"], row["dimension"]) for row in rows}
    result: Counter[str] = Counter()
    failures = 0
    # Hand-written ideas come first: they cover what sampled cards rarely do
    ideas = [*(written or []), *sample_ideas(kb, count, excluded)]
    for idea in ideas:
        idea_id = idea["id"] if "text" in idea else idea["card_id"]
        wanted = [d for d in idea.get("dimensions", DIMENSIONS) if (idea_id, d) not in done]
        if not wanted:
            continue
        if "text" in idea:
            text = f"{idea['title']}. {idea['text']}"[:1000]
        else:
            response = kb.get(f"/cards/{idea_id}")
            response.raise_for_status()
            card = response.json()
            parts = dict.fromkeys([card["name"], card["summary"]])
            text = ". ".join(parts)[:1000]
        number = idea.get("student")
        profile = student_of(idea_id) if number is None else PROFILES[number]
        # The idea's own card must not count as evidence or as a competitor
        job = {"idea": split_idea(text), "profile": profile, "exclude": idea_id}
        seen = assess([job])[0]
        for dimension in wanted:
            found = seen.get(dimension)
            if not found or not found["evidence"]:
                # The validators abstain without asking a model
                result["no_evidence"] += 1
                continue
            evidence = [
                {"evidence_id": e["evidence_id"], "quote": e["quote"][:4000], "source": e["source"]}
                for e in found["evidence"]
            ]
            request = {
                "rubric": rubrics[dimension],
                "idea": text,
                "evidence": evidence,
                "features": found["features"],
            }
            if delay and (result["drafted"] or result["failed"]):
                sleep(delay)
            answer = scorer.post("/score", json=request)
            if answer.status_code != 200:
                result["failed"] += 1
                failures += 1
                if failures >= MAX_FAILURES:
                    result["stopped"] = 1
                    return result
                continue
            failures = 0
            # The exact messages the model receives in production
            messages = scorer.post("/prompt", json=request)
            messages.raise_for_status()
            rows.append(training_row(idea_id, dimension, messages.json(), answer.json()))
            result["drafted"] += 1
            result["abstained"] += bool(answer.json()["abstained"])
            write_rows(path, rows)
    return result


def review(path: Path, reviewer: str, ask: Callable[[str], str] = input) -> int:
    """Show unchecked rows, least represented dimension first, and record corrections."""
    rows = read_rows(path)
    checked = 0
    while True:
        counts = Counter(row["dimension"] for row in rows if row["checked"])
        open_rows = [row for row in rows if not row["checked"]]
        if not open_rows:
            return checked
        row = min(open_rows, key=lambda r: (counts[r["dimension"]], r["idea_id"], r["dimension"]))
        answer = json.loads(row["messages"][2]["content"])
        print(f"\n=== {row['dimension']}  ({sum(counts.values())} checked)")
        print(row["messages"][1]["content"])
        print(json.dumps(answer, indent=2, ensure_ascii=False))
        choice = ask("Score 0-5 to correct, Enter to accept, d to delete, q to quit: ").strip()
        if choice == "q":
            return checked
        if choice == "d":
            rows.remove(row)
        else:
            if choice:
                try:
                    score = float(choice)
                except ValueError:
                    score = -1
                if not 0 <= score <= 5:
                    print("Not a score from 0 to 5.")
                    continue
                answer["score"] = score
                answer["reason"] = ask("Reason: ").strip() or answer["reason"]
                row["messages"][2]["content"] = json.dumps(answer, ensure_ascii=False)
            row["checked"], row["checked_by"] = True, reviewer
            checked += 1
        write_rows(path, rows)


def split(rows: list[Row]) -> tuple[list[Row], list[Row]]:
    """Split by idea. Test holds only hand-checked rows; an idea is never on both sides."""
    ideas = sorted(
        {row["idea_id"] for row in rows if row["checked"]},
        key=lambda idea: hashlib.sha256(idea.encode()).hexdigest(),
    )
    total = len({row["idea_id"] for row in rows})
    test_ideas = set(ideas[: max(1, round(total * TEST_SHARE))]) if ideas else set()
    train = [row for row in rows if row["idea_id"] not in test_ideas]
    test = [row for row in rows if row["idea_id"] in test_ideas and row["checked"]]
    return train, test


def report(rows: list[Row]) -> list[str]:
    # An abstention covers no score level, whatever number its answer carries
    answers = [(r["dimension"], json.loads(r["messages"][2]["content"])) for r in rows]
    scored = [(d, a) for d, a in answers if not a.get("abstain")]
    scores = Counter(round(answer["score"]) for _, answer in scored)
    dimensions = Counter(dimension for dimension, _ in scored)
    checked = sum(row["checked"] for row in rows)
    problems = []
    if len(rows) < MIN_ROWS:
        problems.append(f"{len(rows)} rows, need {MIN_ROWS}")
    if checked < MIN_CHECKED:
        problems.append(f"{checked} checked by hand, need {MIN_CHECKED}")
    if missing := [d for d in DIMENSIONS if not dimensions[d]]:
        problems.append(f"dimensions without rows: {', '.join(missing)}")
    if levels := [str(level) for level in range(6) if not scores[level]]:
        problems.append(f"score levels without rows: {', '.join(levels)}")
    print(f"rows {len(rows)}, checked {checked}, abstentions {len(rows) - len(scored)}")
    print("by dimension", dict(dimensions))
    print("by score", dict(sorted(scores.items())))
    return problems


def excluded_ideas(paths: list[Path]) -> set[str]:
    ideas: set[str] = set()
    for path in paths:
        if path.suffix == ".jsonl":
            ideas |= {row["idea_id"] for row in read_rows(path)}
        else:
            ideas |= set(path.read_text("utf-8").split())
    return ideas


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["draft", "review", "split", "report"])
    parser.add_argument(
        "--file", "--out", dest="path", type=Path, default=Path("data/drafts.jsonl")
    )
    parser.add_argument("--input", type=Path, default=Path("data/drafts.jsonl"))
    parser.add_argument("--ideas", type=int, default=60)
    parser.add_argument("--ideas-file", type=Path, help="hand-written ideas to draft first")
    parser.add_argument("--delay", type=float, default=0.0, help="seconds between requests")
    parser.add_argument("--rubrics", type=Path, default=Path("../../rubrics"))
    parser.add_argument("--validators", type=Path, default=Path("../../services/validators"))
    parser.add_argument(
        "--exclude",
        type=Path,
        nargs="*",
        default=[],
        help="files of card ids, or .jsonl datasets, whose ideas are not drafted",
    )
    parser.add_argument("--reviewer", default=os.environ.get("USERNAME", ""))
    args = parser.parse_args(argv)
    if args.command == "draft":
        excluded = excluded_ideas(args.exclude)
        kb = httpx2.Client(base_url=os.environ.get("KB_URL", "http://127.0.0.1:8001"), timeout=60)
        scorer = httpx2.Client(
            base_url=os.environ.get("SCORER_URL", "http://127.0.0.1:8002"), timeout=300
        )
        rubrics = load_rubrics(args.rubrics)
        assess = validators(
            args.validators,
            args.rubrics,
            os.environ.get("KB_URL", "http://127.0.0.1:8001"),
            os.environ.get("ANALYST_URL", "http://127.0.0.1:8003"),
        )
        result = draft(
            kb,
            scorer,
            assess,
            rubrics,
            args.path,
            args.ideas,
            excluded,
            args.delay,
            written=read_rows(args.ideas_file) if args.ideas_file else None,
        )
        print(dict(result))
        if result["stopped"]:
            print("stopped after repeated failures: check the model quota, then run again")
            return 1
    elif args.command == "review":
        if not args.reviewer:
            parser.error("--reviewer is required")
        print(f"checked {review(args.path, args.reviewer)} rows")
    elif args.command == "split":
        train, test = split(read_rows(args.input))
        write_rows(args.path / "train.jsonl", train)
        write_rows(args.path / "test.jsonl", test)
        print(f"train {len(train)}, test {len(test)}")
    else:
        problems = report(read_rows(args.path))
        for problem in problems:
            print("not ready:", problem)
        return 1 if problems else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
