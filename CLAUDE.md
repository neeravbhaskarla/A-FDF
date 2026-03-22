# CLAUDE.md — Enterprise SDLC Agent Framework

> This file tells Claude Code exactly how this repository is structured, how to reason about
> it, and what patterns to follow when building, modifying, or extending any part of the system.
> Architecture is inspired by **OpenDevin/OpenHands** (event stream + agent runtime),
> **Stripe Minions** (blueprints + deterministic gates), and enterprise coding agent patterns
> (code intelligence + MCP tool layer).

---

## 1. Project overview

This is an **autonomous AI-driven SDLC delivery framework**. It allows engineers to submit
feature requests, bug fixes, or refactoring tasks via Slack, GitHub Issues, Jira, or CLI —
and have specialist agents write the code, run tests, and open a pull request with zero
human intervention in the loop until final review.

The system is **not a chatbot**. It is a production engineering system. Every agent action
is logged, every tool call is sandboxed, and nothing merges without a human approval gate.

---

## 2. Repository layout

```
.
├── CLAUDE.md                        ← You are here
├── agent_hub/                       ← All agent implementations (AgentHub pattern)
│   ├── base_agent.py                ← Abstract Agent with step(state) → Action
│   ├── codeact_agent.py             ← Generalist: plan + code + test
│   ├── planning_agent.py            ← Repo analysis, architecture decisions
│   ├── coding_agent.py              ← File writes, refactors, test generation
│   ├── review_agent.py              ← PR description, security, quality checks
│   ├── browser_agent.py             ← Web research, API docs, issue context
│   └── micro_agents/                ← Lightweight specialists (no-code config)
│       ├── dependency_upgrader.yaml
│       ├── config_patching.yaml
│       └── doc_generator.yaml
│
├── orchestrator/                    ← Blueprint engine (LangGraph)
│   ├── graph.py                     ← Main LangGraph workflow definition
│   ├── blueprints/                  ← Task type → workflow mapping
│   │   ├── feature_delivery.py
│   │   ├── bug_fix.py
│   │   ├── dependency_upgrade.py
│   │   └── refactor.py
│   └── escalation.py                ← Retry logic + human escalation rules
│
├── event_stream/                    ← OpenDevin-style action/observation log
│   ├── stream.py                    ← Append-only event log
│   ├── actions.py                   ← All Action types (BashAction, WriteAction, etc.)
│   └── observations.py              ← All Observation types (BashObs, ErrorObs, etc.)
│
├── runtime/                         ← Sandboxed execution environment
│   ├── sandbox_manager.py           ← Spin up / tear down Docker devboxes
│   ├── devbox.py                    ← Ephemeral container with workspace mount
│   ├── bash_runtime.py              ← Bash shell executor inside container
│   ├── ipython_runtime.py           ← IPython/Jupyter server inside container
│   └── browser_runtime.py           ← BrowserGym-based web automation
│
├── code_intelligence/               ← Repo understanding service
│   ├── indexer.py                   ← Triggered on push/PR/schedule
│   ├── parser.py                    ← Tree-sitter multi-language parser
│   ├── chunker.py                   ← Chunk + attach metadata
│   ├── embedder.py                  ← Generate embeddings (text-embedding-3)
│   ├── vector_store.py              ← Qdrant client
│   └── rules_loader.py              ← Load directory-scoped coding rules
│
├── tools/                           ← AgentSkills + MCP integrations
│   ├── agent_skills/                ← Core tool functions
│   │   ├── file_ops.py              ← read_file, write_file, list_dir
│   │   ├── shell_ops.py             ← run_command, run_tests, run_linter
│   │   ├── git_ops.py               ← commit, create_branch, create_pr
│   │   └── search_ops.py            ← search_code, semantic_search
│   └── mcp_servers/                 ← MCP server configs
│       ├── gitlab_mcp.json
│       ├── jira_mcp.json
│       ├── slack_mcp.json
│       ├── aws_mcp.json
│       └── terraform_mcp.json
│
├── memory/                          ← Agent memory system
│   ├── short_term.py                ← LangGraph state (per-task)
│   └── long_term.py                 ← Qdrant-backed persistent knowledge
│
├── validation/                      ← 3-tier Stripe-style validation gates
│   ├── tier1_static.py              ← Linters, type checkers (<5s)
│   ├── tier2_tests.py               ← Selective test runner
│   └── tier3_escalate.py            ← 2-retry cap + human handoff
│
├── gateway/                         ← API gateway (FastAPI)
│   ├── main.py
│   ├── routes/
│   │   ├── tasks.py                 ← POST /tasks — submit work
│   │   ├── agents.py                ← GET /agents — list active
│   │   └── events.py                ← GET /events/{task_id} — stream log
│   └── auth.py
│
├── portal/                          ← Developer UI (Next.js)
│   ├── pages/
│   ├── components/
│   └── hooks/
│
├── observability/
│   ├── langsmith_tracer.py
│   ├── otel_setup.py
│   └── token_usage.py
│
├── infra/
│   ├── docker-compose.yml
│   ├── kubernetes/
│   └── terraform/
│
└── tests/
    ├── unit/
    ├── integration/
    └── evals/                       ← SWE-bench style evaluation harness
```

