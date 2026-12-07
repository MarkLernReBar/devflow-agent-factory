"""Offline tests for ModelRouterMiddleware, fallback resolution, cost events, and CLI."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from devflow_factory.cli import main as cli_main
from devflow_factory.core import (
    CostBudget,
    RuntimeContext,
    clear_event_handlers,
    clear_recorded_events,
    recorded_events,
)
from devflow_factory.router import (
    ModelRouterMiddleware,
    build_tiered_subagent,
    load_routing_policy,
)


@dataclass
class _FakeRuntime:
    context: RuntimeContext | None = None


@dataclass
class _FakeMessage:
    content: str
    usage_metadata: dict[str, int] | None = None


@dataclass
class _FakeResponse:
    result: list[_FakeMessage]


@dataclass
class _FakeRequest:
    messages: list[Any]
    model: Any = None
    runtime: _FakeRuntime | None = None

    def override(self, **kwargs: Any) -> _FakeRequest:
        return _FakeRequest(
            messages=self.messages,
            model=kwargs.get("model", self.model),
            runtime=self.runtime,
        )


def test_router_middleware_falls_back_and_emits_cost_events() -> None:
    clear_recorded_events()
    clear_event_handlers()
    policy = load_routing_policy()
    ctx = RuntimeContext(
        org_id="acme",
        project_root=".",
        cost_budget=CostBudget(max_usd=1.0),
    )

    mw = ModelRouterMiddleware(
        policy=policy,
        model_loader=lambda spec: f"loaded:{spec}",
    )

    attempts: list[str] = []

    def flaky_handler(req: _FakeRequest) -> _FakeResponse:
        attempts.append(req.model)
        if len(attempts) == 1:
            raise TimeoutError("primary provider rate limited")
        return _FakeResponse(
            result=[
                _FakeMessage(
                    content="done",
                    usage_metadata={"input_tokens": 2000, "output_tokens": 500},
                )
            ]
        )

    req = _FakeRequest(
        messages=[_FakeMessage("Implement the multi-file feature and PR review against AC")],
        runtime=_FakeRuntime(context=ctx),
    )
    resp = mw.wrap_model_call(req, flaky_handler)
    assert resp.result[0].content == "done"

    medium_route = policy.resolve("medium")
    assert attempts == [
        f"loaded:{medium_route.primary}",
        f"loaded:{medium_route.fallbacks[0]}",
    ]

    events = recorded_events()
    assert len(events) == 2
    assert events[0].success is False
    assert events[0].provider_model == medium_route.primary
    assert "rate limited" in (events[0].error or "")
    assert events[1].success is True
    assert events[1].provider_model == medium_route.fallbacks[0]
    assert events[1].estimated_cost_usd is not None
    assert events[1].estimated_cost_usd > 0
    assert ctx.cost_budget.spent_usd == pytest.approx(events[1].estimated_cost_usd)


def test_router_middleware_honors_model_override_and_subagent_tier() -> None:
    policy = load_routing_policy()
    ctx = RuntimeContext(
        org_id="acme",
        project_root=".",
        model_override="ollama:llama3.2",
    )
    mw = ModelRouterMiddleware(policy=policy, model_loader=lambda spec: spec)
    tier, chain = mw.select_model_chain(
        _FakeRequest(messages=[_FakeMessage("architecture redesign")], runtime=_FakeRuntime(ctx))
    )
    assert tier == "medium"
    assert chain == ["ollama:llama3.2"]

    formatter = build_tiered_subagent(
        name="formatter",
        description="Format markdown tables",
        system_prompt="Keep diffs minimal.",
        policy=policy,
    )
    assert formatter["model"] == policy.resolve_provider_model("nano")
    assert formatter["middleware"][0].pinned_tier == "nano"


def test_cli_factory_project_check_and_route(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pack_dir = tmp_path / "cli_pack"
    assert cli_main(["factory", "init", str(pack_dir), "--name", "cli_pack"]) == 0
    assert cli_main(["factory", "project", "--pack", str(pack_dir), "--check"]) == 0
    assert cli_main(["route", "status update please", "--json"]) == 0
    out = capsys.readouterr().out
    assert '"tier": "nano"' in out
    assert cli_main(["providers", "verify"]) == 0
