"""Artifact-only tool exclusion and core agent assembly checks."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest

from devflow_factory.core import (
    ARTIFACT_ONLY_EXCLUDED_TOOLS,
    ToolExclusionMiddleware,
    create_harness_agent,
    parse_provider_model,
)


def test_create_harness_agent_requires_model() -> None:
    with pytest.raises(ValueError, match="model is required"):
        create_harness_agent(model=None)


def test_parse_provider_model_validates_shape() -> None:
    assert parse_provider_model("anthropic:claude-sonnet-4-6") == (
        "anthropic",
        "claude-sonnet-4-6",
    )
    with pytest.raises(ValueError, match="provider:model"):
        parse_provider_model("gpt-5-mini")


def test_create_harness_agent_stacks_exclusion_middleware(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Excluded tools attach late in the middleware stack after caller middleware."""
    captured_kwargs: dict[str, Any] = {}

    def fake_create_deep_agent(**kwargs: Any) -> dict[str, Any]:
        captured_kwargs.update(kwargs)
        return {"agent": "fake"}

    class FakeSaver:
        pass

    from devflow_factory.core import agent as agent_mod

    monkeypatch.setattr(
        agent_mod,
        "_load_deep_agent_runtime",
        lambda: (fake_create_deep_agent, FakeSaver),
    )

    sentinel_mw = object()
    result = create_harness_agent(
        model="openai:gpt-5-mini",
        project_root=".",
        system_prompt="artifact only",
        tools=[],
        middleware=[sentinel_mw],
        excluded_tools=ARTIFACT_ONLY_EXCLUDED_TOOLS,
        hitl_writes=True,
        backend=object(),
        memory=[],
        skills=[],
    )

    assert result == {"agent": "fake"}
    mw_stack = captured_kwargs["middleware"]
    assert len(mw_stack) == 2
    assert mw_stack[0] is sentinel_mw
    assert isinstance(mw_stack[1], ToolExclusionMiddleware)
    assert isinstance(captured_kwargs["checkpointer"], FakeSaver)


def test_tool_exclusion_middleware_filters_request_tools() -> None:
    mw = ToolExclusionMiddleware(excluded={"write_file", "task"})

    class _Req:
        def __init__(self, tools: list[Any]) -> None:
            self.tools = tools

        def override(self, **kwargs: Any) -> _Req:
            return _Req(kwargs.get("tools", self.tools))

    class _Tool:
        def __init__(self, name: str) -> None:
            self.name = name

    captured: list[str] = []

    def handler(req: _Req) -> str:
        captured.extend(
            t["name"] if isinstance(t, dict) else t.name for t in req.tools
        )
        return "ok"

    req = _Req([_Tool("write_file"), _Tool("read_file"), {"name": "task"}, {"name": "grep"}])
    assert mw.wrap_model_call(req, handler) == "ok"
    assert captured == ["read_file", "grep"]


def test_tool_exclusion_middleware_async_filters_request_tools() -> None:
    mw = ToolExclusionMiddleware(excluded=ARTIFACT_ONLY_EXCLUDED_TOOLS)

    class _Req:
        def __init__(self, tools: list[Any]) -> None:
            self.tools = tools

        def override(self, **kwargs: Any) -> _Req:
            return _Req(kwargs.get("tools", self.tools))

    async def handler(req: _Req) -> list[str]:
        return [t["name"] for t in req.tools]

    req = _Req([{"name": "edit_file"}, {"name": "read_file"}, {"name": "execute"}])
    remaining = asyncio.run(mw.awrap_model_call(req, handler))
    assert remaining == ["read_file"]
