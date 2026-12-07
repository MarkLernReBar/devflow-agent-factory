"""Success-criteria checks for routing (config-only providers, tier split)."""

from __future__ import annotations

from pathlib import Path

import yaml

from devflow_factory.router import RulesTaskClassifier, load_routing_policy

REPO_ROOT = Path(__file__).resolve().parents[1]
MODELS = REPO_ROOT / "config" / "models.yaml"
ROUTING = REPO_ROOT / "config" / "routing.yaml"

TRIVIAL = "status update please"
CROSS_SURFACE = (
    "Design the architecture for a cross-surface migration with blast radius"
)


def test_trivial_vs_cross_surface_tiers_differ() -> None:
    clf = RulesTaskClassifier()
    trivial_tier = clf.classify_text(TRIVIAL)
    cross_tier = clf.classify_text(CROSS_SURFACE)
    assert trivial_tier == "nano"
    assert cross_tier == "large"
    assert trivial_tier != cross_tier

    policy = load_routing_policy(models_path=MODELS, routing_path=ROUTING)
    trivial_model = policy.resolve_provider_model(trivial_tier)
    cross_model = policy.resolve_provider_model(cross_tier)
    assert trivial_model != cross_model
    assert ":" in trivial_model and ":" in cross_model


def test_same_task_classifiable_against_two_provider_mappings(tmp_path: Path) -> None:
    """Same classification resolves to >=2 providers by swapping routing YAML only."""
    models_src = yaml.safe_load(MODELS.read_text(encoding="utf-8"))
    models_path = tmp_path / "models.yaml"
    models_path.write_text(yaml.safe_dump(models_src), encoding="utf-8")

    routing_a = {
        "default_tier": "medium",
        "tiers": {
            "nano": {
                "primary": "openai:gpt-5-mini",
                "fallbacks": ["anthropic:claude-haiku-4-5"],
            },
            "small": {"primary": "openai:gpt-5-mini", "fallbacks": []},
            "medium": {
                "primary": "openai:gpt-5.5",
                "fallbacks": ["anthropic:claude-sonnet-4-6"],
            },
            "large": {"primary": "openai:gpt-5.5", "fallbacks": []},
        },
        "classifier": {"mode": "rules"},
    }
    routing_b = {
        "default_tier": "medium",
        "tiers": {
            "nano": {
                "primary": "anthropic:claude-haiku-4-5",
                "fallbacks": ["openai:gpt-5-mini"],
            },
            "small": {"primary": "anthropic:claude-haiku-4-5", "fallbacks": []},
            "medium": {
                "primary": "anthropic:claude-sonnet-4-6",
                "fallbacks": ["openai:gpt-5.5"],
            },
            "large": {"primary": "anthropic:claude-opus-4-6", "fallbacks": []},
        },
        "classifier": {"mode": "rules"},
    }
    path_a = tmp_path / "routing_a.yaml"
    path_b = tmp_path / "routing_b.yaml"
    path_a.write_text(yaml.safe_dump(routing_a), encoding="utf-8")
    path_b.write_text(yaml.safe_dump(routing_b), encoding="utf-8")

    clf = RulesTaskClassifier()
    tier = clf.classify_text("Implement the multi-file feature and PR review against AC")
    assert tier == "medium"

    policy_a = load_routing_policy(models_path=models_path, routing_path=path_a)
    policy_b = load_routing_policy(models_path=models_path, routing_path=path_b)
    model_a = policy_a.resolve_provider_model(tier)
    model_b = policy_b.resolve_provider_model(tier)
    assert model_a.startswith("openai:")
    assert model_b.startswith("anthropic:")
    assert model_a != model_b


def test_org_fallbacks_cover_second_provider() -> None:
    policy = load_routing_policy(models_path=MODELS, routing_path=ROUTING)
    primary = policy.resolve_provider_model("medium")
    fallbacks = policy.fallback_models("medium")
    providers = {primary.split(":", 1)[0], *(m.split(":", 1)[0] for m in fallbacks)}
    assert len(providers) >= 2
