# Enterprise Agentic SDLC Framework — API Reference

**Version:** 0.1.0 (v1 backend, no frontend)
**Base URL:** `http://localhost:8000`
**OpenAPI schema:** `GET /openapi.json` · **Swagger UI:** `/docs` · **ReDoc:** `/redoc`

This document covers every public endpoint exposed by `gateway.app:app`. The framework follows
the architecture in `CLAUDE.md §3` — OpenDevin-style event stream, Stripe-Minions-style
blueprints, 3-tier validation gates.

---

## 1. Quickstart

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Export the LLM key (optional — without it, a stub client is used)
export ANTHROPIC_API_KEY=sk-ant-...

# 3. Start the gateway
uvicorn gateway.app:app --reload --port 8000

# 4. Liveness check
curl http://localhost:8000/health
#   {"status":"ok"}

# 5. Readiness check (verifies tools + API key)
curl http://localhost:8000/health/ready
```

Swagger UI lives at `http://localhost:8000/docs` once the server is running.

---

## 2. Concepts

### 2.1 Task
A unit of work handed to the framework. Every task has a unique `task_id` (`task_<hex>`), a
`blueprint`, a `repo_path`, and its own append-only event stream.

### 2.2 Blueprint
The ordered graph of LLM and deterministic steps a task flows through. v1 ships four:
`bug_fix`, `feature_delivery`, `dependency_upgrade`, `refactor`. Defined in `orchestrator/blueprints/`.

### 2.3 Event stream
Every action an agent decides on and every observation the runtime produces is appended, in
order, to an in-process event log keyed on `task_id`. Agents never call tools directly — they
return typed `Action` objects that the runtime executes. Each event is also streamed to a
per-task JSONL file at `~/.agentic/logs/<task_id>.jsonl` — readable even if the process crashes
mid-run.

### 2.4 Validation tiers
Hard gates between the LLM steps. Tier 1 runs `ruff` + `mypy` (1 retry allowed). Tier 2 runs
`pytest` (2 retries allowed). Tier 3 escalates to a human and pauses the devbox. All three run
in order, every blueprint; they cannot be disabled.

### 2.5 Task status
`pending` · `running` · `awaiting_review` · `completed` · `escalated` · `failed` · `cancelled`.

### 2.6 Event kinds
Each event has `kind: "action" | "observation"`. Action names include
`ReadFileAction`, `WriteFileAction`, `BashAction`, `AgentDelegateAction`, `HumanInterventionAction`,
`CreatePRAction`, `TaskCreatedAction`, `TaskCompletedAction`. Observation names include
`FileReadObservation`, `FileWriteObservation`, `BashObservation`, `CIObservation`,
`DelegationObservation`, `CreatePRObservation`, `TaskAcceptedObservation`, `ErrorObservation`,
`NotImplementedObservation`.

### 2.7 Permission layer
Before any LLM-emitted `BashAction` executes, the runtime checks it against a 4-step gate:
(1) hard-deny patterns (`rm -rf /`, fork bombs, etc.), (2) allowed-tools fingerprint list
(`ProjectConfig.allowed_tools`), (3) safe-prefix allowlist (read-only commands), (4) shell
injection detection. Unapproved commands escalate via `HumanInterventionAction` instead of
running. Add a fingerprint to `ProjectConfig.allowed_tools` and `/resume` to approve.

### 2.8 Slash commands
Client-side commands dispatched via `POST /commands/{name}`. The gateway registers six
built-in commands: `/help`, `/cost`, `/resume`, `/doctor`, `/compact`, `/config`. Kinds:
`local` (runs on gateway, no LLM), `prompt` (sends a system prompt to the LLM), `jsx`
(portal-owned React component). `/cost` returns live token usage + USD total for any task.

### 2.9 Two-level config
Mirrors Vodale's global/project split. Global config lives at `~/.agentic/config.json`
(theme, log dir, default model, MCP servers). Project config lives at `./.agentic/config.json`
(allowed tools fingerprints, task-specific context, total cost). All writes are atomic
(tempfile + rename). API key handling is unchanged — still `ANTHROPIC_API_KEY` env var.

