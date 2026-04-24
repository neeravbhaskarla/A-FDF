# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

---

## 1. What this is

An **autonomous AI-driven SDLC delivery framework**. Engineers submit a task (bug fix, feature,
refactor, dependency bump, Maven CVE remediation); specialist agents write code, run validation,
and deliver a PR or a local folder. This repo is the **v1 backend**. There is no production
frontend in-tree (the `portal/` directory referenced by `scripts/dev.sh` is not checked in).

The design fuses three influences (see `Plan.md`, `reading_materials/OpenHandsRepo.md`,
`assets/final_arch_image.png`):

- **OpenDevin / OpenHands** — append-only event stream + typed actions/observations + sandboxed runtime
- **Stripe Minions** — blueprints alternating LLM steps with deterministic gates; 3-tier validation
- **Enterprise coding agent patterns** — code intelligence + pluggable MCP tools

**The repo is implemented**, not in design phase. The scaffolding described in §3 below exists;
the §7 limitations list is what remains stubbed.

---

## 2. Common commands

All commands are run from the repo root (`/Users/neeravbhaskarla/AI Research/Enterprise Agentic project`).

### Install

```bash
pip install -r requirements.txt           # runtime deps
pip install -e ".[dev]"                   # ruff, mypy, pytest, pytest-asyncio
```

There is no pinned Python version enforced; `pyproject.toml` requires `>=3.11`.

### Run the gateway

```bash
uvicorn gateway.app:app --reload --port 8000
# Swagger UI: http://localhost:8000/docs
# OpenAPI:    http://localhost:8000/openapi.json
```

Or via the dev script (also starts the portal if present):

```bash
./scripts/dev.sh              # backend + frontend
./scripts/dev.sh backend      # backend only (equivalent to uvicorn above)
BACKEND_PORT=9000 ./scripts/dev.sh backend
```

Without `ANTHROPIC_API_KEY` set, the gateway degrades to `StubLLMClient` — useful for
integration testing without burning tokens.

### Submit a task

```bash
curl -X POST http://localhost:8000/tasks \
  -H "Content-Type: application/json" \
  -d '{
    "description": "Fix off-by-one in pagination.calculate_offset",
    "repo_path": "/absolute/path/to/target/repo",
    "branch": "main",
    "blueprint": "bug_fix",
    "metadata": {"ticket_id": "JIRA-1234"}
  }'
```

Every endpoint is documented with curl + Python examples in `docs/API.md`.

### Tests

```bash
pytest tests/unit -q                                   # unit tests; no external services
pytest tests/integration -q                            # integration; needs pytest on PATH
pytest tests/unit/test_pom_parser.py -q                # single file
pytest tests/unit -k pom_parser -q                     # by keyword
pytest tests/integration/test_pom_vuln_fix_blueprint.py -q   # end-to-end pom_vuln_fix
```

Integration tests drive the `bug_fix` and `pom_vuln_fix` blueprints end-to-end against fixture
repos using `StubLLMClient` — no API key required. Fixtures live in `tests/conftest.py` and
`tests/fixtures/`.

### Lint / typecheck

There is no CI self-lint (see comment at top of `pyproject.toml`). Developer-side checks are
available via the `dev` extra:

```bash
ruff check .
mypy .
```

### Build the devbox image (optional)

The default runtime is `LocalDevbox` (subprocess on the host). For sandboxed execution:

```bash
docker build -t agentic/devbox:latest infra/devbox/
```

Then flip `runtime: devbox_docker` in `config/devbox.yaml`. Note: the `DockerDevbox` class is
**not yet implemented** — `SandboxManager._create_docker_devbox` raises a helpful error
directing you to build `runtime/docker_devbox.py` against the `Devbox` ABC.

### Environment variables

| Name | Purpose | Default |
| --- | --- | --- |
| `ANTHROPIC_API_KEY` | Real Anthropic client; falls back to `StubLLMClient` if unset. | unset |
| `LLM_CONFIG_PATH` | Override `config/llm.yaml` location. | `config/llm.yaml` |
| `EMBEDDING_PROVIDER` | `anthropic` / `openai` for real embeddings; else hash-bucket fallback. | unset |
| `LANGSMITH_API_KEY` | Enables LangSmith export; else stdout. | unset |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | Enables OTel export. | unset |
| `BACKEND_PORT` / `FRONTEND_PORT` | Overrides for `scripts/dev.sh`. | 8000 / 3000 |

