"""JSON and YAML IO helpers for factory artifacts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml


class FactoryIOError(RuntimeError):
    """Raised when a factory artifact cannot be read or parsed."""


def load_data(path: Path) -> Any:
    """Load JSON or YAML from disk."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise FactoryIOError(f"cannot read {path}: {exc}") from exc
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    try:
        return yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise FactoryIOError(f"{path} is not valid JSON/YAML: {exc}") from exc


def dump_json(path: Path, data: Any, *, indent: int = 2) -> None:
    """Write pretty JSON for contracts, state, and registries."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, indent=indent, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def dump_yaml(path: Path, data: Any) -> None:
    """Write YAML for human-edited pack sources."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        yaml.safe_dump(data, sort_keys=False, default_flow_style=False),
        encoding="utf-8",
    )


def ensure_mapping(value: Any, *, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise FactoryIOError(f"{label} must be a mapping")
    return value
