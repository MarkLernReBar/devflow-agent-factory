"""Load model catalog and routing YAML and resolve tier to provider:model chains."""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from devflow_factory.router.tiers import TIERS, TierName, coerce_tier


def _discover_config(filename: str) -> Path:
    here = Path(__file__).resolve()
    candidates: list[Path] = [
        here.parents[3] / "config" / filename,
        Path.cwd().resolve() / "config" / filename,
    ]
    for parent in Path.cwd().resolve().parents:
        candidates.append(parent / "config" / filename)
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return here.parents[3] / "config" / filename


@dataclass(frozen=True)
class ModelCostRates:
    input_per_1m: float = 0.0
    output_per_1m: float = 0.0


@dataclass(frozen=True)
class TierRoute:
    tier: TierName
    primary: str
    fallbacks: tuple[str, ...] = ()


@dataclass
class RoutingPolicy:
    """Resolved routing policy mapping tiers and subagent roles to models."""

    default_tier: TierName = "medium"
    tiers: dict[TierName, TierRoute] = field(default_factory=dict)
    subagent_tiers: dict[str, TierName] = field(default_factory=dict)
    model_costs: dict[str, ModelCostRates] = field(default_factory=dict)
    classifier_mode: str = "rules"
    models_path: Path | None = None
    routing_path: Path | None = None

    def resolve(self, tier: str | TierName) -> TierRoute:
        key = coerce_tier(str(tier))
        if key not in self.tiers:
            raise KeyError(f"No route configured for tier {key!r}")
        return self.tiers[key]

    def resolve_provider_model(self, tier: str | TierName) -> str:
        return self.resolve(tier).primary

    def fallback_models(self, tier: str | TierName) -> list[str]:
        route = self.resolve(tier)
        return list(route.fallbacks)

    def tier_for_subagent(self, name: str, default: TierName | None = None) -> TierName:
        if name in self.subagent_tiers:
            return self.subagent_tiers[name]
        return default or self.default_tier

    def estimate_cost_usd(
        self,
        provider_model: str,
        *,
        input_tokens: int | None,
        output_tokens: int | None,
    ) -> float | None:
        rates = self.model_costs.get(provider_model)
        if rates is None:
            return None
        inp = (input_tokens or 0) / 1_000_000.0 * rates.input_per_1m
        out = (output_tokens or 0) / 1_000_000.0 * rates.output_per_1m
        return round(inp + out, 8)


def _load_yaml(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"Config not found: {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Expected mapping in {path}")
    return data


def _parse_model_costs(models_data: dict[str, Any]) -> dict[str, ModelCostRates]:
    costs: dict[str, ModelCostRates] = {}
    providers = models_data.get("providers") or {}
    for provider_block in providers.values():
        if not isinstance(provider_block, dict):
            continue
        for model_meta in (provider_block.get("models") or {}).values():
            if not isinstance(model_meta, dict):
                continue
            model_id = model_meta.get("id")
            if not model_id:
                continue
            costs[str(model_id)] = ModelCostRates(
                input_per_1m=float(model_meta.get("input_per_1m") or 0.0),
                output_per_1m=float(model_meta.get("output_per_1m") or 0.0),
            )
    return costs


@lru_cache(maxsize=16)
def _load_routing_policy_cached(models_key: str, routing_key: str) -> RoutingPolicy:
    models_file = Path(models_key)
    routing_file = Path(routing_key)

    models_data = _load_yaml(models_file)
    routing_data = _load_yaml(routing_file)

    default_tier = coerce_tier(str(routing_data.get("default_tier") or "medium"))
    tiers_raw = routing_data.get("tiers") or {}
    tiers: dict[TierName, TierRoute] = {}
    for name in TIERS:
        block = tiers_raw.get(name)
        if not block:
            continue
        primary = str(block["primary"])
        fallbacks = tuple(str(x) for x in (block.get("fallbacks") or []))
        tiers[name] = TierRoute(tier=name, primary=primary, fallbacks=fallbacks)

    if not tiers:
        raise ValueError(f"No tiers defined in {routing_file}")

    subagent_tiers = {
        str(k): coerce_tier(str(v))
        for k, v in (routing_data.get("subagent_tiers") or {}).items()
    }
    classifier = routing_data.get("classifier") or {}
    return RoutingPolicy(
        default_tier=default_tier,
        tiers=tiers,
        subagent_tiers=subagent_tiers,
        model_costs=_parse_model_costs(models_data),
        classifier_mode=str(classifier.get("mode") or "rules"),
        models_path=models_file,
        routing_path=routing_file,
    )


def load_routing_policy(
    *,
    models_path: str | Path | None = None,
    routing_path: str | Path | None = None,
) -> RoutingPolicy:
    """Load ``models.yaml`` and ``routing.yaml`` into a ``RoutingPolicy``."""
    models_file = Path(models_path) if models_path else _discover_config("models.yaml")
    routing_file = Path(routing_path) if routing_path else _discover_config("routing.yaml")
    return _load_routing_policy_cached(
        str(models_file.resolve()),
        str(routing_file.resolve()),
    )
