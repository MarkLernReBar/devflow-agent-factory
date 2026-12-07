"""Freshness checks for generated IDE trees."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from devflow_factory.factory.pack import FactoryPack
from devflow_factory.factory.projectors.base import (
    RUNTIME_TARGETS,
    _pack_source_fingerprint,
    content_hash,
)


def check_freshness(
    pack: FactoryPack,
    *,
    project_root: Path | None = None,
    runtimes: list[str] | None = None,
) -> dict[str, Any]:
    root = (project_root or pack.root).resolve()
    selected = runtimes or list(pack.manifest.runtimes)
    expected_fp = _pack_source_fingerprint(pack)
    errors: list[str] = []
    per_runtime: dict[str, Any] = {}

    for runtime in selected:
        cfg = RUNTIME_TARGETS.get(runtime)
        if not cfg:
            errors.append(f"unsupported runtime: {runtime}")
            continue
        manifest_path = root / cfg["agent_dir"] / ".factory-manifest.json"
        if not manifest_path.is_file():
            msg = f"{runtime}: missing manifest {manifest_path.relative_to(root)}"
            errors.append(msg)
            per_runtime[runtime] = {"ok": False, "errors": [msg]}
            continue

        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        runtime_errors: list[str] = []
        if manifest.get("source_fingerprint") != expected_fp:
            runtime_errors.append(f"{runtime}: source fingerprint stale")

        for rel, expected_hash in (manifest.get("file_hashes") or {}).items():
            path = root / rel
            if not path.is_file():
                runtime_errors.append(f"{runtime}: missing generated file {rel}")
                continue
            actual = content_hash(path.read_text(encoding="utf-8"))
            if actual != expected_hash:
                runtime_errors.append(f"{runtime}: drifted file {rel}")

        for surface in pack.surfaces.values():
            agent_path = root / cfg["agent_dir"] / f"{surface.owner}.md"
            if not agent_path.is_file():
                runtime_errors.append(
                    f"{runtime}: missing agent for {surface.key} ({surface.owner}.md)"
                )

        per_runtime[runtime] = {"ok": not runtime_errors, "errors": runtime_errors}
        errors.extend(runtime_errors)

    return {"ok": not errors, "errors": errors, "runtimes": per_runtime}