### 2.10 Tool registry
`tools/registry.py` provides typed metadata (`ToolSpec`) for every Action class:
`is_read_only`, `needs_permissions`, description, one-line summarizer for logs. The permission
gate and log renderer consult the registry rather than special-casing Action types in multiple
places.

---

## 3. Endpoint reference

| Method | Path | Summary |
|---|---|---|
| `POST`   | `/tasks`                     | Submit a new task |
| `GET`    | `/tasks`                     | List tasks |
| `GET`    | `/tasks/{task_id}`           | Task status + summary |
| `DELETE` | `/tasks/{task_id}`           | Cancel a task |
| `POST`   | `/tasks/{task_id}/resume`    | Resume an escalated task |
| `GET`    | `/tasks/{task_id}/events`    | Event stream (tail with `since_seq`) |
| `GET`    | `/tasks/{task_id}/pr`        | PR info once one has been created |
| `GET`    | `/blueprints`                | List registered blueprints |
| `GET`    | `/blueprints/{name}`         | A single blueprint's node list |
| `GET`    | `/agents`                    | List agent metadata |
| `GET`    | `/agents/{name}`             | A single agent's metadata |
| `GET`    | `/commands`                  | List registered slash commands |
| `POST`   | `/commands/{name}`           | Dispatch a slash command |
| `GET`    | `/health`                    | Liveness probe |
| `GET`    | `/health/ready`              | Readiness (tooling + API key) |
| `GET`    | `/docs`                      | Swagger UI (auto) |
| `GET`    | `/redoc`                     | ReDoc (auto) |
| `GET`    | `/openapi.json`              | Raw OpenAPI schema (auto) |

---

## 4. Tasks

### 4.1 `POST /tasks` — submit a task

**Request body:**
```json
{
  "description": "Fix off-by-one in src/pagination.py::calculate_offset",
  "repo_path": "/absolute/path/to/target/repo",
  "branch": "main",
  "blueprint": "bug_fix",
  "metadata": {"ticket_id": "JIRA-1234", "priority": "normal"}
}
```

| Field | Type | Required | Notes |
|---|---|---|---|
| `description` | string | yes | Free-form natural language. |
| `repo_path`   | string | yes | Absolute path on the host; the runtime clones it into a temp devbox workspace. |
| `branch`      | string | no (default `"main"`) | Base branch. |
| `blueprint`   | string | no (default `"bug_fix"`) | One of `bug_fix`, `feature_delivery`, `dependency_upgrade`, `refactor`. |
| `metadata`    | object | no | Arbitrary key/value context (`ticket_id`, `priority`, ...). |

**Response:** `202 Accepted`
```json
{
  "task_id": "task_9c3a1f2b5e77",
  "status": "pending",
  "blueprint": "bug_fix",
  "created_at": "2026-04-11T12:34:56Z",
  "events_url": "/tasks/task_9c3a1f2b5e77/events"
}
```

**curl:**
```bash
curl -X POST http://localhost:8000/tasks \
  -H "Content-Type: application/json" \
  -d '{
    "description": "Fix off-by-one in src/pagination.py::calculate_offset",
    "repo_path": "/tmp/demo-repo",
    "branch": "main",
    "blueprint": "bug_fix",
    "metadata": {"ticket_id": "JIRA-1234"}
  }'
```

**Python (httpx):**
```python
import httpx

client = httpx.Client(base_url="http://localhost:8000")
resp = client.post(
    "/tasks",
    json={
        "description": "Fix off-by-one in src/pagination.py::calculate_offset",
        "repo_path": "/tmp/demo-repo",
        "branch": "main",
        "blueprint": "bug_fix",
        "metadata": {"ticket_id": "JIRA-1234"},
    },
)
resp.raise_for_status()
task = resp.json()
print("Task:", task["task_id"], "→", task["events_url"])
```