---

## 3. Core architectural concepts

### 3.1 Event stream (OpenDevin pattern)

**This is the most important concept in the system.** All communication between agents,
tools, and the runtime flows through a single append-only event log.

```
Task submitted
     │
     ▼
Event stream (append-only log)
     │
     ├── Agent reads full history → decides next Action
     ├── Runtime executes Action → produces Observation
     └── Observation appended → loop continues
```

Every `Action` and every `Observation` is a typed Pydantic model. Never pass raw strings
between agents and the runtime. Always go through the event stream.

**Action types** (defined in `event_stream/actions.py`):

```python
BashAction(command="pytest tests/")
WriteFileAction(path="src/cache.py", content="...")
ReadFileAction(path="src/api.py")
BrowseAction(url="https://docs.redis.io")
IPythonAction(code="import pandas as pd; df.describe()")
AgentDelegateAction(agent="browser_agent", task="Find Redis TTL best practices")
HumanInterventionAction(reason="CI failed after 2 retries")
CreatePRAction(title="...", body="...", branch="...")
```

**Observation types** (defined in `event_stream/observations.py`):

```python
BashObservation(output="...", exit_code=0)
FileWriteObservation(path="src/cache.py", status="success")
FileReadObservation(path="src/api.py", content="...")
BrowserObservation(html="...", screenshot_b64="...")
ErrorObservation(message="...", traceback="...")
CIObservation(passed=True, failed_tests=[], duration_s=42)
```

### 3.2 Agent abstraction

Every agent inherits from `BaseAgent` and implements a single method:

```python
class BaseAgent:
    def step(self, state: AgentState) -> Action:
        """
        state contains:
          - state.events: full event history (actions + observations)
          - state.task: original task description
          - state.metadata: repo path, branch, ticket id, etc.

        Returns a single Action. The orchestrator executes it,
        appends the Observation, and calls step() again.
        """
        raise NotImplementedError
```

The loop is:
```
while not done:
    action = agent.step(state)
    observation = runtime.execute(action)
    state.events.append((action, observation))
    if isinstance(action, HumanInterventionAction):
        break
    if isinstance(action, CreatePRAction):
        break
```

Agents **never call tools directly**. They return an Action. The runtime calls the tool.
This keeps agents testable and the execution auditable.

### 3.3 Blueprint orchestrator (Stripe Minions pattern)

Blueprints are LangGraph graphs that define the workflow for a task type. They alternate
between LLM (creative) steps and deterministic (gate) steps.