---

## 3. Architecture — the load-bearing concepts

Reading order when you need to modify something: **event stream → blueprint graph → devbox →
validation sub-gates**. Everything else plugs into that spine.

### 3.1 Event stream (`event_stream/`)

All communication between agents, runtime, and gates flows through a single per-task
append-only log. Agents never call tools directly — they return a typed `Action`; the runtime
executes it and appends the resulting `Observation`. Raw strings never cross this boundary.

- Actions are Pydantic models with a `kind` discriminator (`extra="forbid"`). Generic actions
  live in `event_stream/actions.py`; Java/Maven/IaC actions in `event_stream/actions_java.py`.
  Both modules re-export through `event_stream/__init__.py`.
- Observations mirror the same split: `observations.py` + `observations_java.py`.
- The log itself (`EventStream` in `stream.py`) is in-memory. Every `append()` also calls a
  `JsonlLogger` hook, so the full event history is persisted to
  `~/.agentic/logs/<task_id>.jsonl` — readable even if the process crashes.

### 3.2 Blueprint orchestrator (`orchestrator/`)

Blueprints are **LangGraph-shaped, not LangGraph itself**. `orchestrator/graph.py` is a ~110-line
in-house `StateGraph` with `add_node` / `add_edge` / `add_conditional_edges` / `compile` that
mirrors LangGraph's API so blueprints can port over when we graduate. This keeps v1 dependency-light.

Blueprint nodes alternate between:

- **LLM nodes** — call `run_agent_turn(ctx, agent_name)` from `blueprints/_common.py`, which
  loops `agent.step()` until a terminal action appears (`CreatePR`, `LocalDelivery`,
  `HumanIntervention`, `TaskCompleted`, or `AgentDelegate`). Includes a loop detector that
  escalates if the agent emits the same fingerprint 3 times in a row.
- **Deterministic gates** — pure Python, **no LLM calls**, return a string branch key that
  routes the graph (`"pass"`, `"fail"`, `"escalate"`).

Every blueprint **must** include, in order: `verify_files_exist` → Tier 1 static → Tier 2 tests
→ escalation decider → PR/delivery. Budgets: Tier 1 = 1 retry, Tier 2 = 2 retries. Exceeding
either routes to `EscalationDecider`, which emits a `HumanInterventionAction` and pauses the
devbox (§5).

**Registered blueprints** (`orchestrator/__init__.py::BLUEPRINTS`):

| Blueprint | Entry point | Flow |
| --- | --- | --- |
| `bug_fix` | `blueprints/bug_fix.py` | analyze → verify → code → lint → test → PR |
| `feature_delivery` | `blueprints/feature_delivery.py` | two coding passes between gates |
| `dependency_upgrade` | `blueprints/dependency_upgrade.py` | micro-agent driven |
| `refactor` | `blueprints/refactor.py` | planning → coding → review |
| `pom_vuln_fix` | `blueprints/pom_vuln_fix.py` | scan → triage → bump → verify → rescan → MR |

Note: `gateway/models.py::BlueprintName` only lists the first four — `pom_vuln_fix` is registered
in the orchestrator but not yet in the API's `Literal`. The API rejects it until that's fixed.

### 3.3 Agents (`agent_hub/`)

Every agent inherits `BaseAgent` and implements one method: `step(state: AgentState) -> Action`.
Agents **must not** touch the filesystem, spawn processes, or call tools directly — they return
an `Action` describing what should happen and the runtime executes it. This keeps agents
unit-testable and execution auditable.

Five agents are plumbed into `TaskRunner`: `planning_agent`, `coding_agent`, `review_agent`,
`codeact_agent`, `browser_agent`. Models come from `config/llm.yaml` with per-agent overrides.

### 3.4 Runtime (`runtime/`)

The `Devbox` ABC (`runtime/devbox.py`) is the single execution boundary. Two concrete runtimes:

- **`LocalDevbox`** (default) — clones the target repo into a tempdir, runs subprocesses on the
  host. **Not safe against malicious agent output.** Good for dev + tests.
