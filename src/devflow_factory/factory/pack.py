"""Load and resolve portable factory packs."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from devflow_factory.factory.io_util import FactoryIOError, ensure_mapping, load_data
from devflow_factory.factory.schema import (
    PackManifest,
    Surface,
    parse_surfaces,
    validate_surface_graph,
)

PACK_FILENAMES = ("pack.yaml", "factory.pack.yaml")


@dataclass
class FactoryPack:
    root: Path
    manifest: PackManifest
    surfaces: dict[str, Surface]
    overlays: dict[str, Any] = field(default_factory=dict)
    evals: dict[str, Any] = field(default_factory=dict)
    dashboard: dict[str, Any] = field(default_factory=dict)

    def path(self, key: str) -> Path:
        rel = self.manifest.paths[key]
        return (self.root / rel).resolve()

    def optional_path(self, key: str) -> Path | None:
        rel = self.manifest.paths.get(key)
        if not rel:
            return None
        return (self.root / rel).resolve()


def resolve_pack_root(start: Path | None = None) -> Path:
    """Walk upward from start (or cwd) looking for a portable pack.yaml."""
    current = (start or Path.cwd()).resolve()
    if current.is_file():
        current = current.parent
    for candidate in [current, *current.parents]:
        for name in PACK_FILENAMES:
            if (candidate / name).is_file():
                return candidate
    raise FactoryIOError(
        f"no portable factory pack found under {current} "
        f"(expected one of {', '.join(PACK_FILENAMES)})"
    )


def find_pack_file(root: Path) -> Path:
    for name in PACK_FILENAMES:
        path = root / name
        if path.is_file():
            return path
    raise FactoryIOError(f"no pack.yaml in {root}")


def load_pack(root: Path | str | None = None) -> FactoryPack:
    pack_root = Path(root).resolve() if root else resolve_pack_root()
    if pack_root.is_file():
        pack_file = pack_root
        pack_root = pack_root.parent
    else:
        pack_file = find_pack_file(pack_root)

    manifest_data = ensure_mapping(load_data(pack_file), label=str(pack_file))
    manifest = PackManifest.from_dict(manifest_data)

    surfaces_path = (pack_root / manifest.paths["surfaces"]).resolve()
    surfaces_data = ensure_mapping(load_data(surfaces_path), label=str(surfaces_path))
    surfaces = parse_surfaces(surfaces_data)
    graph_errors = validate_surface_graph(surfaces)
    if graph_errors:
        raise FactoryIOError("; ".join(graph_errors))

    overlays: dict[str, Any] = {}
    overlays_rel = manifest.paths.get("overlays")
    if overlays_rel:
        overlays_path = (pack_root / overlays_rel).resolve()
        if overlays_path.is_file():
            overlays = ensure_mapping(load_data(overlays_path), label=str(overlays_path))

    evals: dict[str, Any] = {}
    evals_rel = manifest.paths.get("evals")
    if evals_rel:
        evals_path = (pack_root / evals_rel).resolve()
        if evals_path.is_file():
            evals = ensure_mapping(load_data(evals_path), label=str(evals_path))

    dashboard_path = (pack_root / manifest.paths["dashboard"]).resolve()
    dashboard = ensure_mapping(load_data(dashboard_path), label=str(dashboard_path))

    return FactoryPack(
        root=pack_root,
        manifest=manifest,
        surfaces=surfaces,
        overlays=overlays,
        evals=evals,
        dashboard=dashboard,
    )
