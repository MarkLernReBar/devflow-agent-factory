"""IDE projectors for Cursor, Claude Code, Codex, and OpenCode."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from devflow_factory.factory.pack import FactoryPack
from devflow_factory.factory.projectors.base import RUNTIME_TARGETS, project_runtime
from devflow_factory.factory.projectors.freshness import check_freshness


def project_all(
    pack: FactoryPack,
    *,
    project_root: Path | None = None,
    runtimes: list[str] | None = None,
) -> dict[str, Any]:
    selected = runtimes or list(pack.manifest.runtimes)
    results = {}
    for runtime in selected:
        if runtime not in RUNTIME_TARGETS:
            continue
        results[runtime] = project_runtime(pack, runtime, project_root=project_root)
    return results


__all__ = [
    "RUNTIME_TARGETS",
    "check_freshness",
    "project_all",
    "project_runtime",
]
