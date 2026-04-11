# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

---

## 1. Current state — read this first

**This repository is in a design / pre-implementation phase.** There is no application code yet.
What exists on disk is:

```
.
├── CLAUDE.md                           ← this file (architectural spec + working rules)
├── Plan.md                             ← notes on Stripe's "Minions" system (the inspiration)
├── assets/
│   ├── high_level_image.png            ← high-level Stripe Minions architecture diagram
│   ├── overview_image.png              ← tech-stack overview diagram
│   └── final_arch_image.png            ← target architecture for this project
└── reading_materials/
    └── OpenHandsRepo.md                ← reading-order notes for the OpenHands codebase
```

There is **no** `agent_hub/`, `orchestrator/`, `event_stream/`, `runtime/`, `gateway/`, `portal/`,
`requirements.txt`, `package.json`, `docker-compose.yml`, or test suite yet. Do not try to run
`pip install`, `docker-compose up`, `pytest`, or `python -m ...` commands — none of them will work
until the scaffolding described in §3 has been built.

If the user asks you to implement something, your first move should almost always be to **create
the directory / file** being referenced, not to edit it. Use the Write tool, not Edit.

If the user asks a conceptual question ("how should the event stream work?", "where should X
live?"), answer from §3 below and from `Plan.md` — that is the authoritative design.

---

## 2. Project overview

Target: an **autonomous AI-driven SDLC delivery framework**. Engineers submit feature requests,
bug fixes, or refactors via Slack / GitHub Issues / Jira / CLI, and specialist agents write the
code, run tests, and open a pull request with a human only in the loop at final review.

The design fuses three influences:
- **OpenDevin / OpenHands** — event-stream + agent runtime + sandbox isolation
- **Stripe Minions** — blueprints (LLM steps alternating with deterministic gates), directory-scoped rules, 3-tier validation
- **Enterprise coding agent patterns** — code intelligence service + MCP tool layer

This is not a chatbot. It is intended to be a production engineering system: every agent action
logged, every tool call sandboxed, nothing merges without a human approval gate.

See `Plan.md` and the diagrams in `assets/` for the reference material this design is built from.

---

## 3. Target architecture (design reference — not yet built)

The rest of this file describes what the codebase should look like once scaffolded. Treat it as
the **design spec to build toward**, not as a map of existing code.

### 3.1 Target repository layout

```
.
├── agent_hub/                   ← all agent implementations
│   ├── base_agent.py            ← abstract Agent with step(state) → Action
│   ├── codeact_agent.py         ← generalist: plan + code + test
│   ├── planning_agent.py        ← repo analysis, architecture decisions
│   ├── coding_agent.py          ← file writes, refactors, test generation
│   ├── review_agent.py          ← PR description, security, quality checks
│   ├── browser_agent.py         ← web research, API docs
│   └── micro_agents/            ← YAML-configured lightweight specialists
│
├── orchestrator/                ← blueprint engine (LangGraph)
│   ├── graph.py
│   ├── blueprints/              ← feature_delivery, bug_fix, dependency_upgrade, refactor
│   └── escalation.py
│
├── event_stream/                ← OpenDevin-style action/observation log
│   ├── stream.py                ← append-only event log
│   ├── actions.py               ← typed Action models
│   └── observations.py          ← typed Observation models
│
├── runtime/                     ← sandboxed execution environment
│   ├── sandbox_manager.py       ← Docker devbox lifecycle
│   ├── devbox.py                ← ephemeral container w/ workspace mount
│   ├── bash_runtime.py
│   ├── ipython_runtime.py
│   └── browser_runtime.py       ← BrowserGym-based web automation
│
├── code_intelligence/           ← repo understanding service
│   ├── indexer.py
│   ├── parser.py                ← tree-sitter, multi-language
│   ├── chunker.py
│   ├── embedder.py              ← text-embedding-3-large
│   ├── vector_store.py          ← Qdrant client
│   └── rules_loader.py          ← loads nearest .agent-rules file
│
├── tools/
│   ├── agent_skills/            ← file_ops, shell_ops, git_ops, search_ops
│   └── mcp_servers/             ← gitlab, jira, slack, aws, terraform configs
│
├── memory/
│   ├── short_term.py            ← LangGraph state (per-task)
│   └── long_term.py             ← Qdrant-backed persistent knowledge
│
├── validation/                  ← 3-tier Stripe-style gates
│   ├── tier1_static.py          ← linters, type checkers (<5s)
│   ├── tier2_tests.py           ← selective test runner
│   └── tier3_escalate.py        ← 2-retry cap + human handoff
│
├── gateway/                     ← FastAPI API (tasks, agents, events routes)
├── portal/                      ← Next.js developer UI
├── observability/               ← LangSmith + OTel + token usage
├── infra/                       ← docker-compose / k8s / terraform
└── tests/                       ← unit, integration, evals (SWE-bench-style)
```

### 3.2 Event stream (OpenDevin pattern) — the load-bearing concept

All communication between agents, tools, and the runtime flows through a single append-only
event log. Agents never call tools directly; they return typed `Action` objects, the runtime
executes them, and the resulting `Observation` is appended to the stream.

```
Task submitted
     │
     ▼
Event stream (append-only)
     │
     ├── Agent reads full history → decides next Action
     ├── Runtime executes Action → produces Observation
     └── Observation appended → loop continues
```

Every `Action` and `Observation` is a typed Pydantic model. Never pass raw strings across this
boundary.

**Planned Action types** (`event_stream/actions.py`):
```
BashAction, WriteFileAction, ReadFileAction, BrowseAction, IPythonAction,
AgentDelegateAction, HumanInterventionAction, CreatePRAction
```

**Planned Observation types** (`event_stream/observations.py`):
```
BashObservation, FileWriteObservation, FileReadObservation, BrowserObservation,
ErrorObservation, CIObservation, DelegationObservation
```

### 3.3 Agent abstraction

Every agent inherits from `BaseAgent` and implements one method:

```python
class BaseAgent:
    def step(self, state: AgentState) -> Action:
        """
        state.events    — full event history (actions + observations)
        state.task      — original task description
        state.metadata  — repo path, branch, ticket id, etc.

        Returns exactly one Action. Orchestrator executes it, appends the
        Observation, and calls step() again.
        """
        raise NotImplementedError
```

The outer loop:
```python
while not done:
    action = agent.step(state)
    observation = runtime.execute(action)
    state.events.append((action, observation))
    if isinstance(action, (HumanInterventionAction, CreatePRAction)):
        break
```

Agents **must not** call tools, open files, spawn processes, or touch the filesystem from inside
`step()`. If `step()` needs to do something, it returns an Action describing that thing. This is
what keeps agents testable and execution auditable.

### 3.4 Blueprint orchestrator (Stripe Minions pattern)

Blueprints are LangGraph graphs that alternate LLM (creative) steps with deterministic (gate)
steps. **The LLM does not choose whether a gate runs — the graph mandates it.** This is the
core Minions insight.

```python
# orchestrator/blueprints/bug_fix.py (sketch)
def build_bug_fix_graph():
    g = StateGraph(AgentState)
    g.add_node("analyze",         planning_agent.step)       # LLM
    g.add_node("verify_files",    verify_files_exist)        # gate
    g.add_node("code",            coding_agent.step)         # LLM
    g.add_node("lint",            run_linter_gate)           # gate
    g.add_node("fix_lint",        coding_agent.step)         # LLM
    g.add_node("test",            run_tests_gate)            # gate
    g.add_node("fix_tests",       coding_agent.step)         # LLM (max 2 attempts)
    g.add_node("escalate_or_pr",  escalation_gate)           # gate
    g.add_node("create_pr",       review_agent.step)         # LLM
    # edges wire them in order
    return g.compile()
```

### 3.5 Runtime sandbox

Every agent task runs inside an ephemeral Docker container (devbox) that:
- Mounts the repo workspace at `/opt/workspace`
- Has **no** host network access
- Has **no** production credentials (sandbox/test keys only)
- Is torn down after the task completes
- Uses the same toolchain versions as human engineers

Usage pattern:
```python
async with SandboxManager.create_devbox(repo_path, branch) as devbox:
    result = await devbox.run_bash("pytest tests/api/ -x -q")
```

Multiple devboxes can run in parallel — each task gets its own isolated environment. Adapted
directly from OpenDevin's container isolation model.

### 3.6 Code intelligence service

Indexes the whole repo so coding agents don't hallucinate file paths, imports, or call sites.

```
Git repo
  → change detector (only re-index changed files)
  → tree-sitter parser (Python, TS, Ruby, Go, Java)
  → function-level chunker + metadata
  → text-embedding-3-large
  → Qdrant upsert
```

Metadata stored per chunk (indicative):
```json
{
  "file_path": "src/payments/processor.py",
  "function_name": "process_refund",
  "imports": ["stripe", "redis", "postgres"],
  "dependencies": ["validate_amount", "log_transaction"],
  "test_files": ["tests/unit/test_processor.py"],
  "owner_team": "payments",
  "language": "python"
}
```

Agents query it via `tools/agent_skills/search_ops.py::search_code(...)`.

### 3.7 Directory-scoped rules (Stripe pattern)

Rather than stuffing the whole organization's coding standards into every prompt, load rules
from the nearest `.agent-rules` file relative to the file being edited:

```
src/payments/.agent-rules   → "Always use idempotency keys. Never log raw card data."
src/infra/.agent-rules      → "All changes require a Terraform plan. No direct API calls."
src/frontend/.agent-rules   → "Use React Query for data. Never fetch in useEffect."
```

`code_intelligence/rules_loader.py` is responsible for locating and injecting the nearest rules
at each `step()`.

### 3.8 Multi-agent delegation

Agents can hand subtasks to specialists via `AgentDelegateAction`. The orchestrator intercepts
it, runs the target agent to completion in the same devbox, and injects the result as a
`DelegationObservation` into the caller's event stream.

Delegation rules:
- Max depth: 2 (root → specialist → micro-agent)
- Browser agent cannot delegate to coding agent
- Planning agent can delegate to any specialist
- All delegation events are logged in the event stream

---

## 4. Validation rules (non-negotiable once built)

Hard rules enforced by the graph, not suggestions to the LLM:

| Gate | Tool | Budget | Fail behaviour |
|------|------|--------|----------------|
| Tier 1: linter     | ESLint / mypy / Rubocop / golangci-lint | 5s   | LLM gets 1 fix attempt |
| Tier 1: type check | tsc / mypy                              | 10s  | LLM gets 1 fix attempt |
| Tier 2: tests      | pytest / jest / rspec (affected only)   | 120s | LLM gets 2 fix attempts |
| Tier 3: escalate   | —                                       | —    | Emit `HumanInterventionAction`, stop |

On Tier 3 escalation: partial work is committed to a **draft** PR with failing CI output
attached, the assigned engineer gets a Slack notification, and the devbox is **paused** (not
destroyed) so the engineer can inspect it.

PR creation requires Tier 1 and Tier 2 passing. There is no override flag. Ever.

---

## 5. Memory

- **Short-term (per task):** LangGraph state with built-in checkpointing. Holds the full event
  stream, current diffs, test results, linter output. Do not build custom state management.
- **Long-term (cross-task):** Qdrant collection `agent_knowledge`. Write to it when a PR merges,
  when a human leaves a substantive review comment (extract and store), or when an escalation is
  resolved (store the resolution pattern). Content: ADRs, past bug-fix patterns, team-specific
  conventions, frequently used code patterns.

---

## 6. MCP servers (planned tool surface)

| Server | Purpose |
|--------|---------|
| `gitlab_mcp`     | Branches, PRs, labels, reviewers |
| `jira_mcp`       | Ticket status, comments, PR linking |
| `slack_mcp`      | Escalation notifications, PR summaries |
| `aws_mcp`        | Query CloudWatch for error context |
| `kubernetes_mcp` | Pod health, deployment status |
| `terraform_mcp`  | Infra changes (never direct cloud API calls) |

Agents access MCP tools through the `AgentSkills` interface — they return an `Action` subclass,
not a direct MCP call.

---

## 7. LLM configuration (planned — `config/llm.yaml`)

```yaml
default_model:    claude-sonnet-4-6         # coding + review agents
planning_model:   claude-opus-4-6           # planning agent (higher reasoning)
fast_model:       claude-haiku-4-5-20251001 # micro-agents + simple lookups
embedding_model:  text-embedding-3-large
```

Event-stream summarization kicks in at 80% of the context window. The summarizer preserves **all
file diffs and test results in full** and only compresses reasoning steps.

---

## 8. Observability

LangSmith traces + OpenTelemetry spans per agent step. Structured tracer, not `print()`:

```python
from observability.langsmith_tracer import tracer

with tracer.start_span("coding_agent.step") as span:
    span.set_attribute("task_id", state.metadata.task_id)
    span.set_attribute("agent", "coding_agent")
    action = agent.step(state)
    span.set_attribute("action_type", type(action).__name__)
```

Token usage is logged per task and per agent.

---

## 9. Security constraints (apply to every agent, every task)

- Agents run in Docker containers with no host network access
- No access to production databases, secrets, or real API keys (sandbox creds only)
- All file writes scoped to `/opt/workspace` — no writes outside the mount
- MCP server calls are rate-limited and logged
- `HumanInterventionAction` is for escalation, **not** for getting a human to perform an action
  the agent cannot — that would bypass the audit trail
- PR creation requires Tier 1 + Tier 2 passing; there is no override

---

## 10. Task → blueprint mapping

| Task | Blueprint | Typical agents |
|------|-----------|----------------|
| "Fix bug in X"          | `bug_fix`            | planning → coding → review |
| "Add feature Y"         | `feature_delivery`   | planning → coding → coding → review |
| "Upgrade dependency Z"  | `dependency_upgrade` | micro-agent (no LLM planning) |
| "Refactor module M"     | `refactor`           | planning → coding → review |
| "Generate docs for API" | `doc_generation`     | micro-agent |
| "Patch config value"    | `config_patching`    | micro-agent |

---

## 11. Working rules for Claude Code in this repo

**While the repo is in design phase (current state):**
- Do not invent commands. There is no `pip install`, no test suite, no build. Say so plainly
  when asked to run one.
- When asked to "implement X," your first action is usually to **scaffold** — create the
  directory and the file. Use Write, not Edit.
- When writing the first pass of a module, stay faithful to §3. If you need to deviate,
  flag it to the user before going ahead.
- Keep individual files under ~400 lines. If a module wants to grow past that, split it into
  sub-modules or micro-agents.
- Do not add dependencies without also creating/updating `requirements.txt` (or equivalent)
  in the same change.

**Once implementation starts, these become hard rules:**
- Agents do not call tools directly — they return Actions and the runtime executes them.
- Deterministic gates must be pure Python with **no LLM calls** inside them.
- Every blueprint must include, in order: `verify_files_exist` → `run_linter_gate` →
  `run_tests_gate` → `escalation_gate`. Never skip one.
- Do not disable escalation logic. If tests fail after 2 retries, always escalate.
- Do not merge to `main` without all three validation tiers passing.

---

## 12. Where to start when asked to build something

The first implementation slices with the clearest success criteria and smallest blast radius:

1. **Scaffold the package skeleton** — create empty `__init__.py` files for `agent_hub/`,
   `event_stream/`, `orchestrator/`, `runtime/`, `validation/`, `tools/`, `memory/`,
   `code_intelligence/`, `observability/`, and `tests/`, plus a minimal `pyproject.toml` or
   `requirements.txt`.
2. **`event_stream/actions.py` + `observations.py`** — typed Pydantic models. No logic, just
   schemas. This is the contract everything else depends on.
3. **`agent_hub/base_agent.py`** — the `BaseAgent` abstract class and `AgentState` dataclass.
4. **`event_stream/stream.py`** — the append-only log with an in-memory backend first.
5. **`runtime/devbox.py` + `sandbox_manager.py`** — start with a local subprocess runtime;
   Docker can come later behind the same interface.
6. **`validation/tier1_static.py`** — a deterministic gate that shells out to one linter.
   This is the simplest thing that proves the gate abstraction works.
7. **A single end-to-end blueprint** — `orchestrator/blueprints/bug_fix.py` wired to a stub
   coding agent that just echoes actions, so the LangGraph plumbing can be exercised without
   real LLM calls.

Each of these is small enough to land in one change. Resist the urge to scaffold all of §3 at
once — build the event-stream contract first and let everything else grow against it.
