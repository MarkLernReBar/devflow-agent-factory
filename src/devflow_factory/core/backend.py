"""Filesystem backend helpers for Deep Agents runtime construction."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def build_filesystem_backend(project_root: str | Path) -> Any:
    """Disk-backed virtual filesystem rooted at ``project_root``."""
    try:
        from deepagents.backends import FilesystemBackend
    except ImportError as exc:
        raise ImportError(
            "deepagents is required for build_filesystem_backend; "
            'install with `pip install "devflow-agent-factory[langchain]"`.'
        ) from exc
    root = str(Path(project_root).resolve())
    return FilesystemBackend(root_dir=root, virtual_mode=True)
