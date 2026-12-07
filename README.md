# devflow-agent-factory

**Multi-IDE agent instructions drift out of sync across Cursor, Claude Code, Codex, and OpenCode while hardcoded model calls couple every workflow to one vendor and one price tier.**
`devflow-agent-factory` compiles one portable `pack.yaml` and `surfaces.yaml` into byte-hashed IDE agent trees with `.factory-manifest.json` CI freshness checks, drives a deterministic six-stage sign-off lifecycle, and routes model calls across `nano`, `small`, `medium`, and `large` tiers from YAML on Python 3.11+ with `pyyaml` as the sole runtime dependency.

[![CI](https://github.com/MarkLernReBar/devflow-agent-factory/actions/workflows/ci.yml/badge.svg)](https://github.com/MarkLernReBar/devflow-agent-factory/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)
![38 tests passing](https://img.shields.io/badge/tests-38%20passing-brightgreen.svg)
![pyyaml only](https://img.shields.io/badge/dependencies-pyyaml%20only-blue.svg)
[![MIT License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

## Why standard approaches break

Teams using more than one coding assistant copy agent prompts into `.cursor/`, `.claude/`, `.codex/`, and `.opencode/` by hand. Within a week, one file edits ahead of the others, ownership boundaries blur, and every trivial status task still hits the most expensive frontier model.

| Failure mode | What naive setups do | What devflow-agent-factory guarantees mechanically |
| --- | --- | --- |
| Drifting IDE agent configs | Hand-maintain separate Markdown prompt files across Cursor, Claude Code, Codex, and OpenCode until they contradict one another. | `project_all` compiles one `pack.yaml` and `surfaces.yaml` into all four IDE trees and writes SHA-256 hashes into `.factory-manifest.json`. `check_freshness` fails CI on any hand-edited or missing file. |
| Unchecked ownership boundaries | Mention module ownership in prose and rely on reviewers to notice unauthorized cross-directory changes. | Every entry in `surfaces.yaml` declares `owner`, `owns`, `may_import_from`, and `never_touch`. `load_pack` validates the import graph and `FactoryEngine.validate` blocks completion until every impacted owner records an `approved` or `waived` sign-off with notes. |
| One-tier vendor lock-in | Hardcode a single model identifier in application code, paying frontier rates for formatting and status tasks. | `RulesTaskClassifier` maps prompts, file counts, LOC hints, and risk flags into `nano`, `small`, `medium`, or `large`. `RoutingPolicy` resolves `provider:model` primary and fallback chains from `config/models.yaml` and `config/routing.yaml` with zero code changes. |
| Silent provider outages and blind spend | Crash on the first primary timeout or retry without recording what ran and what it cost. | `ModelRouterMiddleware` walks the configured fallback chain lazily across OpenAI, Anthropic, Google, and Ollama, emits a `CostLatencyEvent` for every attempt, and updates `RuntimeContext.cost_budget`. |

## Verify in 30 seconds

Install the package with dev tools, run all 38 offline tests, and run the offline demo with zero API keys:

```sh
python -m pip install -e ".[dev]"
PYTHONPATH=src python3 -m pytest -q
PYTHONPATH=src python3 examples/demo.py
```

Or install with optional LangChain and Deep Agents runtime integration:

```sh
python -m pip install -e ".[langchain]"
```

`examples/demo.py` initializes a temporary pack, projects `.cursor/`, `.claude/`, `.codex/`, and `.opencode/` trees, verifies `.factory-manifest.json` freshness, hand-edits a generated Cursor agent to prove drift detection fails, walks a contract from `intake` to `done`, verifies multi-provider config remapping, and exercises primary-to-fallback recovery with cost accounting. Captured output:

```text
=== 1. PACK PROJECTION AND FRESHNESS GATE ===
  projected .cursor/: 3 agents, 3 skills (manifest=.cursor/agents/.factory-manifest.json)
  projected .claude/: 3 agents, 3 skills (manifest=.claude/agents/.factory-manifest.json)
  projected .codex/: 3 agents, 3 skills (manifest=.codex/agents/.factory-manifest.json)
  projected .opencode/: 3 agents, 3 skills (manifest=.opencode/agents/.factory-manifest.json)
  freshness check: ok=True (4/4 runtimes verified), registry ok=True
  after hand-editing .cursor/agents/app-core-agent.md: ok=False
    drift detected: cursor: drifted file .cursor/agents/app-core-agent.md

=== 2. DETERMINISTIC LIFECYCLE (INTAKE -> DONE) ===
  queued: q-1-1796648859 -> next phase=intake
  contract created -> phase=sign-off
  premature validate -> ok=False (2 pending sign-offs)
  all sign-offs recorded -> phase=verify
  validate ok=True -> done=True -> next phase=intake

=== 3. TIERED ROUTING AND OFFLINE FALLBACK RESOLUTION ===
  [nano  ] primary=openai:gpt-5-mini            fallbacks=['google_genai:gemini-3.5-flash', 'anthropic:claude-haiku-4-5']
  [small ] primary=anthropic:claude-haiku-4-5   fallbacks=['openai:gpt-5-mini', 'google_genai:gemini-3.5-flash']
  [medium] primary=anthropic:claude-sonnet-4-6  fallbacks=['openai:gpt-5.5', 'google_genai:gemini-3.5-flash']
  [large ] primary=anthropic:claude-opus-4-6    fallbacks=['openai:gpt-5.5', 'anthropic:claude-sonnet-4-6']
  config-only remap proof: tier=medium distinct_providers=['anthropic', 'openai'] ok=True
  subagent tiers: formatter=openai:gpt-5-mini (nano), implementer=anthropic:claude-opus-4-6 (large)
  fallback recovery: primary=anthropic:claude-sonnet-4-6 (failed: HTTP 429 rate limit on primary provider) -> fallback=openai:gpt-5.5 (ok, est_cost=$0.020000)
  budget updated: spent=$0.020000, remaining=$0.480000, reply='Fallback response succeeded.'

PASS: projection freshness, drift detection, lifecycle, and tiered fallback verified offline.
```

## Architecture and core mechanics

`devflow-agent-factory` separates static repository governance (`devflow_factory.factory`), config-driven model routing (`devflow_factory.router`), and optional Deep Agents runtime assembly (`devflow_factory.core`).

```mermaid
flowchart LR
  PACK["pack.yaml + surfaces.yaml"] --> LOAD["load_pack + graph check"]
  LOAD --> PROJ["IDE projectors"]
  PROJ --> CUR[".cursor/ + manifest"]
  PROJ --> CLA[".claude/ + manifest"]
  PROJ --> CDX[".codex/ + manifest"]
  PROJ --> OPC[".opencode/ + manifest"]
  LOAD --> LIFE["FactoryEngine lifecycle"]
  CFG["models.yaml + routing.yaml"] --> POL["RoutingPolicy"]
  TASK["Task prompt + signals"] --> CLF["RulesTaskClassifier"]
  CLF --> MW["ModelRouterMiddleware"]
  POL --> MW
  MW --> OBS["CostLatencyEvent + CostBudget"]
```

### 1. Portable pack schema and IDE projectors (`devflow_factory.factory`)

A repository declares its pack once in `pack.yaml` and `surfaces.yaml`. Each entry in `surfaces.yaml` specifies `owner`, `owns`, `may_import_from`, and `never_touch`. `load_pack` validates `schema_version`, required artifact paths, supported runtimes, and the `may_import_from` reference graph before anything runs.

`project_all` renders deterministic agent prompts and `SKILL.md` files for `.cursor/`, `.claude/`, `.codex/`, and `.opencode/`, then writes `.factory-manifest.json` inside each runtime's `agents/` directory with the pack source fingerprint and per-file SHA-256 hashes. Running `devflow-factory factory project --check` in CI exits `1` whenever a source YAML changes without re-projection or a generated file is edited by hand.

### 2. Deterministic six-stage lifecycle (`FactoryEngine`)

`FactoryEngine` tracks work through six ordered stages in `.factory/state.yaml` and `.factory/contract.yaml`:

```text
intake -> contract -> sign-off -> implement -> verify -> done
```

Calling `next_action()` computes the single next step from disk state. `validate()` verifies that every impacted owner recorded `approved` or `waived` with non-empty review notes, and `done()` refuses to close a contract until validation passes.

### 3. Tiered multi-provider model router (`devflow_factory.router`)

`RulesTaskClassifier` scores prompt text, `file_count`, `loc_hint`, and `risk` (with an optional custom callable hook) into four tiers:

| Tier | Typical tasks | Default primary in `config/routing.yaml` |
| --- | --- | --- |
| `nano` | Status checks, formatting, deduplication, labeling | `openai:gpt-5-mini` |
| `small` | Single-file edits, checklists, documentation updates | `anthropic:claude-haiku-4-5` |
| `medium` | Multi-file features, pull-request reviews, integrations | `anthropic:claude-sonnet-4-6` |
| `large` | Architecture changes, cross-directory migrations, high-risk fixes | `anthropic:claude-opus-4-6` |

`ModelRouterMiddleware` implements `wrap_model_call` and `awrap_model_call`. It resolves the primary and fallback `provider:model` chain lazily on each call, retries fallbacks when a primary raises, emits a `CostLatencyEvent` per attempt, and adds estimated spend to `RuntimeContext.cost_budget`. `build_tiered_subagent` pins each subagent role (`formatter`, `reviewer`, `coordinator`, `implementer`) to its own tier from `config/routing.yaml`.

### 4. Provider-agnostic Deep Agents wrapper and tool containment (`devflow_factory.core`)

When installed with the `[langchain]` extra, `create_harness_agent` and `create_routed_harness_agent` wrap Deep Agents `create_deep_agent` with workspace-rooted filesystem defaults, write-tool human-in-the-loop interrupts (`write_file`, `edit_file`), `RuntimeContext` propagation, and late `ToolExclusionMiddleware`. Because Deep Agents treats `tools=` as additive, `ToolExclusionMiddleware` strips blocked tools such as `ARTIFACT_ONLY_EXCLUDED_TOOLS` from model requests after built-in tool registration.

## CLI commands

Run the unified `devflow-factory` CLI from any pack directory or pass `--pack PATH`:

| Command | What it does |
| --- | --- |
| `devflow-factory factory init TARGET --name NAME` | Copy the starter pack, write `.factory/registry.json`, and project all four IDE trees. |
| `devflow-factory factory project --pack PATH` | Generate `.cursor/`, `.claude/`, `.codex/`, and `.opencode/` trees plus manifests. |
| `devflow-factory factory project --pack PATH --check` | Verify every generated file hash and pack source fingerprint for CI. |
| `devflow-factory factory registry --pack PATH --write --check` | Write and verify `.factory/registry.json`. |
| `devflow-factory factory next --pack PATH` | Print the single next lifecycle action. |
| `devflow-factory factory contract-new --title T --surfaces a,b` | Open a contract with pending owner sign-offs. |
| `devflow-factory factory record-signoff --surface S --status approved --notes N` | Record an owner sign-off verdict. |
| `devflow-factory factory validate --pack PATH` | Verify all sign-offs and surface definitions. |
| `devflow-factory factory done --pack PATH` | Close a validated contract and advance the queue. |
| `devflow-factory route "TASK"` | Classify a task and print the resolved tier, primary model, and fallbacks. |
| `devflow-factory providers verify` | Prove the same task resolves to at least two providers by swapping YAML alone. |

## Python API example

```python
from pathlib import Path
from devflow_factory import (
    RulesTaskClassifier,
    check_freshness,
    load_pack,
    load_routing_policy,
    project_all,
)

# 1. Load a pack, project IDE trees, and verify freshness.
pack = load_pack(Path("examples/sample-pack"))
project_all(pack, project_root=Path("/tmp/demo-repo"))
assert check_freshness(pack, project_root=Path("/tmp/demo-repo"))["ok"] is True

# 2. Classify a task and resolve primary + fallback provider:model chains.
policy = load_routing_policy()
tier = RulesTaskClassifier().classify_text(
    "Design the architecture for a cross-surface migration with blast radius"
)
route = policy.resolve(tier)
print(tier, route.primary, route.fallbacks)
```

## Project layout

```text
config/
  models.yaml                 provider:model catalog and USD per 1M token rates
  routing.yaml                tier routes, fallbacks, and subagent role tiers
examples/
  demo.py                     offline projection, drift, lifecycle, and fallback demo
  sample-pack/                clean starter pack.yaml, surfaces.yaml, evals, dashboard
src/devflow_factory/
  cli.py                      unified CLI (factory, route, providers verify)
  factory/                    pack loader, schema validator, lifecycle, registry, IDE projectors
  router/                     rules classifier, YAML policy, ModelRouterMiddleware, verifier
  core/                       RuntimeContext, CostBudget, CostLatencyEvent, ToolExclusionMiddleware
tests/                        38 offline unit tests across factory, router, core, and CLI
```

## Development

```sh
ruff check src tests examples
mypy src --ignore-missing-imports
PYTHONPATH=src python3 -m pytest -v
PYTHONPATH=src python3 examples/demo.py
```

## License

MIT License. Copyright (c) 2026 Mark Lerner. See [`LICENSE`](LICENSE).

<!-- PORTFOLIO_STACK_START -->
## Part of the Proof-Carrying Agents stack

This repository belongs to **Layer 5. Agentic software governance, release gates, and CI security** in Mark Lerner's open-source [Proof-Carrying Agents portfolio](https://github.com/MarkLernReBar). Every repository replaces prompt guesswork with a mechanical check you can verify offline.

| Repository | Mechanical guarantee |
| --- | --- |
| [phactory](https://github.com/MarkLernReBar/phactory) | Git-native agent ownership compiler, SHA-256 review packets, exact-head merge-queue finalizer, and behavioral-claims conflict guard |
| [jsx-ui-contract-guard](https://github.com/MarkLernReBar/jsx-ui-contract-guard) | Zero-browser TypeScript AST CI gate banning inert React buttons, raw visual tokens, and design-system drift with downward-only ratchets |
| [deliverable-release-gate](https://github.com/MarkLernReBar/deliverable-release-gate) | Fail-closed release harness proving HTML-to-workbook metric parity, citation completeness, SHA-256 sealing, and formula-safe XLSX export |
| [arch-check](https://github.com/MarkLernReBar/arch-check) | Executable AST tier boundaries, singular-authority owner gates, claim-verified YAML docs, and silent-exception baselines |
| [proof-closure-pin](https://github.com/MarkLernReBar/proof-closure-pin) | Stdlib AST import-closure test caching and adversarial PR eval-tamper pinning |
| [pg-rls-shield](https://github.com/MarkLernReBar/pg-rls-shield) | PostgreSQL RLS SQL tripwire, 6 AST multi-DB/migration gates, tri-state Supavisor manager, and DDL auto-RLS event triggers |
| **devflow-agent-factory** (this repo) | Multi-IDE agent pack projector (Cursor, Claude, Codex, OpenCode) and YAML model router |

Explore all 6 layers and the complete 50-repository architecture map on the [MarkLernReBar profile](https://github.com/MarkLernReBar).
<!-- PORTFOLIO_STACK_END -->
