"""Tiered model router middleware (wrap_model_call and awrap_model_call)."""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from typing import Any

from devflow_factory.core.context import RuntimeContext
from devflow_factory.core.observability import CostLatencyEvent, emit_cost_event
from devflow_factory.core.providers import get_chat_model
from devflow_factory.router.classifier import (
    ClassificationSignals,
    RulesTaskClassifier,
    extract_text_from_messages,
)
from devflow_factory.router.policy import RoutingPolicy, load_routing_policy
from devflow_factory.router.tiers import TierName, coerce_tier

try:
    from langchain.agents.middleware.types import AgentMiddleware as _BaseMiddleware
except ImportError:

    class _BaseMiddleware:  # type: ignore[no-redef]
        """Lightweight base class when the optional [langchain] extra is not installed."""


ModelLoader = Callable[[str], Any]


def _default_model_loader(spec: str) -> Any:
    return get_chat_model(spec, cache=False)


def _runtime_context(request: Any) -> RuntimeContext | None:
    runtime = getattr(request, "runtime", None)
    ctx = getattr(runtime, "context", None) if runtime is not None else None
    if isinstance(ctx, RuntimeContext):
        return ctx
    return None


def _usage_from_response(response: Any) -> tuple[int | None, int | None]:
    input_tokens: int | None = None
    output_tokens: int | None = None
    for message in getattr(response, "result", None) or []:
        usage = getattr(message, "usage_metadata", None)
        if not usage:
            continue
        if isinstance(usage, dict):
            inp = usage.get("input_tokens")
            out = usage.get("output_tokens")
        else:
            inp = getattr(usage, "input_tokens", None)
            out = getattr(usage, "output_tokens", None)
        if inp is not None:
            input_tokens = (input_tokens or 0) + int(inp)
        if out is not None:
            output_tokens = (output_tokens or 0) + int(out)
    return input_tokens, output_tokens


