# Portal

Developer UI for the Enterprise Agentic SDLC Framework. Read-projection of
the event stream exposed by `gateway/` — submit tasks, live-tail agent
actions, act on Tier-3 escalations.

## Stack

Next.js 15 (App Router) · React 19 · TypeScript · Tailwind · shadcn/ui ·
TanStack Query · reactflow · Biome.

## Development

```bash
# 1. Backend (separate shell, repo root)
uvicorn gateway.app:app --reload --port 8000

# 2. Portal
cd portal
cp .env.local.example .env.local
npm install
npm run dev          # http://localhost:3000
```

The portal polls the gateway — no WebSocket / SSE yet. CORS must be enabled
on the FastAPI app for `http://localhost:3000`.

## Regenerating API types

```bash
npm run gen:types    # writes lib/api/generated.ts from /openapi.json
```

Re-run after editing `gateway/models.py` or the Pydantic schemas in
`event_stream/`. The generated file is committed so the portal builds
without a running backend.

## Layout

- `app/tasks` — inbox, submit form, task-detail (three-panel live view)
- `app/escalations` — Tier-3 queue with Resume action
- `app/blueprints`, `app/agents` — read-only registries
- `components/events/` — typed renderers, one file per Action/Observation
- `lib/api/` — thin fetch wrappers keyed by the generated types
- `lib/hooks/` — TanStack Query hooks (polling lives here)
