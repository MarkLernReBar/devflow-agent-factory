"""Portable pack load and surface graph checks."""

from __future__ import annotations

from pathlib import Path

import pytest

from devflow_factory.factory import FactoryIOError, load_pack

REPO_ROOT = Path(__file__).resolve().parents[1]
SAMPLE_PACK = REPO_ROOT / "examples" / "sample-pack"


def test_load_sample_pack() -> None:
    pack = load_pack(SAMPLE_PACK)
    assert pack.manifest.name == "sample_pack"
    assert set(pack.surfaces) >= {"app_core", "docs", "harness"}
    assert pack.evals
    assert pack.dashboard
    assert "intake" in pack.manifest.lifecycle_stages
    assert "cursor" in pack.manifest.runtimes


def test_load_pack_missing_raises(tmp_path: Path) -> None:
    with pytest.raises(FactoryIOError):
        load_pack(tmp_path)


def test_surface_owners_present() -> None:
    pack = load_pack(SAMPLE_PACK)
    for surface in pack.surfaces.values():
        assert surface.owner
        assert surface.owns or surface.key