```python
# orchestrator/blueprints/bug_fix.py

from langgraph.graph import StateGraph

def build_bug_fix_graph():
    g = StateGraph(AgentState)

    # LLM step: understand the bug
    g.add_node("analyze", planning_agent.step)

    # Deterministic gate: confirm affected files exist
    g.add_node("verify_files", verify_files_exist)

    # LLM step: write the fix
    g.add_node("code", coding_agent.step)

    # Deterministic gate: run linter (always, non-negotiable)
    g.add_node("lint", run_linter_gate)

    # LLM step: fix lint errors if any
    g.add_node("fix_lint", coding_agent.step)

    # Deterministic gate: run relevant tests
    g.add_node("test", run_tests_gate)

    # LLM step: fix test failures (max 2 attempts)
    g.add_node("fix_tests", coding_agent.step)

    # Deterministic gate: escalate if still failing
    g.add_node("escalate_or_pr", escalation_gate)

    # LLM step: write PR description
    g.add_node("create_pr", review_agent.step)

    g.set_entry_point("analyze")
    g.add_edge("analyze", "verify_files")
    g.add_edge("verify_files", "code")
    g.add_edge("code", "lint")
    g.add_edge("lint", "fix_lint")
    g.add_edge("fix_lint", "test")
    g.add_edge("test", "fix_tests")
    g.add_edge("fix_tests", "escalate_or_pr")
    g.add_edge("escalate_or_pr", "create_pr")

    return g.compile()
```

**Rule: deterministic gates must always run.** The LLM does not choose whether to run
the linter. The graph mandates it. This is the key insight from Stripe's Minions.

### 3.4 Runtime sandbox

Every agent execution happens inside an ephemeral Docker container (devbox). The devbox:

- Mounts the repo workspace at `/opt/workspace`
- Has no internet access
- Has no production credentials
- Is torn down after the task completes
- Runs the same toolchain as human engineers (same Node version, Python version, etc.)

```python
# Usage pattern
async with SandboxManager.create_devbox(repo_path, branch) as devbox:
    result = await devbox.run_bash("pytest tests/api/ -x -q")
```

Engineers can run multiple devboxes in parallel. Each agent task gets its own isolated
environment. This is directly adapted from OpenDevin's container isolation model.

### 3.5 Code intelligence service

This is what separates a useful agent from a hallucinating one. Before any coding agent
touches a file, the code intelligence service has already indexed the entire repo.

Pipeline (triggered on every push to main and every new PR):

```
Git repo
  → Change detector (only re-index changed files)
  → Tree-sitter parser (Python, TypeScript, Ruby, Go, Java)
  → Chunker (function-level, with metadata)
  → Embedding generator (text-embedding-3-large)
  → Qdrant upsert
```

Metadata stored per chunk:

```json
{
  "file_path": "src/payments/processor.py",
  "function_name": "process_refund",
  "imports": ["stripe", "redis", "postgres"],
  "dependencies": ["validate_amount", "log_transaction"],
  "test_files": ["tests/unit/test_processor.py"],
  "owner_team": "payments",
  "last_modified": "2026-02-14",
  "language": "python"
}
```

Agents use this via `tools/agent_skills/search_ops.py`:

```python
results = search_code(
    query="how is caching implemented in product search",
    filter={"owner_team": "catalog"},
    top_k=8
)
```

### 3.6 Directory-scoped rules (Stripe pattern)

Do not give every agent the entire organization's coding standards. Load rules based on
which directory the agent is currently modifying. This saves tokens and keeps context sharp.

Rules live in `.agent-rules/` files at the directory level:

```
src/payments/.agent-rules       → "Always use idempotency keys. Never log raw card data."
src/infra/.agent-rules          → "All changes require a Terraform plan. No direct API calls."
src/frontend/.agent-rules       → "Use React Query for data fetching. Never use useEffect for API calls."
```

The `code_intelligence/rules_loader.py` loads the nearest `.agent-rules` file and
injects it into the agent's context at each `step()` call.

### 3.7 Multi-agent delegation (OpenDevin AgentDelegateAction)

Agents can hand off subtasks to more specialized agents:

```python
# Inside coding_agent.step() — the agent decides it needs web research
return AgentDelegateAction(
    agent="browser_agent",
    task="Find the Redis SCAN cursor pattern docs and return example Python code",
    context={"current_file": "src/cache.py"}
)
```

The orchestrator intercepts `AgentDelegateAction`, spins up the target agent in the same
devbox context, runs it to completion, and injects the result as a `DelegationObservation`
back into the calling agent's event stream.

