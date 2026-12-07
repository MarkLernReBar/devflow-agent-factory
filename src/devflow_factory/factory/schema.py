"""Portable factory pack schema validation."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

LIFECYCLE_STAGES = (
    "intake",
    "contract",
    "sign-off",
    "implement",
    "verify",
    "done",
)

REQUIRED_SURFACE_FIELDS = ("owner", "owns")
SUPPORTED_RUNTIMES = ("cursor", "claude", "codex", "opencode")


@dataclass
class Surface:
    key: str
    owner: str
    owns: list[str]
    may_import_from: list[str] = field(default_factory=list)
    never_touch: list[str] = field(default_factory=list)
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "owner": self.owner,
            "owns": list(self.owns),
            "may_import_from": list(self.may_import_from),
            "never_touch": list(self.never_touch),
            "description": self.description,
        }


@dataclass
class PackManifest:
    schema_version: int
    name: str
    description: str
    paths: dict[str, str]
    lifecycle_stages: list[str]
    runtimes: list[str]
    flow: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PackManifest:
        errors = validate_pack_manifest(data)
        if errors:
            raise ValueError("; ".join(errors))
        return cls(
            schema_version=int(data["schema_version"]),
            name=str(data["name"]),
            description=str(data.get("description") or ""),
            paths={str(k): str(v) for k, v in dict(data["paths"]).items()},
            lifecycle_stages=[
                str(s) for s in data.get("lifecycle_stages") or list(LIFECYCLE_STAGES)
            ],
            runtimes=[str(r) for r in data.get("runtimes") or list(SUPPORTED_RUNTIMES)],
            flow=dict(data.get("flow") or {}),
        )


def validate_pack_manifest(data: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if data.get("schema_version") != 1:
        errors.append("schema_version must be 1")
    if not data.get("name"):
        errors.append("name is required")
    paths = data.get("paths")
    if not isinstance(paths, dict):
        errors.append("paths must be a mapping")
    else:
        for key in ("surfaces", "dashboard", "contract", "state", "registry"):
            if key not in paths:
                errors.append(f"paths.{key} is required")
    stages = data.get("lifecycle_stages") or list(LIFECYCLE_STAGES)
    if list(stages) != list(LIFECYCLE_STAGES):
        errors.append(f"lifecycle_stages must be {list(LIFECYCLE_STAGES)}")
    runtimes = data.get("runtimes") or list(SUPPORTED_RUNTIMES)
    unknown = [r for r in runtimes if r not in SUPPORTED_RUNTIMES]
    if unknown:
        errors.append(f"unsupported runtimes: {unknown}")
    return errors


def parse_surfaces(data: dict[str, Any]) -> dict[str, Surface]:
    surfaces_raw = data.get("surfaces")
    if not isinstance(surfaces_raw, dict) or not surfaces_raw:
        raise ValueError("surfaces.yaml must define a non-empty surfaces mapping")
    surfaces: dict[str, Surface] = {}
    for key, raw in surfaces_raw.items():
        if not isinstance(raw, dict):
            raise ValueError(f"surface {key} must be a mapping")
        for field_name in REQUIRED_SURFACE_FIELDS:
            if field_name not in raw:
                raise ValueError(f"surface {key} missing required field {field_name}")
        owns = raw.get("owns") or []
        if not isinstance(owns, list) or not owns:
            raise ValueError(f"surface {key}.owns must be a non-empty list")
        surfaces[str(key)] = Surface(
            key=str(key),
            owner=str(raw["owner"]),
            owns=[str(p) for p in owns],
            may_import_from=[str(p) for p in raw.get("may_import_from") or []],
            never_touch=[str(p) for p in raw.get("never_touch") or []],
            description=str(raw.get("description") or ""),
        )
    return surfaces


def validate_surface_graph(surfaces: dict[str, Surface]) -> list[str]:
    errors: list[str] = []
    keys = set(surfaces)
    for surface in surfaces.values():
        for ref in surface.may_import_from:
            if ref not in keys:
                errors.append(
                    f"{surface.key}.may_import_from references unknown surface {ref}"
                )
        if not surface.owner.strip():
            errors.append(f"{surface.key} has empty owner")
    return errors
