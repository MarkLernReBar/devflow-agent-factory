"""Model router: classify tasks, map tiers, and resolve provider:model chains."""

from devflow_factory.router.classifier import (
    ClassificationSignals,
    RulesTaskClassifier,
    extract_text_from_messages,
)
from devflow_factory.router.harness import create_routed_harness_agent
from devflow_factory.router.middleware import (
    ModelRouterMiddleware,
    build_fallback_middleware,
    build_router_middleware_stack,
)
from devflow_factory.router.policy import (
    ModelCostRates,
    RoutingPolicy,
    TierRoute,
    load_routing_policy,
)
from devflow_factory.router.subagents import build_tiered_subagent
from devflow_factory.router.tiers import TIERS, TierName, coerce_tier
from devflow_factory.router.verify import (
    LiveSmokeResult,
    ProviderRemapResult,
    ProviderVerifyReport,
    optional_live_smoke,
    verify_config_remap,
    verify_providers,
)

__version__ = "0.1.0"

__all__ = [
    "TIERS",
    "ClassificationSignals",
    "LiveSmokeResult",
    "ModelCostRates",
    "ModelRouterMiddleware",
    "ProviderRemapResult",
    "ProviderVerifyReport",
    "RoutingPolicy",
    "RulesTaskClassifier",
    "TierName",
    "TierRoute",
    "build_fallback_middleware",
    "build_router_middleware_stack",
    "build_tiered_subagent",
    "coerce_tier",
    "create_routed_harness_agent",
    "extract_text_from_messages",
    "load_routing_policy",
    "optional_live_smoke",
    "verify_config_remap",
    "verify_providers",
    "__version__",
]
