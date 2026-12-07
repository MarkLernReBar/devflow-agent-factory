"""Cost and latency event types and an in-process sink."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any

logger = logging.getLogger("devflow_factory.observability")


@dataclass
class CostLatencyEvent:
    """Emitted once per model call by the router middleware."""

    correlation_id: str
    org_id: str | None
    tier: str
    provider_model: str
    latency_ms: float
    success: bool
    input_tokens: int | None = None
    output_tokens: int | None = None
    estimated_cost_usd: float | None = None
    error: str | None = None
    agent_name: str | None = None
    ts: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


EventHandler = Callable[[CostLatencyEvent], None]

_handlers: list[EventHandler] = []
_events: list[CostLatencyEvent] = []


def register_event_handler(handler: EventHandler) -> None:
    _handlers.append(handler)


def clear_event_handlers() -> None:
    _handlers.clear()


def clear_recorded_events() -> None:
    _events.clear()


def recorded_events() -> list[CostLatencyEvent]:
    return list(_events)


def emit_cost_event(event: CostLatencyEvent) -> None:
    """Record and dispatch a cost/latency event."""
    _events.append(event)
    logger.info(
        "model_call tier=%s model=%s latency_ms=%.1f success=%s cost=%s corr=%s",
        event.tier,
        event.provider_model,
        event.latency_ms,
        event.success,
        event.estimated_cost_usd,
        event.correlation_id,
    )
    for handler in _handlers:
        try:
            handler(event)
        except Exception:  # noqa: BLE001 — observability must not break the agent
            logger.exception("cost event handler failed")
