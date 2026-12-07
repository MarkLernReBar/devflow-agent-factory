#!/usr/bin/env python3
"""Offline end-to-end demo for devflow-agent-factory.

Demonstrates:
1. Compiling one portable pack.yaml + surfaces.yaml into Cursor (.cursor/),
   Claude Code (.claude/), Codex (.codex/), and OpenCode (.opencode/) trees
   with SHA-256 .factory-manifest.json freshness verification and drift detection.
2. Driving the deterministic intake -> contract -> sign-off -> implement ->
   verify -> done lifecycle with surface owner sign-off enforcement.
3. Classifying tasks across nano, small, medium, and large tiers, verifying
   multi-provider YAML remapping, and exercising ModelRouterMiddleware primary
   failure fallback with CostLatencyEvent and CostBudget accounting offline.
"""

from __future__ import annotations

import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from devflow_factory import (
    CostBudget,
    FactoryEngine,
    ModelRouterMiddleware,
    RulesTaskClassifier,
    RuntimeContext,
    build_tiered_subagent,
    check_freshness,
    check_registry,
    clear_recorded_events,
    init_pack,
    load_pack,
    load_routing_policy,
    project_all,
    recorded_events,
    verify_config_remap,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


@dataclass
class _DemoRuntime:
    context: RuntimeContext


@dataclass
class _DemoMessage:
    content: str
    usage_metadata: dict[str, int] | None = None


@dataclass
class _DemoResponse:
    result: list[_DemoMessage]


@dataclass
class _DemoRequest:
    messages: list[_DemoMessage]
    model: Any = None
    runtime: _DemoRuntime | None = None

    def override(self, **kwargs: Any) -> _DemoRequest:
        return _DemoRequest(
            messages=self.messages,
            model=kwargs.get("model", self.model),
            runtime=self.runtime,
        )


def run_demo() -> None:
    print("=== 1. PACK PROJECTION AND FRESHNESS GATE ===")
    with tempfile.TemporaryDirectory(prefix="devflow-factory-demo-") as tmp:
        pack_root = Path(tmp) / "acme_service"
        init_pack(
            pack_root,
            template=REPO_ROOT / "examples" / "sample-pack",
            name="acme_service",
            project=False,
        )
        pack = load_pack(pack_root)
        projected = project_all(pack, project_root=pack_root)
        for runtime, manifest in projected.items():
            print(
                f"  projected .{runtime}/: {len(manifest['generated_agents'])} agents, "
                f"{len(manifest['generated_skills'])} skills "
                f"(manifest=.{runtime}/agents/.factory-manifest.json)"
            )

        fresh = check_freshness(pack, project_root=pack_root)
        reg = check_registry(pack)
        assert fresh["ok"] is True
        assert reg["ok"] is True
        print(
            f"  freshness check: ok={fresh['ok']} (4/4 runtimes verified), "
            f"registry ok={reg['ok']}"
        )

        # Hand-edit one generated Cursor agent file and prove CI catches drift.
        drifted_file = pack_root / ".cursor" / "agents" / "app-core-agent.md"
        drifted_file.write_text(
            drifted_file.read_text(encoding="utf-8") + "\n# manual edit\n",
            encoding="utf-8",
        )
        stale = check_freshness(pack, project_root=pack_root)
        assert stale["ok"] is False
        print(f"  after hand-editing .cursor/agents/app-core-agent.md: ok={stale['ok']}")
        for err in stale["errors"]:
            print(f"    drift detected: {err}")

        print("\n=== 2. DETERMINISTIC LIFECYCLE (INTAKE -> DONE) ===")
        engine = FactoryEngine(pack)
        item = engine.queue_enqueue(
            title="Add rate-limit middleware", surface="app_core", front=True
        )
        print(f"  queued: {item['id']} -> next phase={engine.next_action()['phase']}")
        engine.contract_new(
            title="Add rate-limit middleware",
            surfaces=["app_core", "docs"],
            queue_item_id=item["id"],
        )
        print(f"  contract created -> phase={engine.next_action()['phase']}")
        blocked_validation = engine.validate()
        print(
            f"  premature validate -> ok={blocked_validation['ok']} "
            f"({len(blocked_validation['errors'])} pending sign-offs)"
        )
        for surface in ("app_core", "docs"):
            engine.record_signoff(
                surface=surface,
                status="approved",
                notes=f"reviewed owned paths for {surface}",
            )
        print(f"  all sign-offs recorded -> phase={engine.next_action()['phase']}")
        passed = engine.validate()
        assert passed["ok"] is True
        done = engine.done()
        print(
            f"  validate ok={passed['ok']} -> done={done['ok']} "
            f"-> next phase={done['next']['phase']}"
        )

    print("\n=== 3. TIERED ROUTING AND OFFLINE FALLBACK RESOLUTION ===")
    policy = load_routing_policy(
        models_path=REPO_ROOT / "config" / "models.yaml",
        routing_path=REPO_ROOT / "config" / "routing.yaml",
    )
    classifier = RulesTaskClassifier()
    tasks = [
        "status update please",
        "Make a scoped edit to rename function foo",
        "Implement the multi-file feature and PR review against AC",
        "Design the architecture for a cross-surface migration with blast radius",
    ]
    for task in tasks:
        tier = classifier.classify_text(task)
        route = policy.resolve(tier)
        print(
            f"  [{tier:6s}] primary={route.primary:28s} "
            f"fallbacks={list(route.fallbacks)}"
        )

    remap = verify_config_remap(models_path=REPO_ROOT / "config" / "models.yaml")
    assert remap.ok is True
    print(
        f"  config-only remap proof: tier={remap.tier} "
        f"distinct_providers={remap.distinct_providers} ok={remap.ok}"
    )

    formatter = build_tiered_subagent(
        name="formatter",
        description="Normalize docs tables",
        system_prompt="Format tables cleanly.",
        policy=policy,
    )
    implementer = build_tiered_subagent(
        name="implementer",
        description="Write cross-surface implementation",
        system_prompt="Follow contract boundaries.",
        policy=policy,
    )
    print(
        f"  subagent tiers: formatter={formatter['model']} (nano), "
        f"implementer={implementer['model']} (large)"
    )

    clear_recorded_events()
    ctx = RuntimeContext(
        org_id="acme",
        project_root=str(REPO_ROOT),
        cost_budget=CostBudget(max_usd=0.50),
    )
    middleware = ModelRouterMiddleware(
        policy=policy,
        model_loader=lambda spec: spec,
    )
    call_count = 0

    def simulated_provider(req: _DemoRequest) -> _DemoResponse:
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            raise TimeoutError("HTTP 429 rate limit on primary provider")
        return _DemoResponse(
            result=[
                _DemoMessage(
                    content="Fallback response succeeded.",
                    usage_metadata={"input_tokens": 4000, "output_tokens": 1000},
                )
            ]
        )

    req = _DemoRequest(
        messages=[
            _DemoMessage("Implement the multi-file feature and PR review against AC")
        ],
        runtime=_DemoRuntime(context=ctx),
    )
    resp = middleware.wrap_model_call(req, simulated_provider)
    events = recorded_events()
    assert len(events) == 2 and events[0].success is False and events[1].success is True
    print(
        f"  fallback recovery: primary={events[0].provider_model} (failed: {events[0].error}) "
        f"-> fallback={events[1].provider_model} (ok, est_cost=${events[1].estimated_cost_usd:.6f})"
    )
    print(
        f"  budget updated: spent=${ctx.cost_budget.spent_usd:.6f}, "
        f"remaining=${ctx.cost_budget.remaining():.6f}, reply={resp.result[0].content!r}"
    )
    print(
        "\nPASS: projection freshness, drift detection, lifecycle, "
        "and tiered fallback verified offline."
    )


if __name__ == "__main__":
    run_demo()
