"""Generate and check the machine-readable factory registry."""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from devflow_factory.factory.io_util import dump_json, load_data
from devflow_factory.factory.pack import FactoryPack
from devflow_factory.factory.projectors.base import RUNTIME_TARGETS


def _file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_fingerprint(paths: list[Path]) -> str:
    digest = hashlib.sha256()
    for path in sorted(paths):
        if not path.exists():
            continue
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def build_registry(pack: FactoryPack) -> dict[str, Any]:
    source_paths = [
        pack.root / pack.manifest.paths["surfaces"],
        pack.root / pack.manifest.paths["dashboard"],
    ]
    for key in ("overlays", "evals", "pack"):
        if key == "pack":
            candidate = pack.root / "pack.yaml"
            if not candidate.is_file():
                candidate = pack.root / "factory.pack.yaml"
            source_paths.append(candidate)
            continue
        rel = pack.manifest.paths.get(key)
        if rel:
            source_paths.append(pack.root / rel)

    surfaces_payload: dict[str, Any] = {}
    for key, surface in pack.surfaces.items():
        eval_bundle = (
            (pack.evals.get("surfaces") or {}).get(key) or pack.evals.get(key) or {}
        )
        overlay = (
            (pack.overlays.get("surfaces") or {}).get(key)
            or pack.overlays.get(key)
            or {}
        )
        runtime_artifacts = {
            runtime: {
                "agent_prompt": f"{cfg['agent_dir']}/{surface.owner}.md",
                "skill": f"{cfg['skill_dir']}/{cfg['skill_slug'](key)}/SKILL.md",
            }
            for runtime, cfg in RUNTIME_TARGETS.items()
            if runtime in pack.manifest.runtimes
        }
        surfaces_payload[key] = {
            "owner": surface.owner,
            "owned_paths": list(surface.owns),
            "may_import_from": list(surface.may_import_from),
            "never_touch": list(surface.never_touch),
            "description": surface.description,
            "eval_bundle": eval_bundle,
            "overlay": overlay,
            "runtime_artifacts": runtime_artifacts,
        }

    existing_paths = [p for p in source_paths if p.exists()]
    return {
        "schema_version": 1,
        "name": pack.manifest.name,
        "description": pack.manifest.description,
        "generated_at": datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z"),
        "generated_from": {
            "fingerprint": source_fingerprint(existing_paths),
            "paths": [str(p.relative_to(pack.root)) for p in existing_paths],
            "hashes": {
                str(p.relative_to(pack.root)): _file_hash(p) for p in existing_paths
            },
        },
        "runtimes": {
            runtime: {
                "agent_dir": RUNTIME_TARGETS[runtime]["agent_dir"],
                "skill_dir": RUNTIME_TARGETS[runtime]["skill_dir"],
            }
            for runtime in pack.manifest.runtimes
            if runtime in RUNTIME_TARGETS
        },
        "flow": {
            "wip_limit": int(pack.manifest.flow.get("wip_limit") or 1),
            "stages": list(pack.manifest.lifecycle_stages),
            "artifact_root": pack.manifest.paths.get("artifacts", ".factory/artifacts"),
            "metrics_source": pack.manifest.paths["dashboard"],
        },
        "surfaces": surfaces_payload,
        "dashboard": {
            "path": pack.manifest.paths["dashboard"],
            "queue_size": len((pack.dashboard.get("priority_queue") or [])),
        },
        "verification_gates": pack.dashboard.get("verification_gates")
        or [
            {"id": "surface-boundary", "required": True},
            {"id": "surface-signoffs", "required": True},
        ],
    }


def write_registry(pack: FactoryPack) -> dict[str, Any]:
    registry = build_registry(pack)
    dump_json(pack.path("registry"), registry)
    return registry


def check_registry(pack: FactoryPack) -> dict[str, Any]:
    path = pack.path("registry")
    expected = build_registry(pack)
    if not path.is_file():
        return {
            "ok": False,
            "errors": [f"missing registry at {path}"],
            "expected": expected,
        }
    actual = load_data(path)
    errors: list[str] = []
    if not isinstance(actual, dict):
        return {
            "ok": False,
            "errors": ["registry is not a mapping"],
            "expected": expected,
        }
    exp_fp = expected["generated_from"]["fingerprint"]
    act_fp = (actual.get("generated_from") or {}).get("fingerprint")
    if act_fp != exp_fp:
        errors.append("registry fingerprint stale vs pack sources")
    if set((actual.get("surfaces") or {}).keys()) != set(expected["surfaces"].keys()):
        errors.append("registry surfaces drift vs pack")
    return {"ok": not errors, "errors": errors, "expected": expected, "actual": actual}
