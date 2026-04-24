"""GitLab MCP client (CLAUDE.md §6).

v1 is a schema-validating stub: every method validates its params with
pydantic, then returns a :class:`NotImplementedObservation`. The schema
validation is the point — downstream blueprints fail fast on malformed
calls instead of discovering the wrong payload shape when the real v2
client ships.

v1 callers interact with GitLab by emitting a ``LocalDeliveryAction``
instead. This module exists so the v2 cutover is a one-file swap.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from event_stream.observations import ErrorObservation, NotImplementedObservation, Observation
from tools.mcp_servers.base import MCPClient


class CreateMRParams(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project_id: str
    source_branch: str
    target_branch: str = "main"
    title: str
    description: str = ""
    labels: list[str] = Field(default_factory=list)
    reviewer_ids: list[int] = Field(default_factory=list)
    draft: bool = False


class TriggerPipelineParams(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project_id: str
    ref: str
    variables: dict[str, str] = Field(default_factory=dict)


class GetPipelineStatusParams(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project_id: str
    pipeline_id: int


class CommentMRParams(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project_id: str
    mr_iid: int
    body: str
    internal: bool = False


_METHODS: dict[str, type[BaseModel]] = {
    "create_mr": CreateMRParams,
    "trigger_pipeline": TriggerPipelineParams,
    "get_pipeline_status": GetPipelineStatusParams,
    "comment_mr": CommentMRParams,
}

Method = Literal["create_mr", "trigger_pipeline", "get_pipeline_status", "comment_mr"]


class GitlabMCPClient(MCPClient):
    """Schema-validating stub for the GitLab MCP surface."""

    name = "gitlab_mcp"

    def call(self, method: str, params: dict[str, Any] | None = None) -> Observation:
        schema = _METHODS.get(method)
        if schema is None:
            return ErrorObservation(
                message=(
                    f"Unknown gitlab_mcp method {method!r}. "
                    f"Supported: {sorted(_METHODS)}"
                ),
                error_type="UnknownMCPMethod",
                retryable=False,
                source="mcp:gitlab_mcp",
            )
        try:
            schema.model_validate(params or {})
        except ValidationError as exc:
            return ErrorObservation(
                message=f"gitlab_mcp.{method} param validation failed: {exc.errors()}",
                error_type="MCPParamValidation",
                retryable=False,
                source="mcp:gitlab_mcp",
            )
        return NotImplementedObservation(
            reason=f"gitlab_mcp.{method} is stubbed in v1 — use LocalDeliveryAction instead.",
            hint="Real client lands in v2 behind the same (schema-validated) surface.",
            source="mcp:gitlab_mcp",
        )