Delegation rules:
- Max delegation depth: 2 (agent → micro-agent → done, no further nesting)
- Browser agent cannot delegate to coding agent
- Planning agent can delegate to any specialist
- All delegation events are logged in the event stream

---

## 4. Development commands

```bash
# Install dependencies
pip install -r requirements.txt
npm install --prefix portal/

# Run the full stack locally
docker-compose up

# Index the current repo
python -m code_intelligence.indexer --repo . --full

# Submit a task via CLI
python -m gateway.cli submit --type bug_fix --description "Fix the N+1 query in product search" --ticket JIRA-1234

# Run a single agent step in debug mode
python -m agent_hub.codeact_agent --task "Add Redis caching to GET /products" --dry-run

# Run validation tiers manually
python -m validation.tier1_static --path src/payments/
python -m validation.tier2_tests --changed-files src/payments/processor.py

# Run evals (SWE-bench style)
python -m tests.evals.run --benchmark internal_v1 --agent codeact
```

---

## 5. How to add a new agent

1. Create `agent_hub/my_agent.py` inheriting from `BaseAgent`
2. Implement `step(self, state: AgentState) -> Action`
3. Register in `agent_hub/__init__.py`
4. Optionally create a micro-agent config in `agent_hub/micro_agents/`
5. Add a blueprint that uses it in `orchestrator/blueprints/`
6. Write eval tasks in `tests/evals/`

The agent must only communicate through `Action` return values. No direct tool calls,
no direct runtime access, no direct file system access from inside `step()`.

---

## 6. How to add a new blueprint

1. Create `orchestrator/blueprints/my_task_type.py`
2. Define a LangGraph `StateGraph` with nodes alternating LLM ↔ deterministic gate
3. Every blueprint **must** include these gates in order:
   - `verify_files_exist` — confirm target files are real
   - `run_linter_gate` — always mandatory, never skip
   - `run_tests_gate` — selective, only affected tests
   - `escalation_gate` — after max 2 LLM fix attempts, raise to human
4. Register in `orchestrator/graph.py`

---

## 7. Validation rules (non-negotiable)

These are **hard rules** enforced by the graph, not suggestions to the LLM:

| Gate | Tool | Max time | Fail behaviour |
|------|------|----------|----------------|
| Tier 1: linter | ESLint / mypy / Rubocop / golangci-lint | 5s | LLM gets 1 fix attempt |
| Tier 1: type check | tsc / mypy | 10s | LLM gets 1 fix attempt |
| Tier 2: tests | pytest / jest / rspec (affected files only) | 120s | LLM gets 2 fix attempts |
| Tier 3: escalate | — | — | Emit HumanInterventionAction, stop |

If Tier 3 triggers: the partial work is committed to a draft PR with the failing CI output
attached. The assigned engineer receives a Slack notification. The devbox is paused, not
destroyed, so the engineer can inspect it.

---

## 8. Memory usage patterns

### Short-term (per task)

LangGraph state. Automatically managed. Contains:
- Full event stream for the current task
- Current file diffs
- Test run results
- Linter output

Do not write custom state management. Use LangGraph's built-in checkpointing.

### Long-term (cross-task)

Qdrant collection `agent_knowledge`. Used for:
- Architecture decision records (ADRs)
- Past bug fix patterns (e.g., "the payments module needs idempotency keys")
- Developer guidelines extracted from past PR reviews
- Frequently used code patterns per team

Write to long-term memory when:
- A PR is merged successfully
- A human reviewer leaves substantial comments (extract and store as a guideline)
- An escalation is resolved (store the resolution pattern)

```python
from memory.long_term import store_knowledge

store_knowledge(
    content="Always wrap Stripe API calls in a retry with exponential backoff",
    tags=["payments", "stripe", "reliability"],
    source="pr_review",
    source_id="PR-4821"
)
```

---

## 9. MCP server usage

MCP servers extend what agents can do beyond the local repo. Each server is configured
in `tools/mcp_servers/`.

