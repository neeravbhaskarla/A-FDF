"""Slash-command HTTP route.

Exposes ``POST /commands/{name}`` for the portal (and curl) to invoke the
local + prompt commands registered in ``gateway.commands``. JSX commands
are portal-owned — this endpoint just advertises them.
"""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from gateway.commands import REGISTRY, SlashContext, SlashResult, dispatch

router = APIRouter(tags=["commands"])


class CommandRequest(BaseModel):
    task_id: Optional[str] = None
    args: dict[str, Any] = Field(default_factory=dict)


class CommandResponse(BaseModel):
    ok: bool
    kind: str
    data: dict[str, Any] = Field(default_factory=dict)
    message: Optional[str] = None

    @classmethod
    def from_result(cls, result: SlashResult) -> CommandResponse:
        return cls(ok=result.ok, kind=result.kind, data=result.data, message=result.message)


@router.get("/commands", summary="List registered slash commands")
def list_commands() -> dict[str, Any]:
    return {
        "commands": [
            {"name": c.name, "kind": c.kind, "description": c.description}
            for c in REGISTRY.values()
        ]
    }


@router.post(
    "/commands/{name}",
    response_model=CommandResponse,
    summary="Dispatch a slash command",
)
def run_command(name: str, body: CommandRequest, request: Request) -> CommandResponse:
    ctx = SlashContext(
        store=request.app.state.store,
        runner=request.app.state.runner,
        tokens=request.app.state.runner.token_counter(),
        costs=request.app.state.costs,
        task_id=body.task_id,
        args=body.args,
    )
    return CommandResponse.from_result(dispatch(name, ctx))
