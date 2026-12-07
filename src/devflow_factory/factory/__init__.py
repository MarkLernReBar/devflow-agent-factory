"""Factory engine: portable packs, lifecycle, Cursor/Claude/Codex/OpenCode projectors."""

from __future__ import annotations

from devflow_factory.factory.init_pack import init_pack
from devflow_factory.factory.io_util import FactoryIOError
from devflow_factory.factory.lifecycle import LIFECYCLE_STAGES, FactoryEngine
from devflow_factory.factory.pack import FactoryPack, load_pack, resolve_pack_root
from devflow_factory.factory.projectors import (
    RUNTIME_TARGETS,
    check_freshness,
    project_all,
    project_runtime,
)
from devflow_factory.factory.registry import build_registry, check_registry, write_registry
from devflow_factory.factory.schema import PackManifest, Surface

__version__ = "0.1.0"

__all__ = [
    "LIFECYCLE_STAGES",
    "RUNTIME_TARGETS",
    "FactoryEngine",
    "FactoryIOError",
    "FactoryPack",
    "PackManifest",
    "Surface",
    "build_registry",
    "check_freshness",
    "check_registry",
    "init_pack",
    "load_pack",
    "project_all",
    "project_runtime",
    "resolve_pack_root",
    "write_registry",
    "__version__",
]
