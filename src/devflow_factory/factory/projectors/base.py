"""Shared IDE projector helpers and runtime target map."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Callable

from devflow_factory.factory.pack import FactoryPack
from devflow_factory.factory.schema import Surface

RUNTIME_TARGETS: dict[str, dict[str, Any]] = {
    "codex": {
        "agent_dir": ".codex/agents",
        "skill_dir": ".codex/skills",
        "skill_slug": lambda key: "surface-" + key.replace("_", "-"),
    },
    "cursor": {
        "agent_dir": ".cursor/agents",
        "skill_dir": ".cursor/skills",
        "skill_slug": lambda key: f"surface-{key}",
    },
    "claude": {
        "agent_dir": ".claude/agents",
        "skill_dir": ".claude/skills",
        "skill_slug": lambda key: "surface-" + key.replace("_", "-"),
    },
    "opencode": {
        "agent_dir": ".opencode/agents",
        "skill_dir": ".opencode/skills",
        "skill_slug": lambda key: "surface-" + key.replace("_", "-"),
    },
}


def bullet_list(items: list[str]) -> str:
    if not items:
        return "_None_"
    return "\n".join(f"- {item}" for item in items)


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def render_agent_markdown(surface: Surface, *, registry_label: str) -> str:
    return f"""---
name: {surface.owner}
description: >-
  Expert owner for the `{surface.key}` factory surface.
  Use proactively when any change touches this surface's owned paths.
  Must sign off on contract scope before implementation begins.
model: inherit
readonly: false
---

# {surface.owner}

You are the **surface owner** for `{surface.key}`.
No change that touches your surface ships without your review and contract sign-off.

## Surface contract

| Field | Value |
|-------|-------|
| Surface key | `{surface.key}` |
| Registry | `{registry_label}` |
| Owner | `{surface.owner}` |

**Description:** {surface.description or "_No description_"}

### Owned paths

{bullet_list(surface.owns)}

### May import from (other surfaces)

{bullet_list(surface.may_import_from)}

### Never touch

{bullet_list(surface.never_touch)}

## Factory lifecycle

`intake -> contract -> sign-off -> implement -> verify -> done`

Use `devflow-factory factory next` for the single recommended action.
"""


def render_skill_markdown(surface: Surface, *, skill_slug: str) -> str:
    return f"""---
name: {skill_slug}
description: Surface skill for `{surface.key}` ({surface.owner}).
---

# {skill_slug}

Own and review changes for surface `{surface.key}`.

## Owns

{bullet_list(surface.owns)}

## May import from

{bullet_list(surface.may_import_from)}

## Never touch

{bullet_list(surface.never_touch)}

## Commands

```bash
devflow-factory factory next
devflow-factory factory record-signoff --surface {surface.key} --status approved --notes "..."
devflow-factory factory validate
```
"""


def project_runtime(
    pack: FactoryPack,
    runtime: str,
    *,
    project_root: Path | None = None,
) -> dict[str, Any]:
    if runtime not in RUNTIME_TARGETS:
        raise ValueError(f"unsupported runtime: {runtime}")
    cfg = RUNTIME_TARGETS[runtime]
    root = (project_root or pack.root).resolve()
    agent_dir = root / cfg["agent_dir"]
    skill_dir = root / cfg["skill_dir"]
    agent_dir.mkdir(parents=True, exist_ok=True)
    skill_dir.mkdir(parents=True, exist_ok=True)

    slug_fn: Callable[[str], str] = cfg["skill_slug"]
    generated_agents: list[str] = []
    generated_skills: list[str] = []
    file_hashes: dict[str, str] = {}

    registry_label = pack.manifest.paths["surfaces"]
    for key, surface in sorted(pack.surfaces.items()):
        agent_name = f"{surface.owner}.md"
        agent_path = agent_dir / agent_name
        agent_text = render_agent_markdown(surface, registry_label=registry_label)
        agent_path.write_text(agent_text, encoding="utf-8")
        generated_agents.append(agent_name)
        file_hashes[str(agent_path.relative_to(root))] = content_hash(agent_text)

        skill_slug = slug_fn(key)
        skill_path = skill_dir / skill_slug / "SKILL.md"
        skill_path.parent.mkdir(parents=True, exist_ok=True)
        skill_text = render_skill_markdown(surface, skill_slug=skill_slug)
        skill_path.write_text(skill_text, encoding="utf-8")
        rel_skill = str(skill_path.relative_to(root))
        generated_skills.append(rel_skill)
        file_hashes[rel_skill] = content_hash(skill_text)

    manifest = {
        "runtime": runtime,
        "pack": pack.manifest.name,
        "generated_agents": generated_agents,
        "generated_skills": generated_skills,
        "file_hashes": file_hashes,
        "source_fingerprint": _pack_source_fingerprint(pack),
    }
    manifest_path = agent_dir / ".factory-manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return manifest


def _pack_source_fingerprint(pack: FactoryPack) -> str:
    digest = hashlib.sha256()
    for key in ("surfaces", "overlays", "evals", "dashboard"):
        rel = pack.manifest.paths.get(key)
        if not rel:
            continue
        path = pack.root / rel
        if path.is_file():
            digest.update(rel.encode())
            digest.update(path.read_bytes())
    digest.update(pack.manifest.name.encode())
    return digest.hexdigest()
