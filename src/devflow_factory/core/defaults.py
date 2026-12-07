"""Default workspace paths, prompts, and write interrupts for agent construction."""

from __future__ import annotations

from pathlib import Path
from typing import Any

# Built-in Deep Agents filesystem write tools are HITL-gated by default.
DEFAULT_WRITE_INTERRUPT_ON: dict[str, bool] = {
    "write_file": True,
    "edit_file": True,
}

DEFAULT_SYSTEM_PROMPT = """\
You are a devflow agent working inside the project workspace.

Prefer small, verified changes.
Use subagents when delegation improves quality or cost.
Respect human-in-the-loop interrupts on write tools.
"""


def default_memory_paths(project_root: str | Path) -> list[str]:
    """Return project AGENTS.md and CLAUDE.md paths when present."""
    root = Path(project_root).resolve()
    candidates = [root / "AGENTS.md", root / "CLAUDE.md"]
    return [str(p) for p in candidates if p.is_file()]


def default_skills_paths(project_root: str | Path) -> list[str]:
    """Skills directories under the project (virtual path convention)."""
    root = Path(project_root).resolve()
    skills = root / "skills"
    if skills.is_dir():
        return ["/skills/"]
    return []


def default_interrupt_on(
    *,
    hitl_writes: bool = True,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    if not hitl_writes and not extra:
        return None
    out: dict[str, Any] = {}
    if hitl_writes:
        out.update(DEFAULT_WRITE_INTERRUPT_ON)
    if extra:
        out.update(extra)
    return out or None
