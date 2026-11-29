"""Human labelling of the verdict set (issue #32).

python -m src.label --member TahaSohail-Goat   # label alone
python -m src.label --resolve                  # both members, for disagreements
python -m src.label --status
python -m src.label --excluded-cards           # card ids that must not be trained on
"""

import argparse
import hashlib
import os
import sys
from collections.abc import Callable
from pathlib import Path

from src.labelled import MEMBERS, VERDICTS, LabelledIdea, Verdict, read_file, write_file

CHOICES = {str(number): verdict for number, verdict in enumerate(VERDICTS, start=1)}
MENU = ", ".join(f"{key} {value}" for key, value in CHOICES.items())

Ask = Callable[[str], str]


def describe(idea: LabelledIdea) -> str:
    """What a labeller sees: no case type, no other label, no intended outcome."""
    who = idea.profile
    hours = who.hours_per_week * who.weeks_available * who.team_size
    lines = [
        f"\n=== {idea.id}: {idea.title}",
        idea.text,
        f"Goal: {who.goal}. Team of {who.team_size}, about {hours:.0f} hours in total, "
        f"compute: {who.compute}.",
        f"Skills: {', '.join(who.skills)}. Interests: {', '.join(who.interests)}.",
    ]
    if idea.answers:
        lines.append("Scope: " + " ".join(idea.answers.values()))
    return "\n".join(lines)


def _choose(ask: Ask) -> Verdict | str:
    """A verdict, or "s" to skip, or "q" to stop."""
    while True:
        reply = ask(f"{MENU}, s skip, q quit: ").strip().lower()
        if reply in ("s", "q"):
            return reply
        if reply in CHOICES:
            return CHOICES[reply]
        print("Not one of the choices.")


def label(path: Path, member: str, ask: Ask = input) -> int:
    ideas = read_file(path)
    done = 0
    # Each member sees the ideas in a different but fixed order
    order = sorted(ideas, key=lambda i: hashlib.sha256(f"{member}:{i.id}".encode()).hexdigest())
    for idea in order:
        if idea.labels.get(member) is not None:
            continue
        print(describe(idea))
        choice = _choose(ask)
        if choice == "q":
            break
        if choice == "s":
            continue
        idea.labels[member] = next(v for v in VERDICTS if v == choice)
        _agree(idea)
        write_file(path, ideas)
        done += 1
    return done


def _agree(idea: LabelledIdea) -> None:
    given = {idea.labels.get(member) for member in MEMBERS}
    idea.human_verdict = given.pop() if len(given) == 1 else None
    idea.resolved_by_discussion = False


def resolve(path: Path, ask: Ask = input) -> int:
    ideas = read_file(path)
    done = 0
    for idea in ideas:
        if not idea.disagrees() or idea.human_verdict is not None:
            continue
        print(describe(idea))
        for member in MEMBERS:
            print(f"{member}: {idea.labels[member]}")
        choice = _choose(ask)
        if choice == "q":
            break
        if choice == "s":
            continue
        idea.human_verdict = next(v for v in VERDICTS if v == choice)
        idea.resolved_by_discussion = True
        write_file(path, ideas)
        done += 1
    return done


def status(ideas: list[LabelledIdea]) -> list[str]:
    lines = [f"ideas {len(ideas)}"]
    for member in MEMBERS:
        lines.append(f"{member}: {sum(i.labels.get(member) is not None for i in ideas)} labelled")
    lines.append(f"agreed: {sum(i.human_verdict is not None for i in ideas)}")
    open_count = sum(i.disagrees() and i.human_verdict is None for i in ideas)
    lines.append(f"disagreements to resolve: {open_count}")
    return lines


def main(argv: list[str] | None = None, ask: Ask = input) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--member", choices=MEMBERS)
    action.add_argument("--resolve", action="store_true")
    action.add_argument("--status", action="store_true")
    action.add_argument("--excluded-cards", action="store_true")
    folder = Path(os.environ.get("LABELLED_DIR", "../../eval/labelled"))
    parser.add_argument("--file", type=Path, default=folder / "ideas.jsonl")
    args = parser.parse_args(argv)
    if args.member:
        print(f"labelled {label(args.file, args.member, ask)} ideas")
    elif args.resolve:
        print(f"resolved {resolve(args.file, ask)} disagreements")
    elif args.status:
        print("\n".join(status(read_file(args.file))))
    else:
        for card in sorted({card for idea in read_file(args.file) for card in idea.card_ids}):
            print(card)
    return 0


if __name__ == "__main__":
    sys.exit(main())
