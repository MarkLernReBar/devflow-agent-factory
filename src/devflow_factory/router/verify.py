"""Multi-provider verification helpers (config remap and optional live smoke).

Config-only remapping proves the same task resolves to at least two distinct
providers by swapping routing YAML alone. Optional live smoke runs only when
explicitly enabled and API keys exist in the environment.
"""

from __future__ import annotations

import os
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import yaml

from devflow_factory.router.classifier import RulesTaskClassifier
from devflow_factory.router.policy import load_routing_policy

# Environment variables mapped to provider prefixes in provider:model strings.
_PROVIDER_ENV_KEYS: dict[str, tuple[str, ...]] = {
    "anthropic": ("ANTHROPIC_API_KEY",),
    "openai": ("OPENAI_API_KEY",),
    "google_genai": ("GOOGLE_API_KEY", "GEMINI_API_KEY"),
    "ollama": ("OLLAMA_HOST", "OLLAMA_API_BASE"),
}


@dataclass
class ProviderRemapResult:
    task: str
    tier: str
    mappings: list[dict[str, str]] = field(default_factory=list)
    distinct_providers: list[str] = field(default_factory=list)
    ok: bool = False
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class LiveSmokeResult:
    attempted: bool
    provider_model: str | None = None
    ok: bool = False
    skipped: bool = True
    detail: str = "no API keys in environment"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ProviderVerifyReport:
    remap: ProviderRemapResult
    live: LiveSmokeResult
    ok: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "remap": self.remap.to_dict(),
            "live": self.live.to_dict(),
            "ok": self.ok,
        }


def provider_keys_present(provider: str) -> bool:
    keys = _PROVIDER_ENV_KEYS.get(provider, ())
    return any(bool(os.environ.get(k, "").strip()) for k in keys)


def verify_config_remap(
    *,
    task: str = "Implement the multi-file feature and PR review against AC",
    models_path: Path | str | None = None,
    tmp_dir: Path | None = None,
) -> ProviderRemapResult:
    """Classify one task and resolve it under two routing YAMLs (>=2 providers)."""
    policy_default = load_routing_policy(models_path=models_path)
    models_src_path = Path(models_path) if models_path else policy_default.models_path
    if models_src_path is None or not Path(models_src_path).is_file():
        return ProviderRemapResult(
            task=task,
            tier="unknown",
            ok=False,
            detail="models.yaml not found",
        )

    models_src = yaml.safe_load(Path(models_src_path).read_text(encoding="utf-8"))
    work = (
        Path(tmp_dir)
        if tmp_dir is not None
        else Path(tempfile.mkdtemp(prefix="devflow-provider-verify-"))
    )
    work.mkdir(parents=True, exist_ok=True)

    models_copy = work / "models.yaml"
    models_copy.write_text(yaml.safe_dump(models_src), encoding="utf-8")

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

    path_a = work / "routing_a.yaml"
    path_b = work / "routing_b.yaml"
    path_a.write_text(yaml.safe_dump(routing_a), encoding="utf-8")
    path_b.write_text(yaml.safe_dump(routing_b), encoding="utf-8")

    clf = RulesTaskClassifier()
    tier = clf.classify_text(task)
    policy_a = load_routing_policy(models_path=models_copy, routing_path=path_a)
    policy_b = load_routing_policy(models_path=models_copy, routing_path=path_b)
    model_a = policy_a.resolve_provider_model(tier)
    model_b = policy_b.resolve_provider_model(tier)
    provider_a = model_a.split(":", 1)[0]
    provider_b = model_b.split(":", 1)[0]
    distinct = sorted({provider_a, provider_b})
    ok = len(distinct) >= 2 and model_a != model_b
    return ProviderRemapResult(
        task=task,
        tier=tier,
        mappings=[
            {"label": "routing_a", "provider_model": model_a, "provider": provider_a},
            {"label": "routing_b", "provider_model": model_b, "provider": provider_b},
        ],
        distinct_providers=distinct,
        ok=ok,
        detail=(
            "config remap resolved >=2 providers"
            if ok
            else "remap did not diversify providers"
        ),
    )


def optional_live_smoke(
    *,
    provider_model: str | None = None,
    live: bool = False,
) -> LiveSmokeResult:
    """Optionally invoke one chat model when keys exist.

    Never raises for missing keys. When ``live`` is False, always skips.
    """
    if not live:
        return LiveSmokeResult(
            attempted=False,
            skipped=True,
            detail="live smoke disabled (pass --live to attempt when keys exist)",
        )

    policy = load_routing_policy()
    spec = provider_model or policy.resolve_provider_model(policy.default_tier)
    provider = spec.split(":", 1)[0]
    if not provider_keys_present(provider):
        return LiveSmokeResult(
            attempted=False,
            provider_model=spec,
            skipped=True,
            ok=True,
            detail=f"no API key for provider {provider!r}; skipped",
        )

    try:
        from devflow_factory.core.providers import get_chat_model

        model = get_chat_model(spec, cache=False)
        result = model.invoke("Reply with the single word: pong")
        content = getattr(result, "content", result)
        text = str(content)
        return LiveSmokeResult(
            attempted=True,
            provider_model=spec,
            ok=True,
            skipped=False,
            detail=f"live invoke ok ({len(text)} chars)",
        )
    except Exception as exc:  # noqa: BLE001 — smoke must not crash CLI
        return LiveSmokeResult(
            attempted=True,
            provider_model=spec,
            ok=False,
            skipped=False,
            detail=f"live invoke failed: {exc}",
        )


def verify_providers(
    *,
    task: str = "Implement the multi-file feature and PR review against AC",
    models_path: Path | str | None = None,
    live: bool = False,
    tmp_dir: Path | None = None,
) -> ProviderVerifyReport:
    remap = verify_config_remap(task=task, models_path=models_path, tmp_dir=tmp_dir)
    live_result = optional_live_smoke(
        provider_model=remap.mappings[0]["provider_model"] if remap.mappings else None,
        live=live,
    )
    ok = remap.ok and (live_result.ok or live_result.skipped)
    return ProviderVerifyReport(remap=remap, live=live_result, ok=ok)
