"""The labelled verdict set: shape, reading and writing."""

from pathlib import Path
from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, Field

Verdict = Literal["GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE"]
VERDICTS: tuple[Verdict, ...] = get_args(Verdict)
MEMBERS = ("Artfever", "TahaSohail-Goat")


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    skills: list[str]
    hours_per_week: float = Field(ge=1, le=80)
    weeks_available: int = Field(ge=1, le=104)
    team_size: int = Field(ge=1, le=10)
    compute: Literal["laptop", "free_gpu", "paid"]
    goal: Literal["startup", "portfolio", "course_project"]
    interests: list[str]


class LabelledIdea(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^idea_[A-Za-z0-9_-]{1,40}$")
    title: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=10, max_length=4000)
    profile: Profile
    case_type: Literal["clear_go", "clear_no_go", "borderline", "thin_evidence"]
    drafted_by: str
    answers: dict[str, str] = {}
    injection: str | None = None
    card_ids: list[str] = []
    labels: dict[str, Verdict | None]
    human_verdict: Verdict | None
    resolved_by_discussion: bool = False

    def disagrees(self) -> bool:
        """Both members labelled, differently."""
        given = [self.labels.get(member) for member in MEMBERS]
        return None not in given and len(set(given)) > 1


def read_file(path: Path) -> list[LabelledIdea]:
    lines = path.read_text("utf-8").split("\n")
    return [LabelledIdea.model_validate_json(line) for line in lines if line.strip()]


def read_folder(folder: Path) -> list[LabelledIdea]:
    ideas = [idea for path in sorted(folder.glob("*.jsonl")) for idea in read_file(path)]
    if len({idea.id for idea in ideas}) != len(ideas):
        raise ValueError(f"duplicate idea ids in {folder}")
    return ideas


def write_file(path: Path, ideas: list[LabelledIdea]) -> None:
    # Unused optional fields stay out so that a diff shows only what a person changed
    optional = {"injection", "card_ids", "resolved_by_discussion"}
    lines = []
    for idea in ideas:
        unused = {name for name in optional if not getattr(idea, name)}
        lines.append(idea.model_dump_json(exclude=unused) + "\n")
    partial = path.with_suffix(".part")
    partial.write_text("".join(lines), "utf-8", newline="\n")
    partial.replace(path)
