"""FastAPI application factory (CLAUDE.md §3.1).

Usage:
    uvicorn gateway.app:app --reload --port 8000
"""

from __future__ import annotations

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

load_dotenv()

from gateway.routes import agents, blueprints, events, health, tasks  # noqa: E402
from gateway.task_runner import TaskRunner, TaskStore  # noqa: E402


def create_app() -> FastAPI:
    app = FastAPI(
        title="Enterprise Agentic SDLC Framework",
        version="0.1.0",
        description=(
            "Autonomous AI-driven SDLC delivery framework — v1 backend.\n\n"
            "See docs/API.md for curl + Python usage examples. "
            "The architecture is documented in CLAUDE.md §3."
        ),
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:3000"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.state.store = TaskStore()
    app.state.runner = TaskRunner(app.state.store)

    app.include_router(tasks.router)
    app.include_router(events.router)
    app.include_router(blueprints.router)
    app.include_router(agents.router)
    app.include_router(health.router)

    return app


app = create_app()
