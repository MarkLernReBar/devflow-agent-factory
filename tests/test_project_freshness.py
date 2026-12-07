"""IDE projector generation and freshness checks."""

from __future__ import annotations

from pathlib import Path

from devflow_factory.factory import (
    check_freshness,
    check_registry,
    init_pack,
    load_pack,
    project_all,
)


def test_project_and_freshness_ok(tmp_path: Path) -> None:
    pack_root = tmp_path / "fresh_pack"
    init_pack(pack_root, name="fresh_pack", project=True)
    pack = load_pack(pack_root)

    # Re-project is idempotent and freshness must pass.
    project_all(pack, project_root=pack_root)
    result = check_freshness(pack, project_root=pack_root)
    assert result["ok"] is True, result["errors"]
    for runtime in ("cursor", "claude", "codex", "opencode"):
        assert result["runtimes"][runtime]["ok"] is True
    assert check_registry(pack)["ok"] is True


def test_freshness_detects_drift(tmp_path: Path) -> None:
    pack_root = tmp_path / "drift_pack"
    init_pack(pack_root, name="drift_pack", project=True)
    pack = load_pack(pack_root)

    agent = pack_root / ".cursor" / "agents" / "app-core-agent.md"
    assert agent.is_file()
    agent.write_text(agent.read_text(encoding="utf-8") + "\n# drifted\n", encoding="utf-8")

    result = check_freshness(pack, project_root=pack_root, runtimes=["cursor"])
    assert result["ok"] is False
    assert any("drifted" in e for e in result["errors"])