- **`DockerDevbox`** — not yet in the tree. `SandboxManager` has the hook; `infra/devbox/Dockerfile`
  is ready (JDK 21, Maven 3.9, Terraform, Trivy, OWASP DC CLI, Azure CLI, Python 3.11; runs as
  UID 1000; network-blocked except NVD).

`Devbox.execute(action)` dispatches on action type to `read_file`/`write_file`/`run_bash`/
`run_maven`/`run_trivy`/`run_owasp_depcheck`/`run_terraform`/`run_gitlab_ci_lint`/`run_pom_bump`/
`create_pr`/`deliver_local`. Base class returns `NotImplementedObservation` for unimplemented
handlers so a blueprint running on a bare `Devbox` short-circuits to escalation instead of crashing.

The Java/Maven/Trivy/Terraform output parsers live in `runtime/handlers_java.py` — pulled out
of `local_devbox.py` to keep files under the §11 400-line cap and to let them be unit-tested in
isolation (see `tests/unit/test_*_parser.py`).

### 3.5 Validation (`validation/`)

Tier 1 and Tier 2 are **project-type dispatchers**, not single linters. `tier1_static.py` and
`tier2_tests.py` call `detect_project_type(workspace)` (in `project_type.py`) to decide which
sub-gates fire. Sub-gates live in `validation/sub_gates/`:

| Sub-gate | Tier | Trigger |
| --- | --- | --- |
| `MavenStaticSubGate` | 1 | `pom.xml` anywhere in workspace |
| `TerraformStaticSubGate` | 1 | any `*.tf` file |
| `TrivyConfigStaticSubGate` | 1 | Terraform or Dockerfile present |
| `GitlabCiStaticSubGate` | 1 | `.gitlab-ci.yml` in root |
| `MavenVerifyTestsSubGate` | 2 | `pom.xml` anywhere |

A workspace with both a Dockerfile and `.tf` files runs both `TerraformStaticSubGate` and
`TrivyConfigStaticSubGate` (deduped). A workspace with no detected project kind returns
`passed=True` with zero observations — vacuously true.

**Adding a new sub-gate**: implement `StaticSubGate` or `TestSubGate` from
`validation/sub_gates/base.py`, register it in the `_STATIC_GATES` / `_TEST_GATES` dict in
`tier1_static.py` / `tier2_tests.py`.

### 3.6 Permission gate (`runtime/permissions.py`)

Every `Action` passes through `check(action, allowed_tools)` before the devbox runs it.
Four-step Vodale-style flow, non-interactive variant:

1. **Safe-command allowlist** → ALLOW (read-only `ls`, `cat`, `grep`, etc.)
2. **Hard-deny patterns** → DENY (`rm -rf /`, fork bombs, etc.) — never executes.
3. **Allowed-tools fingerprint list** → ALLOW (from `ProjectConfig.allowed_tools`).
4. **Otherwise** → ESCALATE (returns `ErrorObservation(retryable=True)`; the blueprint's
   escalation path converts this into a `HumanInterventionAction`).

To approve an escalated tool: add its fingerprint to `./.agentic/config.json` `allowed_tools`,
then `POST /commands/resume` with the task_id.

### 3.7 Config (`config/`)

Two-level typed Pydantic config (`config/loader.py`):

- **Global** — `~/.agentic/config.json`: log_dir, default_model, MCP servers, theme, verbose
- **Project** — `./.agentic/config.json`: allowed_tools, cumulative USD cost, task history

Both read/written atomically (tempfile + `os.replace`). `config/llm.yaml` is the per-agent
model map. `config/devbox.yaml` is the sandbox runtime selection (local vs docker).

### 3.8 LLM plumbing (`llm/`)

`LLMClient` ABC with two implementations: `AnthropicClient` (real API) and `StubLLMClient`
(canned responses keyed on prompt substrings — see `tests/conftest.py` for the stub wiring
pattern). `TaskRunner` picks `AnthropicClient` if `ANTHROPIC_API_KEY` is set, else the stub.

### 3.9 Gateway (`gateway/`)

FastAPI app. `TaskStore` (in-memory, thread-safe) owns `TaskRecord`s; `TaskRunner` runs each
blueprint in a daemon thread. Routes:

