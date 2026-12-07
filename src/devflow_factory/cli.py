"""Unified CLI entry point for devflow-factory."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from devflow_factory.factory.cli import build_factory_parser, dispatch_factory
from devflow_factory.router import (
    ClassificationSignals,
    RulesTaskClassifier,
    load_routing_policy,
    verify_providers,
)


def _cmd_route(args: argparse.Namespace) -> int:
    policy = load_routing_policy(
        models_path=args.models,
        routing_path=args.routing,
    )
    classifier = RulesTaskClassifier()
    tier = classifier.classify(
        ClassificationSignals(
            text=args.task,
            file_count=args.files,
            loc_hint=args.loc,
            risk=args.risk,
        )
    )
    route = policy.resolve(tier)
    payload = {
        "task": args.task,
        "tier": tier,
        "primary": route.primary,
        "fallbacks": list(route.fallbacks),
    }
    if args.json:
        print(json.dumps(payload, indent=2, sort_keys=True))
    else:
        print(f"tier={tier} primary={route.primary} fallbacks={list(route.fallbacks)}")
    return 0


def _cmd_providers_verify(args: argparse.Namespace) -> int:
    report = verify_providers(
        task=args.task,
        models_path=args.models,
        live=args.live,
    )
    if args.json:
        print(json.dumps(report.to_dict(), indent=2, sort_keys=True))
    else:
        print(
            f"remap ok={report.remap.ok} tier={report.remap.tier} "
            f"providers={report.remap.distinct_providers}"
        )
        print(f"live skipped={report.live.skipped} detail={report.live.detail}")
    return 0 if report.ok else 1


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="devflow-factory",
        description=(
            "Portable coding-agent pack compiler, lifecycle engine, "
            "and tiered model router."
        ),
    )
    sub = parser.add_subparsers(dest="command")
    build_factory_parser(sub)

    p_route = sub.add_parser(
        "route",
        help="Classify a task and print the resolved tier and provider:model chain",
    )
    p_route.add_argument("task", help="Task description to classify")
    p_route.add_argument("--files", type=int, default=None)
    p_route.add_argument("--loc", type=int, default=None)
    p_route.add_argument("--risk", choices=["low", "medium", "high"], default=None)
    p_route.add_argument("--models", type=Path, default=None)
    p_route.add_argument("--routing", type=Path, default=None)
    p_route.add_argument("--json", action="store_true")

    p_prov = sub.add_parser("providers", help="Provider routing verification commands")
    psp = p_prov.add_subparsers(dest="providers_command")
    p_pv = psp.add_parser("verify", help="Verify multi-provider YAML remapping")
    p_pv.add_argument(
        "--task",
        default="Implement the multi-file feature and PR review against AC",
    )
    p_pv.add_argument("--models", type=Path, default=None)
    p_pv.add_argument("--live", action="store_true")
    p_pv.add_argument("--json", action="store_true")

    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.command == "factory":
        return dispatch_factory(args)
    if args.command == "route":
        try:
            return _cmd_route(args)
        except (FileNotFoundError, ValueError, KeyError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
    if args.command == "providers" and args.providers_command == "verify":
        return _cmd_providers_verify(args)

    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
