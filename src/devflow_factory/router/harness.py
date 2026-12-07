"""Compose core agent wrapper with tiered model router middleware."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from devflow_factory.core import create_harness_agent
from devflow_factory.router.middleware import build_router_middleware_stack
from devflow_factory.router.policy import RoutingPolicy, load_routing_policy
from devflow_factory.router.tiers import TierName


def create_routed_harness_agent(
    *,
    project_root: str | Path | None = None,
    model: str | Any | None = None,
    policy: RoutingPolicy | None = None,
    pinned_tier: TierName | None = None,
    system_prompt: str | None = None,
    tools: Sequence[Any] | None = None,
    subagents: Sequence[Any] | None = None,
    hitl_writes: bool = True,
    excluded_tools: Sequence[str] | frozenset[str] | None = None,
    permissions: list[Any] | None = None,
    name: str = "devflow",
    debug: bool = False,
    extra_middleware: Sequence[Any] | None = None,
) -> Any:
    """Create a Deep Agents runtime with classifier and tier router attached."""
    resolved_policy = policy or load_routing_policy()
    default_model = model or resolved_policy.resolve_provider_model(
        pinned_tier or resolved_policy.default_tier
    )
    middleware = [
        *build_router_middleware_stack(
            resolved_policy,
            pinned_tier=pinned_tier,
            include_fallback=True,
        ),
        *(extra_middleware or ()),
    ]
    return create_harness_agent(
        model=default_model,
        project_root=project_root,
        system_prompt=system_prompt,
        tools=tools,
        subagents=subagents,
        middleware=middleware,
        hitl_writes=hitl_writes,
        excluded_tools=excluded_tools,
        permissions=permissions,
        name=name,
        debug=debug,
    )
