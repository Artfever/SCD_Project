"""Build the second training set (data/v2) from the checked rows and the newly drafted ones.

python -m src.build --out data/v2        # needs the knowledge base and the niche analyst

- The hand-checked rows keep their labels. Rows of the three market rubrics gain the features the
  validators would compute from the same evidence.
- The test ideas stay those of data/test.jsonl, so both models are compared on the same labels.
- Abstentions come from the labelling model and from rows built with another idea's evidence.
- data/v2/irrelevant.jsonl holds such rows for the test ideas. Their label follows from how they
  are built; no person checked them.
"""

import argparse
import hashlib
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

import httpx2

from src.dataset import Row, read_rows, student_of, write_rows
from src.production import Assess, split_idea, validators

MARKET = ("demand_pain", "competition", "differentiation")
# At most this share of the training rows asks the model to abstain
ABSTAIN_SHARE = 0.2
# Of those, at most this share is built from unrelated evidence
BUILT_SHARE = 0.4
IRRELEVANT_PER_DIMENSION = 10
IRRELEVANT_REASON = "The evidence is about something else, so it cannot support a score."
MARKER = re.compile(r"^\[([^\]\n]+)\] ", re.MULTILINE)
COMMON = frozenset(
    "about after also and app are based been being build built can does for from have helps into "
    "its more most one only open other over platform product project source such than that the "
    "their them then there these they this tool tools use used users using very was way web what "
    "when which while who will with without you your".split()
)


def order(key: str) -> str:
    """A fixed pseudo random order."""
    return hashlib.sha256(key.encode()).hexdigest()


