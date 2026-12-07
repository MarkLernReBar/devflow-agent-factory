"""Multi-provider verify command helpers."""

from __future__ import annotations

from pathlib import Path

import pytest

from devflow_factory.router import (
    optional_live_smoke,
    verify_config_remap,
    verify_providers,
)


def test_verify_config_remap_resolves_two_providers(tmp_path: Path) -> None:
    result = verify_config_remap(tmp_dir=tmp_path)
    assert result.ok
    assert len(result.distinct_providers) >= 2
    assert {m["provider"] for m in result.mappings} >= {"openai", "anthropic"}


def test_optional_live_smoke_skips_without_live_flag() -> None:
    smoke = optional_live_smoke(live=False)
    assert smoke.skipped
    assert smoke.attempted is False


def test_optional_live_smoke_skips_when_keys_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    smoke = optional_live_smoke(provider_model="anthropic:claude-haiku-4-5", live=True)
    assert smoke.skipped is True
    assert smoke.ok is True
    assert "no API key" in smoke.detail


def test_verify_providers_ok_without_keys(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    report = verify_providers(tmp_dir=tmp_path, live=True)
    assert report.remap.ok
    assert report.ok
