"""Initialize a portable factory pack from the sample-pack template."""

from __future__ import annotations

import re
import shutil
from pathlib import Path

from devflow_factory.factory.io_util import FactoryIOError
from devflow_factory.factory.pack import load_pack
from devflow_factory.factory.projectors import project_all
from devflow_factory.factory.registry import write_registry


def _default_template_root() -> Path:
    here = Path(__file__).resolve()
    candidates = [
        here.parents[3] / "examples" / "sample-pack",
        Path.cwd().resolve() / "examples" / "sample-pack",
        Path.cwd().resolve().parent / "examples" / "sample-pack",
    ]
    for parent in [Path.cwd().resolve(), *Path.cwd().resolve().parents]:
        candidates.append(parent / "examples" / "sample-pack")
    for candidate in candidates:
        if (candidate / "pack.yaml").is_file():
            return candidate
    raise FactoryIOError(
        "sample pack template not found (expected examples/sample-pack/pack.yaml)"
    )


def init_pack(
    target: Path,
    *,
    template: Path | None = None,
    project: bool = True,
    name: str | None = None,
) -> Path:
    target = target.resolve()
    target.mkdir(parents=True, exist_ok=True)
    if (target / "pack.yaml").exists():
        raise FactoryIOError(f"pack already exists at {target / 'pack.yaml'}")

    src = (template or _default_template_root()).resolve()
    for item in src.iterdir():
        if item.name in {
            ".factory",
            ".cursor",
            ".claude",
            ".codex",
            ".opencode",
            "__pycache__",
        }:
            continue
        dest = target / item.name
        if item.is_dir():
            shutil.copytree(item, dest, dirs_exist_ok=True)
        else:
            shutil.copy2(item, dest)

    if name:
        pack_file = target / "pack.yaml"
        text = pack_file.read_text(encoding="utf-8")
        updated = re.sub(r"(?m)^name:\s*.+$", f"name: {name}", text, count=1)
        pack_file.write_text(updated, encoding="utf-8")

    (target / ".factory").mkdir(exist_ok=True)
    pack = load_pack(target)
    write_registry(pack)
    if project:
        project_all(pack, project_root=target)
    return target
