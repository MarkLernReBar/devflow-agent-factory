"""Provider-agnostic Deep Agents wrapper with workspace defaults."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from devflow_factory.core.backend import build_filesystem_backend
from devflow_factory.core.context import RuntimeContext
from devflow_factory.core.defaults import (
    DEFAULT_SYSTEM_PROMPT,
    default_interrupt_on,
    default_memory_paths,
    default_skills_paths,
)
from devflow_factory.core.providers import parse_provider_model
from devflow_factory.core.tool_policy import ToolExclusionMiddleware


def _load_deep_agent_runtime() -> tuple[Callable[..., Any], Callable[[], Any]]:
    try:
        from deepagents import create_deep_agent
        from langgraph.checkpoint.memory import MemorySaver
    except ImportError as exc:
        raise ImportError(
            "deepagents and langgraph are required for create_harness_agent; "
            'install with `pip install "devflow-agent-factory[langchain]"`.'
        ) from exc
    return create_deep_agent, MemorySaver


def create_harness_agent(
    *,
    model: str | Any | None = None,
    project_root: str | Path | None = None,
    system_prompt: str | None = None,
    tools: Sequence[Any] | None = None,
    subagents: Sequence[Any] | None = None,
    skills: list[str] | None = None,
    memory: list[str] | None = None,
    middleware: Sequence[Any] | None = None,
    interrupt_on: dict[str, Any] | None = None,
    hitl_writes: bool = True,
    excluded_tools: Sequence[str] | frozenset[str] | None = None,
    permissions: list[Any] | None = None,
    backend: Any | None = None,
    checkpointer: Any | None = None,
    name: str = "devflow",
    context_schema: type[Any] | None = None,
    debug: bool = False,
) -> Any:
    """Wrap ``create_deep_agent`` with workspace-scoped defaults.

    Defaults:
    - Filesystem backend rooted at ``project_root``
    - Memory from ``AGENTS.md`` / ``CLAUDE.md`` when present
    - Skills path when ``./skills`` exists
    - HITL ``interrupt_on`` for ``write_file`` / ``edit_file``
    - ``RuntimeContext`` as context_schema
    - MemorySaver checkpointer when HITL is enabled

    ``model`` is required. Routing policy lives in YAML, so callers that want
    policy defaults should use ``create_routed_harness_agent`` from the router
    subpackage.

    ``excluded_tools`` attaches late tool-exclusion middleware because Deep
    Agents ``tools=`` is additive and never removes built-in tools.
    """
    if model is None:
        raise ValueError(
            "model is required; pass provider:model or use "
            "create_routed_harness_agent for YAML routing policy defaults"
        )

    root = Path(project_root or Path.cwd()).resolve()
    resolved_model: Any
    if isinstance(model, str):
        # Validate provider:model shape without eagerly importing provider SDKs.
        parse_provider_model(model)
        resolved_model = model
    else:
        resolved_model = model

    create_deep_agent, memory_saver_cls = _load_deep_agent_runtime()

    resolved_backend = backend or build_filesystem_backend(root)
    resolved_memory = memory if memory is not None else default_memory_paths(root)
    resolved_skills = skills if skills is not None else default_skills_paths(root)
    resolved_interrupt = (
        interrupt_on
        if interrupt_on is not None
        else default_interrupt_on(hitl_writes=hitl_writes)
    )
    resolved_checkpointer = checkpointer
    if resolved_checkpointer is None and resolved_interrupt:
        resolved_checkpointer = memory_saver_cls()

    # User middleware runs after built-in tool injection, so exclusion here
    # strips blocked built-ins from the model request.
    stacked_middleware: list[Any] = list(middleware or ())
    if excluded_tools:
        stacked_middleware.append(
            ToolExclusionMiddleware(excluded=frozenset(excluded_tools))
        )

    return create_deep_agent(
        model=resolved_model,
        tools=tools,
        system_prompt=system_prompt or DEFAULT_SYSTEM_PROMPT,
        middleware=tuple(stacked_middleware),
        subagents=list(subagents) if subagents else None,
        skills=resolved_skills or None,
        memory=resolved_memory or None,
        permissions=permissions,
        backend=resolved_backend,
        interrupt_on=resolved_interrupt,
        context_schema=context_schema or RuntimeContext,
        checkpointer=resolved_checkpointer,
        debug=debug,
        name=name,
    )