class ModelRouterMiddleware(_BaseMiddleware):
    """Classify task to tier, resolve provider:model chain, and emit cost events.

    On primary failure, retries configured fallbacks lazily so unused provider
    SDKs are never eagerly imported.
    """

    def __init__(
        self,
        policy: RoutingPolicy | None = None,
        *,
        classifier: RulesTaskClassifier | None = None,
        pinned_tier: TierName | None = None,
        use_fallbacks: bool = True,
        model_loader: ModelLoader | None = None,
    ) -> None:
        self.policy = policy or load_routing_policy()
        self.classifier = classifier or RulesTaskClassifier()
        self.pinned_tier = pinned_tier
        self.use_fallbacks = use_fallbacks
        self._model_loader: ModelLoader = model_loader or _default_model_loader

    def select_tier(self, request: Any) -> TierName:
        if self.pinned_tier is not None:
            return self.pinned_tier

        ctx = _runtime_context(request)
        if ctx is not None and ctx.task_tier is not None:
            return coerce_tier(ctx.task_tier)

        text = extract_text_from_messages(list(getattr(request, "messages", None) or []))
        return self.classifier.classify(ClassificationSignals(text=text))

    def select_model_chain(self, request: Any) -> tuple[TierName, list[str]]:
        ctx = _runtime_context(request)
        if ctx is not None and ctx.model_override:
            tier = (
                coerce_tier(ctx.task_tier)
                if ctx.task_tier
                else self.policy.default_tier
            )
            return tier, [ctx.model_override]

        tier = self.select_tier(request)
        route = self.policy.resolve(tier)
        chain = [route.primary]
        if self.use_fallbacks:
            chain.extend(route.fallbacks)
        return tier, chain

    def _emit(
        self,
        *,
        request: Any,
        tier: TierName,
        provider_model: str,
        latency_ms: float,
        success: bool,
        response: Any | None,
        error: str | None,
    ) -> None:
        ctx = _runtime_context(request)
        input_tokens = output_tokens = None
        if response is not None:
            input_tokens, output_tokens = _usage_from_response(response)
        cost = self.policy.estimate_cost_usd(
            provider_model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )
        if ctx is not None and cost is not None:
            ctx.cost_budget.record(cost)

        emit_cost_event(
            CostLatencyEvent(
                correlation_id=ctx.correlation_id if ctx else "unknown",
                org_id=ctx.org_id if ctx else None,
                tier=tier,
                provider_model=provider_model,
                latency_ms=latency_ms,
                success=success,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                estimated_cost_usd=cost,
                error=error,
            )
        )

    def wrap_model_call(
        self,
        request: Any,
        handler: Callable[[Any], Any],
    ) -> Any:
        tier, chain = self.select_model_chain(request)
        errors: list[str] = []
        for spec in chain:
            started = time.perf_counter()
            try:
                model = self._model_loader(spec)
                response = handler(request.override(model=model))
            except Exception as exc:  # noqa: BLE001
                self._emit(
                    request=request,
                    tier=tier,
                    provider_model=spec,
                    latency_ms=(time.perf_counter() - started) * 1000.0,
                    success=False,
                    response=None,
                    error=str(exc),
                )
                errors.append(f"{spec}: {exc}")
                continue
            self._emit(
                request=request,
                tier=tier,
                provider_model=spec,
                latency_ms=(time.perf_counter() - started) * 1000.0,
                success=True,
                response=response,
                error=None,
            )
            return response
        detail = " | ".join(errors) if errors else "empty model chain"
        raise RuntimeError(f"All models failed for tier {tier}: {detail}")

    async def awrap_model_call(
        self,
        request: Any,
        handler: Callable[[Any], Awaitable[Any]],
    ) -> Any:
        tier, chain = self.select_model_chain(request)
        errors: list[str] = []
        for spec in chain:
            started = time.perf_counter()
            try:
                model = self._model_loader(spec)
                response = await handler(request.override(model=model))
            except Exception as exc:  # noqa: BLE001
                self._emit(
                    request=request,
                    tier=tier,
                    provider_model=spec,
                    latency_ms=(time.perf_counter() - started) * 1000.0,
                    success=False,
                    response=None,
                    error=str(exc),
                )
                errors.append(f"{spec}: {exc}")
                continue
            self._emit(
                request=request,
                tier=tier,
                provider_model=spec,
                latency_ms=(time.perf_counter() - started) * 1000.0,
                success=True,
                response=response,
                error=None,
            )
            return response
        detail = " | ".join(errors) if errors else "empty model chain"
        raise RuntimeError(f"All models failed for tier {tier}: {detail}")


def build_fallback_middleware(
    policy: RoutingPolicy,
    *,
    tier: TierName | None = None,
) -> Any | None:
    """Optional LangChain ModelFallbackMiddleware (eager provider imports).

    Prefer the lazy fallback built into ``ModelRouterMiddleware``. This helper
    remains for callers that want the stock LangChain middleware explicitly.
    """
    route = policy.resolve(tier or policy.default_tier)
    if not route.fallbacks:
        return None
    try:
        from langchain.agents.middleware import ModelFallbackMiddleware
    except ImportError as exc:
        raise ImportError(
            "langchain is required for build_fallback_middleware; "
            'install with `pip install "devflow-agent-factory[langchain]"`.'
        ) from exc
    return ModelFallbackMiddleware(route.fallbacks[0], *route.fallbacks[1:])


def build_router_middleware_stack(
    policy: RoutingPolicy | None = None,
    *,
    pinned_tier: TierName | None = None,
    include_fallback: bool = True,
    use_langchain_fallback_middleware: bool = False,
    model_loader: ModelLoader | None = None,
) -> list[Any]:
    """Router middleware stack for ``create_harness_agent``.

    By default fallbacks are handled lazily inside ``ModelRouterMiddleware``.
    Set ``use_langchain_fallback_middleware=True`` to also attach stock
    ``ModelFallbackMiddleware`` (requires provider packages installed).
    """
    resolved = policy or load_routing_policy()
    stack: list[Any] = [
        ModelRouterMiddleware(
            resolved,
            pinned_tier=pinned_tier,
            use_fallbacks=include_fallback,
            model_loader=model_loader,
        )
    ]
    if use_langchain_fallback_middleware:
        fallback = build_fallback_middleware(
            resolved, tier=pinned_tier or resolved.default_tier
        )
        if fallback is not None:
            stack.append(fallback)
    return stack
