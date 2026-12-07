"""Factory CLI handlers for `devflow-factory factory ...`."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Sequence

from devflow_factory.factory.init_pack import init_pack
from devflow_factory.factory.io_util import FactoryIOError
from devflow_factory.factory.lifecycle import FactoryEngine
from devflow_factory.factory.pack import load_pack
from devflow_factory.factory.projectors import project_all
from devflow_factory.factory.projectors.freshness import check_freshness
from devflow_factory.factory.registry import check_registry, write_registry


def _print_json(data: Any) -> None:
    print(json.dumps(data, indent=2, sort_keys=True))


def _print_next(action: dict[str, Any]) -> None:
    print("NEXT RIGHT ACTION")
    print()
    print(action.get("summary") or action.get("action"))
    print(f"Phase:   {action.get('phase')}")
    print(f"Action:  {action.get('action')}")
    print(f"Agent:   {action.get('agent')}")
    if action.get("hint"):
        print(f"Hint:    {action['hint']}")


def build_factory_parser(
    subparsers: argparse._SubParsersAction[Any],
) -> argparse._SubParsersAction[Any]:
    factory = subparsers.add_parser(
        "factory",
        help="Portable factory pack lifecycle, registry, and IDE projectors",
    )
    factory.set_defaults(factory_handler=_factory_help)
    fsp = factory.add_subparsers(dest="factory_command")

    p_next = fsp.add_parser("next", help="Print the single recommended next action")
    p_next.add_argument(
        "--pack", type=Path, default=None, help="Pack root (default: discover)"
    )
    p_next.add_argument("--json", action="store_true")
    p_next.set_defaults(factory_handler=cmd_next)

    p_sync = fsp.add_parser("sync", help="Refresh factory state from contract")
    p_sync.add_argument("--pack", type=Path, default=None)
    p_sync.add_argument("--json", action="store_true")
    p_sync.set_defaults(factory_handler=cmd_sync)

    p_cn = fsp.add_parser(
        "contract-new", help="Write a new contract with pending sign-offs"
    )
    p_cn.add_argument("--title", required=True)
    p_cn.add_argument("--surfaces", required=True, help="Comma-separated surface keys")
    p_cn.add_argument("--owner", default="coordinator-agent")
    p_cn.add_argument("--risk", default="low")
    p_cn.add_argument("--notes", default="")
    p_cn.add_argument("--queue-item-id", default=None)
    p_cn.add_argument("--pack", type=Path, default=None)
    p_cn.add_argument("--json", action="store_true")
    p_cn.set_defaults(factory_handler=cmd_contract_new)

    p_rs = fsp.add_parser("record-signoff", help="Record a surface owner verdict")
    p_rs.add_argument("--surface", required=True)
    p_rs.add_argument(
        "--status",
        required=True,
        choices=["approved", "waived", "rejected", "pending"],
    )
    p_rs.add_argument("--notes", default="")
    p_rs.add_argument("--agent", default=None)
    p_rs.add_argument("--pack", type=Path, default=None)
    p_rs.add_argument("--json", action="store_true")
    p_rs.set_defaults(factory_handler=cmd_record_signoff)

    p_val = fsp.add_parser("validate", help="Validate contract sign-offs")
    p_val.add_argument("--pack", type=Path, default=None)
    p_val.add_argument("--json", action="store_true")
    p_val.set_defaults(factory_handler=cmd_validate)

    p_done = fsp.add_parser("done", help="Mark contract done after validation")
    p_done.add_argument("--pack", type=Path, default=None)
    p_done.add_argument("--json", action="store_true")
    p_done.set_defaults(factory_handler=cmd_done)

    p_queue = fsp.add_parser("queue", help="Enqueue or bump work")
    qsp = p_queue.add_subparsers(dest="queue_command")
    p_ql = qsp.add_parser("list", help="List queue")
    p_ql.add_argument("--pack", type=Path, default=None)
    p_ql.add_argument("--json", action="store_true")
    p_ql.set_defaults(factory_handler=cmd_queue_list)
    p_qe = qsp.add_parser("enqueue", help="Enqueue work")
    p_qe.add_argument("--title", required=True)
    p_qe.add_argument("--surface", required=True)
    p_qe.add_argument("--agent", default=None)
    p_qe.add_argument("--front", action="store_true")
    p_qe.add_argument("--id", dest="item_id", default=None)
    p_qe.add_argument("--pack", type=Path, default=None)
    p_qe.add_argument("--json", action="store_true")
    p_qe.set_defaults(factory_handler=cmd_queue_enqueue)
    p_qb = qsp.add_parser("bump", help="Move queue item to front")
    p_qb.add_argument("--id", required=True, dest="item_id")
    p_qb.add_argument("--pack", type=Path, default=None)
    p_qb.add_argument("--json", action="store_true")
    p_qb.set_defaults(factory_handler=cmd_queue_bump)
    p_queue.set_defaults(factory_handler=cmd_queue_list)

    p_reg = fsp.add_parser("registry", help="Write or check machine registry")
    p_reg.add_argument("--pack", type=Path, default=None)
    p_reg.add_argument("--check", action="store_true")
    p_reg.add_argument("--write", action="store_true")
    p_reg.add_argument("--json", action="store_true")
    p_reg.set_defaults(factory_handler=cmd_registry)

    p_proj = fsp.add_parser("project", help="Project agents and skills to IDE runtimes")
    p_proj.add_argument("--pack", type=Path, default=None)
    p_proj.add_argument("--check", action="store_true", help="Freshness check only")
    p_proj.add_argument(
        "--root", type=Path, default=None, help="Project root for generated trees"
    )
    p_proj.add_argument("--json", action="store_true")
    p_proj.set_defaults(factory_handler=cmd_project)

    p_init = fsp.add_parser(
        "init", help="Initialize a portable pack from the sample-pack template"
    )
    p_init.add_argument("target", type=Path, nargs="?", default=Path("."))
    p_init.add_argument("--name", default=None)
    p_init.add_argument("--no-project", action="store_true")
    p_init.add_argument("--json", action="store_true")
    p_init.set_defaults(factory_handler=cmd_init)
    return fsp


def _engine(pack_path: Path | None) -> FactoryEngine:
    pack = load_pack(pack_path) if pack_path else load_pack()
    return FactoryEngine(pack)


def _factory_help(_args: argparse.Namespace) -> int:
    print(
        "Usage: devflow-factory factory {next,contract-new,record-signoff,validate,done,"
        "queue,registry,project,init,sync} ..."
    )
    return 0


def cmd_next(args: argparse.Namespace) -> int:
    engine = _engine(args.pack)
    action = engine.next_action()
    if args.json:
        _print_json(action)
    else:
        _print_next(action)
    return 0


def cmd_sync(args: argparse.Namespace) -> int:
    state = _engine(args.pack).sync()
    if args.json:
        _print_json(state)
    else:
        print(
            f"Synced. phase={state.get('phase')} queue={len(state.get('queue') or [])}"
        )
    return 0


def cmd_contract_new(args: argparse.Namespace) -> int:
    surfaces = [s.strip() for s in args.surfaces.split(",") if s.strip()]
    contract = _engine(args.pack).contract_new(
        title=args.title,
        surfaces=surfaces,
        owner=args.owner,
        risk=args.risk,
        notes=args.notes,
        queue_item_id=args.queue_item_id,
    )
    if args.json:
        _print_json(contract)
    else:
        print(f"Contract created: {contract['task']}")
        print(f"Surfaces: {', '.join(contract['surfaces'])}")
        print("Next: collect sign-offs via devflow-factory factory record-signoff")
    return 0


def cmd_record_signoff(args: argparse.Namespace) -> int:
    contract = _engine(args.pack).record_signoff(
        surface=args.surface,
        status=args.status,
        notes=args.notes,
        agent=args.agent,
    )
    if args.json:
        _print_json(contract)
    else:
        print(f"Recorded {args.status} for {args.surface}")
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    result = _engine(args.pack).validate()
    if args.json:
        _print_json(result)
    else:
        if result["ok"]:
            print("Validation passed")
        else:
            print("Validation failed:")
            for err in result["errors"]:
                print(f"  - {err}")
    return 0 if result["ok"] else 1


def cmd_done(args: argparse.Namespace) -> int:
    result = _engine(args.pack).done()
    if args.json:
        _print_json(result)
    else:
        print(f"Done: {result['task']}")
        print()
        _print_next(result["next"])
    return 0


def cmd_queue_list(args: argparse.Namespace) -> int:
    items = _engine(args.pack).queue_list()
    if args.json:
        _print_json(items)
    else:
        if not items:
            print("(queue empty)")
        for item in items:
            print(f"- {item.get('id')}: {item.get('title')} [{item.get('surface')}]")
    return 0


def cmd_queue_enqueue(args: argparse.Namespace) -> int:
    item = _engine(args.pack).queue_enqueue(
        title=args.title,
        surface=args.surface,
        agent=args.agent,
        front=args.front,
        item_id=args.item_id,
    )
    if args.json:
        _print_json(item)
    else:
        print(f"Enqueued {item['id']}: {item['title']}")
    return 0


def cmd_queue_bump(args: argparse.Namespace) -> int:
    item = _engine(args.pack).queue_bump(args.item_id)
    if args.json:
        _print_json(item)
    else:
        print(f"Bumped {item['id']} to front")
    return 0


def cmd_registry(args: argparse.Namespace) -> int:
    pack = load_pack(args.pack) if args.pack else load_pack()
    if args.check and not args.write:
        result = check_registry(pack)
        if args.json:
            _print_json({"ok": result["ok"], "errors": result["errors"]})
        else:
            if result["ok"]:
                print("Registry OK")
            else:
                print("Registry check failed:")
                for err in result["errors"]:
                    print(f"  - {err}")
        return 0 if result["ok"] else 1
    registry = write_registry(pack)
    if args.check:
        result = check_registry(pack)
        if not result["ok"]:
            if args.json:
                _print_json(result)
            else:
                print("Wrote registry but check failed:")
                for err in result["errors"]:
                    print(f"  - {err}")
            return 1
    if args.json:
        _print_json(registry)
    else:
        print(f"Wrote registry -> {pack.path('registry')}")
    return 0


def cmd_project(args: argparse.Namespace) -> int:
    pack = load_pack(args.pack) if args.pack else load_pack()
    root = args.root or pack.root
    if args.check:
        result = check_freshness(pack, project_root=root)
        if args.json:
            _print_json(result)
        else:
            if result["ok"]:
                print("Generated trees are fresh")
            else:
                print("Freshness check failed:")
                for err in result["errors"]:
                    print(f"  - {err}")
        return 0 if result["ok"] else 1
    results = project_all(pack, project_root=root)
    write_registry(pack)
    if args.json:
        _print_json(results)
    else:
        for runtime, manifest in results.items():
            print(
                f"{runtime}: {len(manifest['generated_agents'])} agents, "
                f"{len(manifest['generated_skills'])} skills"
            )
    return 0


def cmd_init(args: argparse.Namespace) -> int:
    target = init_pack(args.target, name=args.name, project=not args.no_project)
    if args.json:
        _print_json({"ok": True, "path": str(target)})
    else:
        print(f"Initialized portable factory pack at {target}")
    return 0


def dispatch_factory(args: argparse.Namespace) -> int:
    handler = getattr(args, "factory_handler", None)
    if handler is None:
        return _factory_help(args)
    try:
        return int(handler(args))
    except (FactoryIOError, FileNotFoundError, PermissionError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="devflow-factory")
    sub = parser.add_subparsers(dest="command")
    build_factory_parser(sub)
    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.command != "factory":
        parser.print_help()
        return 2
    return dispatch_factory(args)
