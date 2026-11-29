"""The verdict rules, read from verdict.yaml (a ConfigMap on Kubernetes)."""

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.models import DIMENSIONS, Dimension, Goal


class Strict(BaseModel):
    # A misspelt key must stop the service instead of being silently ignored
    model_config = ConfigDict(extra="forbid", frozen=True)


class ThresholdRules(Strict):
    t_go: float = Field(ge=0, le=100)
    t_no: float = Field(ge=0, le=100)
    floor: float = Field(ge=0, le=5)
    min_confidence: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def ordered(self) -> Self:
        if self.t_no > self.t_go:
            raise ValueError("t_no must not be above t_go")
        return self


class ConfidenceRules(Strict):
    mean_weight: float = Field(ge=0, le=1)
    source_weight: float = Field(ge=0, le=1)
    sources_for_full_credit: int = Field(ge=1)


class EvidenceGate(Strict):
    min_sources: int = Field(ge=0)
    min_platforms: int = Field(ge=0)


class RiskGate(Strict):
    blocker_score: float = Field(ge=0, le=5)


class DuplicateGate(Strict):
    min_differentiation_to_pass: float = Field(ge=0, le=5)


class ChallengeRules(Strict):
    score_penalty: float = Field(ge=0)
    max_score_penalty: float = Field(ge=0)
    confidence_penalty: float = Field(ge=0, le=1)


class SensitivityRules(Strict):
    weight_change: float = Field(gt=0, lt=1)
    score_change: float = Field(gt=0, le=5)


class Config(Strict):
    version: int = Field(ge=1)
    weights: dict[Goal, dict[Dimension, float]]
    thresholds: ThresholdRules
    confidence: ConfidenceRules
    evidence_gate: EvidenceGate
    risk_gate: RiskGate
    duplicate_gate: DuplicateGate
    challenge: ChallengeRules
    sensitivity: SensitivityRules

    @model_validator(mode="after")
    def weights_sum_to_100(self) -> Self:
        if set(self.weights) != {"startup", "portfolio", "course_project"}:
            raise ValueError("weights are needed for all three goals")
        for goal, row in self.weights.items():
            if set(row) != set(DIMENSIONS) or any(value < 0 for value in row.values()):
                raise ValueError(f"{goal}: a non-negative weight is needed for every dimension")
            if abs(sum(row.values()) - 100) > 1e-6:
                raise ValueError(f"{goal}: weights sum to {sum(row.values())}, not 100")
        return self


def config_path(env: Mapping[str, str] = os.environ) -> Path:
    return Path(env.get("CONFIG_DIR", "/app/config")) / "verdict.yaml"


def load_config(path: Path | None = None) -> Config:
    return Config.model_validate(yaml.safe_load((path or config_path()).read_text("utf-8")))
