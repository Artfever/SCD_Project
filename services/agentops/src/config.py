"""Where agentops keeps its files and whom it asks. Everything comes from the environment."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    trace_dir: Path
    prompts_dir: Path
    rubrics_dir: Path
    config_dir: Path
    kb_url: str
    analyst_url: str
    # A run that writes more than this is almost certainly a loop
    max_run_bytes: int = 20_000_000


def load_settings(env: Mapping[str, str]) -> Settings:
    return Settings(
        trace_dir=Path(env.get("TRACE_DIR", "/app/traces")),
        prompts_dir=Path(env.get("PROMPTS_DIR", "/app/prompts")),
        rubrics_dir=Path(env.get("RUBRICS_DIR", "/app/rubrics")),
        config_dir=Path(env.get("CONFIG_DIR", "/app/config")),
        kb_url=env.get("KB_URL", "http://kb:8000"),
        analyst_url=env.get("ANALYST_URL", "http://analyst:8000"),
    )