---

### 4.2 `GET /tasks` — list tasks

**Query parameters:**
| Name | Type | Notes |
|---|---|---|
| `status_filter` | string | Optional — filter by any of the `TaskStatus` values. |

**Response:**
```json
{
  "tasks": [
    {
      "task_id": "task_9c3a1f2b5e77",
      "status": "running",
      "blueprint": "bug_fix",
      "created_at": "2026-04-11T12:34:56Z"
    }
  ]
}
```

**curl:**
```bash
curl "http://localhost:8000/tasks?status_filter=running"
```

---

### 4.3 `GET /tasks/{task_id}` — task status

**Response:**
```json
{
  "task_id": "task_9c3a1f2b5e77",
  "status": "completed",
  "blueprint": "bug_fix",
  "current_node": "create_pr",
  "events_count": 26,
  "started_at": "2026-04-11T12:34:57Z",
  "completed_at": "2026-04-11T12:36:41Z",
  "pr_url": "https://example.invalid/pull/4711",
  "escalation_reason": null,
  "token_usage": {"input": 18420, "output": 4133}
}
```

**Python polling loop:**
```python
import time
import httpx

client = httpx.Client(base_url="http://localhost:8000")
task_id = "task_9c3a1f2b5e77"

while True:
    r = client.get(f"/tasks/{task_id}").json()
    print(r["status"], "·", r["current_node"], "· events:", r["events_count"])
    if r["status"] in {"completed", "escalated", "failed", "cancelled"}:
        break
    time.sleep(2)

if r["pr_url"]:
    print("PR:", r["pr_url"])
elif r["escalation_reason"]:
    print("Escalated:", r["escalation_reason"])
```

---

### 4.4 `DELETE /tasks/{task_id}` — cancel a task

Terminates a pending/running task. Completed/failed/escalated/cancelled tasks are returned
as-is (idempotent).

```bash
curl -X DELETE http://localhost:8000/tasks/task_9c3a1f2b5e77
# {"task_id":"task_9c3a1f2b5e77","status":"cancelled"}
```

---

### 4.5 `POST /tasks/{task_id}/resume` — resume an escalated task

Relaunches a task that previously escalated to a human. Requires the task to be in the
`escalated` state; returns `409 Conflict` otherwise.

**Request body:**
```json
{"note": "Approved fix; re-run tier 2"}
```

**curl:**
```bash
curl -X POST http://localhost:8000/tasks/task_9c3a1f2b5e77/resume \
  -H "Content-Type: application/json" \
  -d '{"note": "Approved fix; re-run tier 2"}'
```

---

### 4.6 `GET /tasks/{task_id}/pr` — PR info

Returns the stubbed PR URL (v1 is `https://example.invalid/pull/<n>`), branch name, and draft
flag. `null` until the task reaches `create_pr`.

```bash
curl http://localhost:8000/tasks/task_9c3a1f2b5e77/pr
# {"task_id":"task_9c3a1f2b5e77","pr_url":"https://example.invalid/pull/4711","branch":"agentic/task_9c3a1f2b5e77","draft":false}
```

---

## 5. Events

### 5.1 `GET /tasks/{task_id}/events` — stream the event log

**Query parameters:**
| Name | Type | Default | Notes |
|---|---|---|---|
| `since_seq` | int   | 0    | Return only events with `seq >= since_seq` — use this for tailing. |
| `limit`     | int   | 500  | Max events to return (1–5000). |

**Response:**
```json
{
  "task_id": "task_9c3a1f2b5e77",
  "events": [
    {
      "seq": 0,
      "kind": "action",
      "type_name": "TaskCreatedAction",
      "timestamp": "2026-04-11T12:34:56Z",
      "payload": {
        "task_id": "task_9c3a1f2b5e77",
        "description": "Fix off-by-one in src/pagination.py::calculate_offset",
        "blueprint": "bug_fix",
        "repo_path": "/tmp/demo-repo",
        "branch": "main"
      }
    }
  ],
  "next_seq": 1
}
```

