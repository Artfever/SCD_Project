"""Versioned prompt files, mounted from prompts/ (never baked into the image)."""

from pathlib import Path
from string import Template

import yaml
from pydantic import BaseModel, Field, ValidationError


class PromptError(Exception):
    """A prompt file is missing or malformed."""


class Prompt(BaseModel):
    name: str
    version: int = Field(ge=1)
    system: str = Field(min_length=1)
    template: str = Field(min_length=1)

    @property
    def label(self) -> str:
        return f"{self.name}@v{self.version}"

    def messages(self, **values: str) -> list[dict[str, str]]:
        """Values are data and only ever reach the user message."""
        return [
            {"role": "system", "content": self.system},
            {"role": "user", "content": Template(self.template).substitute(values)},
        ]


def load_prompt(folder: Path, name: str) -> Prompt:
    path = folder / f"{name}.yaml"
    try:
        return Prompt.model_validate(yaml.safe_load(path.read_text("utf-8")))
    except (OSError, yaml.YAMLError, ValidationError) as error:
        raise PromptError(f"cannot load prompt {name}: {type(error).__name__}") from error
