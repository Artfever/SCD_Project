"""Prompt and rubric registry: which versions of which files are mounted right now."""

import hashlib
from pathlib import Path

import yaml

from src.models import Registry, RegistryEntry

SUFFIXES = (".yaml", ".yml", ".env")


def registry(prompts: Path, rubrics: Path, config: Path) -> Registry:
    return Registry(prompts=_entries(prompts), rubrics=_entries(rubrics), config=_entries(config))


def _entries(folder: Path) -> list[RegistryEntry]:
    if not folder.is_dir():
        return []
    return [
        _entry(path)
        for path in sorted(folder.iterdir())
        # Mounted ConfigMaps add hidden folders; the kustomization only describes the mount
        if path.is_file()
        and path.suffix in SUFFIXES
        and not path.name.startswith(".")
        and path.name != "kustomization.yaml"
    ]


def _entry(path: Path) -> RegistryEntry:
    # Line endings differ between checkouts; the hash must not
    content = path.read_bytes().replace(b"\r\n", b"\n")
    return RegistryEntry(
        name=path.stem, version=_version(content), sha256=hashlib.sha256(content).hexdigest()
    )


def _version(content: bytes) -> str | None:
    try:
        document = yaml.safe_load(content.decode("utf-8"))
    except (UnicodeDecodeError, yaml.YAMLError):
        return None
    if not isinstance(document, dict) or "version" not in document:
        return None
    return str(document["version"])