**curl — dump the full trace:**
```bash
curl "http://localhost:8000/tasks/task_9c3a1f2b5e77/events?since_seq=0" | jq .
```

**Python — streaming tail:**
```python
import httpx

client = httpx.Client(base_url="http://localhost:8000")
seq = 0
while True:
    data = client.get(f"/tasks/{TASK_ID}/events", params={"since_seq": seq}).json()
    for e in data["events"]:
        print(e["seq"], e["kind"], e["type_name"])
    seq = data["next_seq"]
    # Break when the task is terminal; poll /tasks/{id} alongside.
```

### 5.2 Example event sequence for `bug_fix`

The plan in `Plan.md` §5 describes this exact flow. A successful run emits roughly:

```
seq  kind          type_name
---  ------------  -------------------------
  0  action        TaskCreatedAction
  1  observation   TaskAcceptedObservation
  2  action        AgentDelegateAction        (planning → coding)
  3  action        WriteFileAction            (delegated coding turn)
  4  observation   FileWriteObservation
  5  observation   DelegationObservation
  6  action        TaskCompletedAction        (planning node terminal)
  7  action        BashAction "ruff check ."
  8  observation   BashObservation
  9  observation   CIObservation tier=1 ok
 10  action        BashAction "mypy ..."
 11  observation   BashObservation
 12  observation   CIObservation tier=1 ok
 13  action        BashAction "pytest -x -q"
 14  observation   BashObservation
 15  observation   CIObservation tier=2 ok
 16  action        CreatePRAction
 17  observation   CreatePRObservation
 18  action        TaskCompletedAction        (orchestrator)
```

A failing run that exhausts the tier-2 retry budget replaces entries 16+ with
`HumanInterventionAction` and the devbox stays paused (see CLAUDE.md §4).

---

## 6. Slash commands

### 6.1 `GET /commands` — list available commands

```bash
curl http://localhost:8000/commands
```
```json
{
  "commands": [
    {"name": "help",    "kind": "local", "description": "List available slash commands"},
    {"name": "cost",    "kind": "local", "description": "Show token + USD cost for a task"},
    {"name": "resume",  "kind": "local", "description": "Relaunch an escalated task"},
    {"name": "doctor",  "kind": "local", "description": "Check framework health"},
    {"name": "compact", "kind": "local", "description": "Mark event stream for summarization"},
    {"name": "config",  "kind": "jsx",   "description": "Open the portal config editor"}
  ]
}
```

### 6.2 `POST /commands/{name}` — dispatch a command

**Request body:**
```json
{"task_id": "task_9c3a1f2b5e77", "args": {}}
```

`task_id` is required for `/cost`, `/resume`, and `/compact`. Optional for `/help` and `/doctor`.

**curl — cost report:**
```bash
curl -X POST http://localhost:8000/commands/cost \
  -H "Content-Type: application/json" \
  -d '{"task_id": "task_9c3a1f2b5e77"}'
```
```json
{
  "ok": true,
  "kind": "local",
  "data": {
    "task_id": "task_9c3a1f2b5e77",
    "model": "claude-sonnet-4-6",
    "usage": {"input_tokens": 18420, "output_tokens": 4133},
    "usd": 0.1178,
    "warning": null
  },
  "message": null
}
```

**curl — health check:**
```bash
curl -X POST http://localhost:8000/commands/doctor -d '{}'
```

**curl — resume escalated task:**
```bash
curl -X POST http://localhost:8000/commands/resume \
  -H "Content-Type: application/json" \
  -d '{"task_id": "task_9c3a1f2b5e77"}'
```

**Command reference:**

