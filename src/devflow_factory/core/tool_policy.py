"""Tool visibility and containment middleware for agent runs.

Deep Agents treats ``tools=`` as additive, so built-in write tools are never
removed by passing an empty list. Exclusion goes through late middleware.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Sequence
from typing import Any

try:
    from langchain.agents.middleware.types import AgentMiddleware as _BaseMiddleware
except ImportError:

    class _BaseMiddleware:  # type: ignore[no-redef]
        """Lightweight base class when the optional [langchain] extra is not installed."""


# Mutating / delegation tools that artifact-only stages must not expose.
ARTIFACT_ONLY_EXCLUDED_TOOLS: frozenset[str] = frozenset(
    {
        "write_file",
        "edit_file",
        "execute",
        "task",
        "write_todos",
    }
)


def _tool_name(tool: Any) -> str:
    name = getattr(tool, "name", None)
    if isinstance(name, str) and name:
        return name
    if isinstance(tool, dict):
        raw = tool.get("name")
        if isinstance(raw, str):
            return raw
    return str(tool)


class ToolExclusionMiddleware(_BaseMiddleware):
    """Filter excluded tools from the model request late in the middleware stack.

    Tools remain registered in the graph ToolNode for compatibility, but the
    model never sees excluded tools. Combined with HITL or filesystem deny rules,
    writes cannot proceed in read-only or artifact-only stages.
    """

    def __init__(self, *, excluded: Sequence[str] | frozenset[str]) -> None:
        self._excluded = frozenset(excluded)

    def wrap_model_call(
        self,
        request: Any,
        handler: Callable[[Any], Any],
    ) -> Any:
        if self._excluded:
            filtered = [t for t in request.tools if _tool_name(t) not in self._excluded]
            request = request.override(tools=filtered)
        return handler(request)

    async def awrap_model_call(
        self,
        request: Any,
        handler: Callable[[Any], Awaitable[Any]],
    ) -> Any:
        if self._excluded:
            filtered = [t for t in request.tools if _tool_name(t) not in self._excluded]
            request = request.override(tools=filtered)
        return await handler(request)
