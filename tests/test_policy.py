"""Unit tests for routing policy tier to provider:model resolution."""

from __future__ import annotations

from pathlib import Path

import pytest

from devflow_factory.router import load_routing_policy

REPO_ROOT = Path(__file__).resolve().parents[1]
MODELS = REPO_ROOT / "config" / "models.yaml"
ROUTING = REPO_ROOT / "config" / "routing.yaml"


def test_load_default_policy() -> None:
    policy = load_routing_policy(models_path=MODELS, routing_path=ROUTING)
    assert policy.default_tier == "medium"
    assert set(policy.tiers) >= {"nano", "small", "medium", "large"}


@pytest.mark.parametrize(
    ("tier", "prefix"),
    [
        ("nano", "openai:"),
        ("small", "anthropic:"),
        ("medium", "anthropic:"),
        ("large", "anthropic:"),
    ],
)
def test_resolve_provider_model(tier: str, prefix: str) -> None:
    policy = load_routing_policy(models_path=MODELS, routing_path=ROUTING)
    model = policy.resolve_provider_model(tier)
    assert ":" in model
    assert model.startswith(prefix)


def test_fallbacks_present() -> None:
    policy = load_routing_policy(models_path=MODELS, routing_path=ROUTING)
    fallbacks = policy.fallback_models("medium")
    assert fallbacks
    assert all(":" in m for m in fallbacks)


def test_subagent_tier_lookup() -> None:
    policy = load_routing_policy(models_path=MODELS, routing_path=ROUTING)
    assert policy.tier_for_subagent("formatter") == "nano"
    assert policy.tier_for_subagent("implementer") == "large"
    assert policy.tier_for_subagent("unknown-role") == "medium"


def test_estimate_cost() -> None:
    policy = load_routing_policy(models_path=MODELS, routing_path=ROUTING)
    medium = policy.resolve_provider_model("medium")
    cost = policy.estimate_cost_usd(medium, input_tokens=1_000_000, output_tokens=0)
    assert cost is not None
    assert cost > 0