| Name | Requires `task_id` | Description |
|---|---|---|
| `help`    | no  | Lists all registered commands with kind + description |
| `cost`    | yes | Returns model, input/output token counts, USD total, and a cost warning if above $5 |
| `resume`  | yes | Validates task is `escalated`, clears error, relaunches background thread |
| `doctor`  | no  | Reports Python version, `ruff`/`mypy`/`pytest`/`git` availability, global config path |
| `compact` | yes | Posts a `HumanInterventionAction(tier=0)` marker; the next agent turn summarizes the event stream |
| `config`  | no  | JSX command — gateway returns `kind: "jsx"` and the portal renders its config editor component |

---

## 7. Blueprints

### 7.1 `GET /blueprints`
```bash
curl http://localhost:8000/blueprints
```
```json
{
  "blueprints": [
    {
      "name": "bug_fix",
      "description": "Analyze → code → lint → test → escalate/PR. 1 lint retry, 2 test retries.",
      "nodes": ["analyze","verify_files","code","lint","fix_lint","test","fix_tests","escalation_gate","create_pr"]
    },
    {"name": "feature_delivery", "description": "...", "nodes": [...]},
    {"name": "dependency_upgrade", "description": "...", "nodes": [...]},
    {"name": "refactor", "description": "...", "nodes": [...]}
  ]
}
```

### 7.2 `GET /blueprints/{name}`
```bash
curl http://localhost:8000/blueprints/bug_fix
```

---

## 8. Agents

### 8.1 `GET /agents`
```bash
curl http://localhost:8000/agents
```
```json
{
  "agents": [
    {"name": "planning_agent", "description": "Analyzes the task and produces an initial plan.", "model": "claude-opus-4-6"},
    {"name": "coding_agent",   "description": "Writes files, runs commands, and fixes failing checks.", "model": "claude-sonnet-4-6"},
    {"name": "review_agent",   "description": "Drafts the PR title and body, then returns CreatePRAction.", "model": "claude-sonnet-4-6"},
    {"name": "codeact_agent",  "description": "Generalist agent — deferred to v2.", "model": "claude-sonnet-4-6"},
    {"name": "browser_agent",  "description": "Web research agent — deferred to v2.", "model": "claude-sonnet-4-6"}
  ]
}
```

### 8.2 `GET /agents/{name}`
```bash
curl http://localhost:8000/agents/coding_agent
```

---

## 9. Health and readiness

### 9.1 `GET /health`
```bash
curl http://localhost:8000/health
# {"status":"ok"}
```

### 9.2 `GET /health/ready`
Verifies that the validation toolchain is installed and that an Anthropic API key is set.
Returns `"ready"` if all checks pass, `"degraded"` otherwise. This endpoint never returns a
non-2xx HTTP status — inspect `checks` to decide.

```bash
curl http://localhost:8000/health/ready
```
```json
{
  "status": "ready",
  "checks": {
    "anthropic_api_key": true,
    "ruff_installed": true,
    "mypy_installed": true,
    "pytest_installed": true,
    "git_installed": true
  },
  "details": {
    "anthropic_api_key": "present",
    "ruff_installed": "present",
    "mypy_installed": "present",
    "pytest_installed": "present",
    "git_installed": "present"
  }
}
```

---

## 10. Error codes

| Code | When |
|---|---|
| `202` | `POST /tasks` accepted the task; execution is async. |
| `400` | Invalid request body (Pydantic validation error). |
| `404` | Unknown `task_id`, `blueprint`, or `agent`. |
| `409` | Resume attempted on a task that is not in the `escalated` state. |
| `422` | FastAPI body validation error (same payload as `400`, different phase). |
| `500` | Runtime error during task execution — see the `error` field in the task record and the corresponding `ErrorObservation` in the event stream. |

FastAPI wraps validation errors in its standard shape:
```json
{"detail": [{"loc": ["body", "repo_path"], "msg": "Field required", "type": "missing"}]}
```

---

## 11. End-to-end example

Submit a task, poll for completion, print the final event trace, and collect the PR URL.

