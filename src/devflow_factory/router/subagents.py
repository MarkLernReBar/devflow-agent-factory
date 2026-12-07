"""Helpers so subagents carry their own pinned model tier."""

from __future__ import annotations

from typing import Any

from devflow_factory.router.middleware import ModelLoader, build_router_middleware_stack
from devflow_factory.router.policy import RoutingPolicy, load_routing_policy
from devflow_factory.router.tiers import TierName, coerce_tier


def build_tiered_subagent(
    *,
    name: str,
    description: str,
    system_prompt: str,
    tier: str | TierName | None = None,
    policy: RoutingPolicy | None = None,
    tools: list[Any] | None = None,
    extra: dict[str, Any] | None = None,
    model_loader: ModelLoader | None = None,
) -> dict[str, Any]:
    """Build a Deep Agents SubAgent spec with tier-resolved model and router pin.

    Subagents inherit routing policy but pin to their configured tier so a
    formatter stays on ``nano`` while an implementer runs on ``large``.
    """
    resolved_policy = policy or load_routing_policy()
    resolved_tier: TierName
    if tier is not None:
        resolved_tier = coerce_tier(str(tier))
    else:
        resolved_tier = resolved_policy.tier_for_subagent(name)

    route = resolved_policy.resolve(resolved_tier)
    spec: dict[str, Any] = {
        "name": name,
        "description": description,
        "system_prompt": system_prompt,
        "model": route.primary,
        "middleware": build_router_middleware_stack(
            resolved_policy,
            pinned_tier=resolved_tier,
            include_fallback=True,
            model_loader=model_loader,
        ),
    }
    if tools is not None:
        spec["tools"] = tools
    if extra:
        spec.update(extra)
    return spec