- `POST /tasks` — submit a task (returns `task_id`)
- `GET /tasks/{id}` — status + current node
- `GET /tasks/{id}/events?since=<seq>` — incremental event stream
- `GET /blueprints` / `GET /agents` / `GET /health` / `GET /health/ready`
- `POST /commands/{name}` — slash commands (`/help`, `/cost`, `/resume`, `/doctor`, `/compact`,
  `/config`) defined in `gateway/commands.py`

### 3.10 Observability (`observability/`)

- `tracer.py` — structlog-based span tracer; no-ops unless LangSmith/OTel env vars are set.
- `token_counter.py` + `cost_calculator.py` — per-task input/output/cache tokens + USD.
- `jsonl_logger.py` — per-task event log at `~/.agentic/logs/<task_id>.jsonl`.

### 3.11 Code intelligence (`code_intelligence/`)

Parser/chunker/embedder/indexer plumbed with Python stdlib `ast` (Python only) and a new
`java_parser.py` for Spring Boot AST via `javalang`. Vector store is in-memory; embedder is a
hash-bucket fallback unless `EMBEDDING_PROVIDER` is set.

---

## 4. Task → blueprint mapping

| Task | Blueprint | Typical agents |
| --- | --- | --- |
| "Fix bug in X" | `bug_fix` | planning → coding → review |
| "Add feature Y" | `feature_delivery` | planning → coding → coding → review |
| "Upgrade dependency Z" | `dependency_upgrade` | micro-agent (no LLM planning) |
| "Refactor module M" | `refactor` | planning → coding → review |
| "Patch CVEs in pom.xml" | `pom_vuln_fix` | planning (triage) → coding (bump) → review |

---

## 5. Hard rules (enforced by the graph, not by the LLM)

| Gate | Budget | Fail behaviour |
| --- | --- | --- |
| Tier 1: static (`MavenStaticSubGate` / `TerraformStaticSubGate` / `TrivyConfigStaticSubGate` / `GitlabCiStaticSubGate`) | 5–10s | 1 LLM fix attempt |
| Tier 2: tests (`MavenVerifyTestsSubGate`, caps itself at 120s) | 120s | 2 LLM fix attempts |
| Tier 3: escalate | — | Emit `HumanInterventionAction`; `devbox.pause()`; stop |

On Tier 3 escalation: partial work stays in the devbox (not destroyed), `CreatePRObservation`
is skipped, and `TaskRecord.escalation_reason` is set. Resume via `POST /commands/resume`.

PR/delivery creation requires Tier 1 **and** Tier 2 passing. There is no override flag.

Permission-denied actions (`rm -rf /`, unfingerprinted bash, etc.) escalate the same way —
`run_agent_turn` in `blueprints/_common.py` short-circuits to tier-3 on `PermissionRequired` /
`PermissionDenied` rather than letting the loop detector burn iterations.

---

## 6. Repo layout (short)

```
agent_hub/            agents (BaseAgent + 5 concrete + state.py + YAML micro-agents)
orchestrator/         graph.py (custom StateGraph) + blueprints/ + escalation.py
event_stream/         actions.py + actions_java.py + observations*.py + stream.py
runtime/              Devbox ABC + LocalDevbox + SandboxManager + handlers_java + permissions
validation/           tier1_static/tier2_tests (dispatchers) + sub_gates/ + project_type.py
code_intelligence/    parser + java_parser + chunker + embedder + indexer (in-memory vector store)
tools/
  agent_skills/       file_ops / shell_ops / git_ops / search_ops / pom_parser / maven_ops
  mcp_servers/        base (stub registry) + configs.yaml + real gitlab_mcp + azure_mcp
memory/               short_term (LangGraph-state shape) + long_term stub
llm/                  LLMClient ABC + AnthropicClient + StubLLMClient + config.py
gateway/              FastAPI app + routes/ + task_runner + commands (/slash registry)
observability/        tracer + token_counter + cost_calculator + jsonl_logger
config/               llm.yaml + devbox.yaml + loader (global + project config)
infra/devbox/         Dockerfile for the production sandbox (JDK + Maven + Trivy + Terraform)
tests/                unit/ + integration/ + conftest.py fixtures + tests/fixtures/
docs/API.md           authoritative API reference with curl + Python examples
scripts/dev.sh        backend+portal dev launcher
```

