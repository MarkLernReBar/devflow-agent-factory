"""Runtime context that flows through every agent invocation."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal
from uuid import uuid4

TaskTier = Literal["nano", "small", "medium", "large"]


@dataclass
class CostBudget:
    """Soft cost controls for a run (observability and guardrails)."""

    max_usd: float | None = None
    spent_usd: float = 0.0

    def remaining(self) -> float | None:
        if self.max_usd is None:
            return None
        return max(0.0, self.max_usd - self.spent_usd)

    def record(self, amount_usd: float) -> None:
        self.spent_usd += max(0.0, amount_usd)

    def exceeded(self) -> bool:
        if self.max_usd is None:
            return False
        return self.spent_usd >= self.max_usd


@dataclass
class RuntimeContext:
    """Per-run context passed to create_deep_agent via context_schema.

    Propagates to tools and subagents through LangGraph runtime.context.
    """

    org_id: str
    project_root: str
    factory_pack: str | None = None
    task_tier: TaskTier | None = None
    correlation_id: str = field(default_factory=lambda: uuid4().hex)
    cost_budget: CostBudget = field(default_factory=CostBudget)
    # Optional pin: when set, router skips classification and uses this model.
    model_override: str | None = None