def words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z][a-z0-9+#]{2,}", text.lower()) if w not in COMMON}


def parts(row: Row) -> tuple[str, list[tuple[str, str]]]:
    """The idea text and the (evidence id, quote) pairs of a row's user message."""
    content: str = row["messages"][1]["content"]
    head, _, rest = content.partition("\nEVIDENCE:\n")
    rest = rest.split("\nFEATURES: ")[0]
    marks = list(MARKER.finditer(rest))
    ends = [mark.start() - 1 for mark in marks[1:]] + [len(rest)]
    evidence = [(m.group(1), rest[m.end() : end]) for m, end in zip(marks, ends, strict=True)]
    return head.removeprefix("IDEA: "), evidence


def with_input(row: Row, idea: str, evidence: list[tuple[str, str]], features: Row) -> Row:
    """The row with its user message written the way the scoring service writes it."""
    lines = "\n".join(f"[{key}] {quote}" for key, quote in evidence)
    user = f"IDEA: {idea}\nEVIDENCE:\n{lines}"
    if features:
        user += f"\nFEATURES: {json.dumps(features, sort_keys=True)}"
    messages = [row["messages"][0], {"role": "user", "content": user}, *row["messages"][2:]]
    return row | {"messages": messages}


def evidence_items(kb: httpx2.Client, evidence: list[tuple[str, str]]) -> list[Row]:
    items = []
    for key, quote in evidence:
        card_id = key.split("#")[0]
        response = kb.get(f"/cards/{card_id}")
        response.raise_for_status()
        card = response.json()
        items.append(
            {
                "evidence_id": key,
                "card_id": card_id,
                "quote": quote,
                "source": card["source"],
                "url": card["url"],
                "retrieved_at": card["fetched_at"],
                "name": card["name"],
            }
        )
    return items


def features_for(
    rows: list[Row], evidence: list[list[tuple[str, str]]], kb: httpx2.Client, assess: Assess
) -> list[Row]:
    """The validators' features of each market row, given the evidence it shows."""
    jobs = []
    for row, shown in zip(rows, evidence, strict=True):
        idea, _ = parts(row)
        jobs.append(
            {
                "idea": split_idea(idea),
                "profile": student_of(row["idea_id"]),
                "evidence": evidence_items(kb, shown),
            }
        )
    seen = assess(jobs) if jobs else []
    return [found[row["dimension"]]["features"] for row, found in zip(rows, seen, strict=True)]


def add_features(rows: list[Row], kb: httpx2.Client, assess: Assess) -> list[Row]:
    missing = [
        row
        for row in rows
        if row["dimension"] in MARKET and "\nFEATURES: " not in row["messages"][1]["content"]
    ]
    computed = features_for(missing, [parts(row)[1] for row in missing], kb, assess)
    added = {
        (row["idea_id"], row["dimension"]): with_input(row, *parts(row), features)
        for row, features in zip(missing, computed, strict=True)
    }
    return [added.get((row["idea_id"], row["dimension"]), row) for row in rows]


def abstains(row: Row) -> bool:
    return bool(json.loads(row["messages"][2]["content"]).get("abstain"))


def unrelated(rows: list[Row], count: int, kb: httpx2.Client, assess: Assess) -> list[Row]:
    """Market rows that show the evidence of the least similar other idea, labelled abstain."""
    market = sorted(
        (row for row in rows if row["dimension"] in MARKET and not abstains(row)),
        key=lambda row: order(f"unrelated {row['idea_id']} {row['dimension']}"),
    )
    donors = sorted({row["idea_id"]: row for row in market}.values(), key=lambda r: r["idea_id"])
    chosen: list[Row] = []
    shown: list[list[tuple[str, str]]] = []
    for row in market:
        if len(chosen) >= count:
            break
        idea = words(parts(row)[0])
        shared = {
            donor["idea_id"]: len(idea & words(" ".join(q for _, q in parts(donor)[1])))
            for donor in donors
            if donor["idea_id"] != row["idea_id"]
        }
        if not shared:
            continue
        best = min(shared, key=lambda key: (shared[key], order(row["idea_id"] + key)))
        if shared[best] > 1:
            continue
        donor = next(d for d in donors if d["idea_id"] == best)
        answer = {
            "reason": IRRELEVANT_REASON,
            "evidence_ids": [],
            "score": 0,
            "confidence": 0,
            "abstain": True,
        }
        reply = {"role": "assistant", "content": json.dumps(answer)}
        chosen.append(
            row
            | {
                "checked": False,
                "checked_by": None,
                "labelled_by": "construction",
                "by_construction": True,
                "messages": [*row["messages"][:2], reply],
            }
        )
        shown.append(parts(donor)[1])
    computed = features_for(chosen, shown, kb, assess)
    return [
        with_input(row, parts(row)[0], evidence, features)
        for row, evidence, features in zip(chosen, shown, computed, strict=True)
    ]


def build(
    checked: list[Row], drafted: list[Row], test: list[Row], kb: httpx2.Client, assess: Assess
) -> tuple[list[Row], list[Row], list[Row]]:
    """Training rows, test rows and the irrelevant-evidence rows."""
    checked = add_features(checked, kb, assess)
    by_key = {(row["idea_id"], row["dimension"]): row for row in checked}
    test_ideas = {row["idea_id"] for row in test}
    held = [by_key[(row["idea_id"], row["dimension"])] for row in test]

    pool = [row for row in checked if row["idea_id"] not in test_ideas]
    known = {(row["idea_id"], row["dimension"]) for row in checked}
    pool += [
        row
        for row in drafted
        if row["idea_id"] not in test_ideas and (row["idea_id"], row["dimension"]) not in known
    ]
    scored = [row for row in pool if not abstains(row)]
    # Abstentions are ABSTAIN_SHARE of the final set
    wanted = int(len(scored) * ABSTAIN_SHARE / (1 - ABSTAIN_SHARE))
    built = unrelated(scored, int(wanted * BUILT_SHARE), kb, assess)
    declined = sorted(
        (row for row in pool if abstains(row)),
        key=lambda row: order(f"{row['idea_id']} {row['dimension']}"),
    )[: wanted - len(built)]
    training = scored + declined + built

    irrelevant: list[Row] = []
    for dimension in MARKET:
        group = [row for row in held if row["dimension"] == dimension]
        irrelevant += unrelated(group, IRRELEVANT_PER_DIMENSION, kb, assess)
    return training, held, irrelevant


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checked", type=Path, default=Path("data/drafts.jsonl"))
    parser.add_argument("--drafted", type=Path, default=Path("data/drafts-v2.jsonl"))
    parser.add_argument("--test", type=Path, default=Path("data/test.jsonl"))
    parser.add_argument("--out", type=Path, default=Path("data/v2"))
    parser.add_argument("--rubrics", type=Path, default=Path("../../rubrics"))
    parser.add_argument("--validators", type=Path, default=Path("../../services/validators"))
    args = parser.parse_args(argv)
    kb_url = os.environ.get("KB_URL", "http://127.0.0.1:8001")
    assess = validators(
        args.validators,
        args.rubrics,
        kb_url,
        os.environ.get("ANALYST_URL", "http://127.0.0.1:8003"),
    )
    with httpx2.Client(base_url=kb_url, timeout=60) as kb:
        training, held, irrelevant = build(
            read_rows(args.checked), read_rows(args.drafted), read_rows(args.test), kb, assess
        )
    for name, rows in (("train", training), ("test", held), ("irrelevant", irrelevant)):
        write_rows(args.out / f"{name}.jsonl", rows)
        print(
            f"{name}: {len(rows)} rows, {sum(abstains(r) for r in rows)} abstain,",
            dict(Counter(r["dimension"] for r in rows)),
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
