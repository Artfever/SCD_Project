"""The versioned rubric files mounted at RUBRICS_DIR."""

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, get_args

import yaml
from pydantic import BaseModel, Field, ValidationError

from src.models import Dimension


class RubricError(Exception):
    """The rubric files are missing or invalid."""


class Rubric(BaseModel):
    """What the scorer receives (services/scorer/src/models.py)."""

    dimension: Dimension
    version: int = Field(ge=1)
    question: str = ""
    anchors: dict[int, str]
    rules: list[str] = []

    @property
    def label(self) -> str:
        return f"{self.dimension}@v{self.version}"


@dataclass(frozen=True)
class RubricSet:
    rubrics: dict[Dimension, Rubric]
    digest: str

    def __getitem__(self, dimension: Dimension) -> Rubric:
        return self.rubrics[dimension]

    @property
    def labels(self) -> str:
        return ",".join(sorted(rubric.label for rubric in self.rubrics.values()))


def load_rubrics(directory: Path) -> RubricSet:
    digest = hashlib.sha256()
    found: dict[Dimension, Rubric] = {}
    # Only the dimension files: the folder also holds its kustomization
    paths = [directory / f"{name}.yaml" for name in sorted(get_args(Dimension))]
    missing = [path.stem for path in paths if not path.is_file()]
    if missing:
        raise RubricError(f"missing rubrics for {', '.join(missing)} in {directory}")
    try:
        for path in paths:
            content = path.read_bytes()
            # Line endings differ between checkouts and must not change the digest
            digest.update(path.name.encode() + b"\0" + content.replace(b"\r\n", b"\n"))
            document: Any = yaml.safe_load(content.decode("utf-8"))
            rubric = Rubric.model_validate(document)
            if rubric.dimension != path.stem:
                raise RubricError(f"{path.name} describes {rubric.dimension}")
            found[rubric.dimension] = rubric
    except (OSError, UnicodeDecodeError, yaml.YAMLError, ValidationError) as error:
        raise RubricError(f"invalid rubric: {error}") from error
    return RubricSet(found, digest.hexdigest())
