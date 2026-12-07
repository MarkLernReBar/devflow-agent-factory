"""Claude Code IDE projector."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from devflow_factory.factory.pack import FactoryPack
from devflow_factory.factory.projectors.base import project_runtime


def project(pack: FactoryPack, *, project_root: Path | None = None) -> dict[str, Any]:
    return project_runtime(pack, "claude", project_root=project_root)
