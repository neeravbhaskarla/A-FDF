# Enterprise Agentic SDLC Framework

An autonomous AI-driven SDLC delivery framework. Submit a task, and specialist agents write
the code, run tests, and open a pull request — with a human only in the loop at final review.

This is the **v1 backend**, faithful to `CLAUDE.md §3`. No frontend.

Influences:
- **OpenDevin / OpenHands** — append-only event stream + agent runtime + sandbox isolation
- **Stripe Minions** — blueprints alternating LLM steps with deterministic gates, directory-scoped rules, 3-tier validation
- **Enterprise coding agent patterns** — code intelligence service + pluggable MCP tool layer

---

## Quickstart

```bash
# 1. Dependencies
pip install -r requirements.txt

# 2. API key (optional — without it the gateway degrades to a stub LLM client)
export ANTHROPIC_API_KEY=sk-ant-...

# 3. Run the gateway
uvicorn gateway.app:app --reload --port 8000
# Swagger UI at http://localhost:8000/docs
```

Submit a task:
```bash
curl -X POST http://localhost:8000/tasks \
  -H "Content-Type: application/json" \
  -d '{
    "description": "Fix off-by-one in src/pagination.py::calculate_offset",
    "repo_path": "/absolute/path/to/target/repo",
    "branch": "main",
    "blueprint": "bug_fix",
    "metadata": {"ticket_id": "JIRA-1234"}
  }'
```

For every endpoint + curl / Python example, see **[`docs/API.md`](docs/API.md)**.

---

## Architecture (high-level)

```
┌────────────────────────────────────────────────────────────────────────────┐
│                          gateway/  (FastAPI)                               │
│  POST /tasks → TaskRunner (background thread) → blueprint graph             │
└──────────────────────┬─────────────────────────────────────────────────────┘
                       │
                       ▼
┌──────────────────────────────────────────┐       ┌──────────────────────┐
│  orchestrator/  (blueprint graphs)       │──────▶│  agent_hub/          │
│  bug_fix · feature_delivery · refactor   │       │  planning / coding / │
│  · dependency_upgrade                    │       │  review (stubs: code │
│  LLM nodes  ⇄  deterministic gates       │       │  act, browser)       │
└──────────────────────┬───────────────────┘       └──────────┬───────────┘
                       │                                      │
                       ▼                                      │
┌──────────────────────────────────────────┐                  │
│  event_stream/  (append-only log)        │◀─────────────────┘
│  typed Action / Observation events       │
└──────────────────────┬───────────────────┘
                       │
                       ▼
┌──────────────────────────────────────────┐
│  runtime/  (LocalDevbox, subprocess)     │
│  bash / file / PR stub handlers           │
└──────────────────────┬───────────────────┘
                       │
                       ▼
┌──────────────────────────────────────────┐
│  validation/  (tier1/2/3 gates)          │
│  ruff + mypy  →  pytest  →  escalate     │
└──────────────────────────────────────────┘
```

Other modules:
- `code_intelligence/` — parser / chunker / hash-bucket embedder / in-memory vector store / rules loader
- `memory/` — short-term (LangGraph state) + long-term stub
- `llm/` — pluggable LLM client (`AnthropicClient` + `StubLLMClient`)
- `observability/` — structlog tracer + per-task token counter
- `tools/agent_skills/` — file/shell/git/search primitives (return Actions, never execute)
- `tools/mcp_servers/` — stub MCP client registry

---

## Project layout

```
.
├── agent_hub/            ← agents (all implement BaseAgent.step)
├── orchestrator/         ← blueprint graphs + escalation
├── event_stream/         ← typed Action/Observation + EventStream
├── runtime/              ← Devbox ABC + LocalDevbox
├── validation/           ← tier1_static, tier2_tests, tier3_escalate
├── code_intelligence/    ← indexer + parser + embedder + rules_loader
├── tools/                ← agent_skills + mcp_servers (stub)
├── memory/               ← short-term + long-term stub
├── llm/                  ← LLMClient ABC + Anthropic + Stub
├── gateway/              ← FastAPI app + routes
├── observability/        ← tracer + token counter
├── tests/                ← unit + integration (StubLLM)
├── infra/                ← docker-compose (v2)
├── docs/API.md           ← API reference (main deliverable)
└── CLAUDE.md             ← architecture spec
```

Every file is <400 lines per `CLAUDE.md §11`.

---

## Running tests

```bash
# Unit tests — no external services needed.
pytest tests/unit -q

# Integration tests — require ruff and pytest on PATH.
pytest tests/integration -q
```

The integration test exercises the full `bug_fix` blueprint against a fixture repo using a
`StubLLMClient` — no Anthropic API key required.

---

## Environment variables

| Name | Purpose | Default |
|---|---|---|
| `ANTHROPIC_API_KEY` | Enables the real `AnthropicClient`; without it the gateway falls back to `StubLLMClient`. | unset |
| `LLM_CONFIG_PATH` | Override the `config/llm.yaml` path read by `llm.config`. | `config/llm.yaml` |
| `EMBEDDING_PROVIDER` | `anthropic` or `openai` to use real embeddings; otherwise the hash-bucket fallback is used. | unset |
| `LANGSMITH_API_KEY` | Enables LangSmith trace export (stdout otherwise). | unset |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | Enables OTel export. | unset |

---

## Known v1 limitations

Everything below is documented in `CLAUDE.md §3` as stubbed in v1:

- `LocalDevbox` runs subprocesses on the host. **Not safe against malicious agent output.**
  Replace with `DockerDevbox` behind the same ABC before any shared deployment.
- PR creation returns `https://example.invalid/pull/<n>`. Real GitLab/GitHub integration via
  `tools/mcp_servers/gitlab_mcp` is v2.
- Parser is Python `ast` only — non-Python repos index nothing.
- Vector store is in-memory; hash-bucket embedder by default.
- MCP servers return `NotImplementedObservation`.
- No authentication on the gateway. Add OAuth / API-key middleware before exposing it.
- Webhook intake (Slack/Jira/GitHub) is deferred — v1 only has the REST API.

---

## Further reading

- `docs/API.md` — **API reference** with curl + Python examples for every endpoint
- `CLAUDE.md` — full architectural spec
- `Plan.md` — notes on Stripe Minions (the inspiration)
- `reading_materials/OpenHandsRepo.md` — OpenHands reading order
- `assets/final_arch_image.png` — target architecture diagram