```python
"""run_bug_fix.py — end-to-end demo against a local repo."""

import time

import httpx

GATEWAY = "http://localhost:8000"
REPO = "/tmp/demo-repo"   # must exist and contain the buggy file

with httpx.Client(base_url=GATEWAY, timeout=30.0) as client:
    # 1. Readiness
    ready = client.get("/health/ready").json()
    assert ready["checks"]["anthropic_api_key"], "export ANTHROPIC_API_KEY first"
    assert ready["checks"]["ruff_installed"], "pip install ruff"

    # 2. Submit
    r = client.post(
        "/tasks",
        json={
            "description": "Fix off-by-one in src/pagination.py::calculate_offset",
            "repo_path": REPO,
            "branch": "main",
            "blueprint": "bug_fix",
            "metadata": {"ticket_id": "JIRA-1234"},
        },
    )
    r.raise_for_status()
    task_id = r.json()["task_id"]
    print("Submitted:", task_id)

    # 3. Poll status
    terminal = {"completed", "escalated", "failed", "cancelled"}
    while True:
        status = client.get(f"/tasks/{task_id}").json()
        print(f"  status={status['status']:10s} node={status['current_node']}")
        if status["status"] in terminal:
            break
        time.sleep(2)

    # 4. Dump the trace
    events = client.get(f"/tasks/{task_id}/events").json()["events"]
    for e in events:
        print(f"  [{e['seq']:>3}] {e['kind']:11s} {e['type_name']}")

    # 5. PR info
    if status["status"] == "completed":
        pr = client.get(f"/tasks/{task_id}/pr").json()
        print("PR:", pr["pr_url"], "on branch", pr["branch"])
    elif status["status"] == "escalated":
        print("Escalated:", status["escalation_reason"])
```

Expected tail of the output for a clean run:

```
Submitted: task_9c3a1f2b5e77
  status=pending    node=None
  status=running    node=code
  status=running    node=test
  status=running    node=create_pr
  status=completed  node=create_pr
  [  0] action      TaskCreatedAction
  [  1] observation TaskAcceptedObservation
  ...
  [ 16] action      CreatePRAction
  [ 17] observation CreatePRObservation
PR: https://example.invalid/pull/4711 on branch agentic/task_9c3a1f2b5e77
```

---

## 12. Notes on v1 stubs

The following surfaces are intentionally stubbed in v1 — the endpoints still work, but the
values you see are deterministic placeholders. Upgrading each is a drop-in behind its
existing abstraction (nothing in this doc changes).

- **PR creation** returns `https://example.invalid/pull/<n>` — real GitLab/GitHub integration
  ships via `tools/mcp_servers/gitlab_mcp` in v2.
- **Runtime** is `LocalDevbox` (subprocess, no network isolation). `DockerDevbox` drops in
  behind the `Devbox` ABC.
- **Vector store** is in-memory cosine similarity with a hash-bucket embedder. Real embeddings
  can be toggled with `EMBEDDING_PROVIDER=anthropic|openai`; Qdrant backend is a v2 add-on.
- **MCP servers** — `StubMCPClient` is still the default for the six configured servers
  (GitLab, Jira, Slack, AWS, Kubernetes, Terraform). `StdioMCPClient` in
  `tools/mcp_servers/stdio_client.py` is a fully functional stdio JSON-RPC 2.0 client; wire
  it up in `get_mcp_client()` by passing an `MCPServerConfig(transport="stdio", ...)`.
- **Observability** writes to stdout unless `LANGSMITH_API_KEY` or `OTEL_EXPORTER_OTLP_ENDPOINT`
  is set.
- **Cost tracking** is live (not stubbed) — `GET /commands/cost` reports real per-task USD
  totals using the rate table in `observability/cost_calculator.py`. A warning is emitted once
  when a task crosses the $5.00 threshold.
- **JSONL event log** is live — every append to the event stream is streamed to
  `~/.agentic/logs/<task_id>.jsonl`. Readable with any JSON-Lines tool even after a crash.

See `CLAUDE.md §3` for the target architecture and the open-source projects each module draws
from (OpenDevin, Stripe Minions, Vodale).