Every file is ≤400 lines per §8. When a module wants to grow past that, split it (see
`runtime/handlers_java.py` as the pattern — parsers pulled out of `local_devbox.py`).

---

## 7. Known v1 limitations

Documented in `README.md` and `docs/API.md` — these are the v2 seams:

- `LocalDevbox` is subprocess-on-host. Not safe against malicious agent output. Build
  `runtime/docker_devbox.py` against the `Devbox` ABC before any shared deployment.
- PR creation returns `https://example.invalid/pull/<n>`. Real GitLab/GitHub MR creation is
  stubbed — `tools/mcp_servers/gitlab_mcp.py` has the typed client skeleton.
- Non-Python / non-Java code intelligence indexes nothing (tree-sitter is in the commented-out
  v2 extras of `requirements.txt`).
- Vector store is in-memory; embedder is hash-bucket unless `EMBEDDING_PROVIDER=anthropic|openai`.
- MCP servers other than `gitlab_mcp` and `azure_mcp` return `NotImplementedObservation`.
- No gateway auth. Add OAuth / API-key middleware before exposing beyond localhost.
- Webhook intake (Slack / Jira / GitHub) deferred — v1 only has the REST API.
- `BlueprintName` Literal in `gateway/models.py` is missing `pom_vuln_fix` even though the
  orchestrator registers it. The API currently rejects that blueprint name.

---

## 8. Working rules for Claude Code in this repo

**These are hard rules — enforced implicitly by the architecture:**

1. **Agents never execute.** They return an `Action`; the runtime executes it. If you need a
   coding agent to do something new, either extend the `Action`/`Observation` schemas and add a
   handler on `Devbox`, or route it through an existing one. Never reach into the filesystem
   from `agent.step()`.
2. **Gates are pure Python.** No LLM calls inside a Tier 1 / Tier 2 sub-gate. If a gate needs
   LLM judgment, the graph already has a fix_* node for that.
3. **Every blueprint includes the full gate ladder.** `verify_files_exist` → Tier 1 → Tier 2 →
   escalation. Retries are capped (1 / 2). Do not add a new blueprint that skips a gate.
4. **Don't disable escalation.** If tests fail after 2 retries, the task goes to a human. There
   is no override.
5. **Keep files ≤400 lines.** When a file wants to grow, split into sub-modules (see
   `runtime/handlers_java.py`, `validation/sub_gates/`). Agents and parsers are the usual targets.
6. **No writes outside the devbox workspace.** `LocalDevbox._resolve` refuses path escapes.
   Don't work around it.

**Conventions worth matching:**

- Types over dicts. Everything crossing the event-stream / runtime / gate boundaries is a
  Pydantic model with `extra="forbid"`.
- Parsers are total: they never raise on malformed input — they return a best-effort
  observation with `exit_code=1` or `valid=False`. Blueprints escalate on parse failure instead
  of crashing the runtime (see `runtime/handlers_java.py` comment).
- Add a new dependency? Update `requirements.txt` in the same change. The `dev` extra in
  `pyproject.toml` is for tooling only.
- New blueprint? Register it in `orchestrator/__init__.py::BLUEPRINTS` **and** extend
  `BlueprintName` Literal in `gateway/models.py` — otherwise the API can't dispatch it.
- New Action/Observation? Put Java/Maven/IaC types in `*_java.py` modules; keep the generic
  ones in `actions.py` / `observations.py`. Re-export from `event_stream/__init__.py`.
- New devbox handler? Add the abstract method on `Devbox` returning
  `NotImplementedObservation` by default; implement it on `LocalDevbox`. The dispatch lives in
  `Devbox.execute()`.
- Tests: stub-LLM integration tests should key on distinctive prompt substrings, ordered
  specific-before-general (`tests/conftest.py::stub_llm` is the reference pattern).

**Claude Code workflow specifics:**

- If the user asks for a non-trivial feature, read §3 of this file and `docs/API.md` first —
  both are load-bearing and describe contracts you shouldn't silently redefine.
- For architectural questions, `Plan.md` (Stripe Minions notes) and
  `reading_materials/OpenHandsRepo.md` are the canonical inspirations.
- Run-the-gateway commands and pytest invocations are in §2 above. Don't invent new ones.