| MCP server | What agents use it for |
|------------|------------------------|
| `gitlab_mcp` | Create branches, PRs, add labels, assign reviewers |
| `jira_mcp` | Update ticket status, add comments, link PRs to tickets |
| `slack_mcp` | Send escalation notifications, post PR summaries |
| `aws_mcp` | Query CloudWatch logs for error context during bug fix |
| `kubernetes_mcp` | Check pod health, get deployment status |
| `terraform_mcp` | Author infra changes safely (never direct API calls) |

Agents access MCP tools through the same `AgentSkills` interface — they return an `Action`
subclass, they don't call MCP APIs directly.

---

## 10. LLM configuration

The system is LLM-agnostic. Configure in `config/llm.yaml`:

```yaml
default_model: claude-sonnet-4-6        # Used for coding + review agents
planning_model: claude-opus-4-6         # Used for planning agent (higher reasoning)
fast_model: claude-haiku-4-5-20251001   # Used for micro-agents and simple lookups
embedding_model: text-embedding-3-large

# Per-agent overrides
agents:
  planning_agent: claude-opus-4-6
  coding_agent: claude-sonnet-4-6
  browser_agent: claude-sonnet-4-6
  review_agent: claude-sonnet-4-6
```

Context window management: the event stream is summarized when it exceeds 80% of the
model's context window. The summarizer preserves all file diffs and test results in full;
it compresses reasoning steps.

---

## 11. Observability

Every agent action is traced via LangSmith and OpenTelemetry. Do not add `print()` for
debugging — use the structured tracer:

```python
from observability.langsmith_tracer import tracer

with tracer.start_span("coding_agent.step") as span:
    span.set_attribute("task_id", state.metadata.task_id)
    span.set_attribute("agent", "coding_agent")
    action = agent.step(state)
    span.set_attribute("action_type", type(action).__name__)
```

Token usage is logged per task and per agent. Dashboards are in Datadog under
`sdlc-agents > token-usage`.

---

## 12. Security constraints

These apply to **every agent, every task, always**:

- Agents run in Docker containers with no host network access
- Containers have no access to production databases or secrets
- Containers have no access to real API keys (only test/sandbox credentials)
- All file writes are scoped to the workspace mount — no writes outside `/opt/workspace`
- MCP server calls are rate-limited and logged
- No agent may call `HumanInterventionAction` to get a human to perform an action it
  cannot — this bypasses the audit trail
- PR creation requires passing Tier 1 and Tier 2 validation — there is no override flag

---

## 13. Task types and which blueprint they use

| Task description | Blueprint | Typical agents invoked |
|------------------|-----------|------------------------|
| "Fix bug in X" | `bug_fix` | planning → coding → review |
| "Add feature Y" | `feature_delivery` | planning → coding → coding → review |
| "Upgrade dependency Z" | `dependency_upgrade` | micro_agent (no LLM planning needed) |
| "Refactor module M" | `refactor` | planning → coding → review |
| "Generate docs for API" | `doc_generation` | micro_agent |
| "Patch config value" | `config_patching` | micro_agent |

---

## 14. What Claude Code should NOT do in this repo

- Do not bypass the event stream by having agents call tools directly
- Do not add LLM calls inside deterministic gate functions — gates must be pure Python
- Do not store secrets or credentials in code or config files
- Do not write agents that exceed 400 lines — split into micro-agents instead
- Do not add new dependencies without updating `requirements.txt` and the devbox Dockerfile
- Do not merge to `main` without all three validation tiers passing
- Do not disable escalation logic — if tests fail after 2 retries, always escalate

---

## 15. Suggested first tasks for Claude Code

If you are onboarding to this repo, start with these well-scoped tasks that have clear
success criteria and limited blast radius — exactly the type Stripe found agents perform
best on:

1. Add a new micro-agent config for `lint_fix.yaml` (no code, just YAML)
2. Implement `tools/agent_skills/search_ops.py::semantic_search()` using the Qdrant client
3. Add a new blueprint `orchestrator/blueprints/doc_generation.py`
4. Write unit tests for `validation/tier1_static.py`
5. Add the `aws_mcp` server config to `tools/mcp_servers/aws_mcp.json`

Each task has a matching ticket in Jira under project `SDLC-AGENTS`.