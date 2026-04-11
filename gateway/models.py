"""Request and response Pydantic models for the gateway."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

BlueprintName = Literal["bug_fix", "feature_delivery", "dependency_upgrade", "refactor"]

TaskStatusName = Literal[
    "pending",
    "running",
    "awaiting_review",
    "completed",
    "escalated",
    "failed",
    "cancelled",
]


DeliveryMode = Literal["pr", "local_folder"]


class DeliveryConfig(BaseModel):
    mode: DeliveryMode = "pr"
    destination: str | None = Field(
        None,
        description="Host path to copy the workspace into. Required when mode='local_folder'.",
    )
    overwrite: bool = Field(
        False, description="If true, a non-empty destination folder is replaced."
    )


class TaskCreateRequest(BaseModel):
    description: str = Field(..., description="Natural-language task description.")
    repo_path: str = Field(..., description="Absolute path to the source repo on the host.")
    branch: str = Field("main", description="Branch to base the change on.")
    blueprint: BlueprintName = Field("bug_fix", description="Which blueprint to run.")
    metadata: dict[str, Any] = Field(default_factory=dict)
    delivery: DeliveryConfig = Field(default_factory=DeliveryConfig)


class TaskCreateResponse(BaseModel):
    task_id: str
    status: Literal["pending"] = "pending"
    blueprint: BlueprintName
    created_at: datetime
    events_url: str


class TaskStatusResponse(BaseModel):
    task_id: str
    status: TaskStatusName
    blueprint: BlueprintName
    current_node: str | None
    events_count: int
    started_at: datetime | None
    completed_at: datetime | None
    pr_url: str | None
    delivery_mode: DeliveryMode = "pr"
    local_delivery_path: str | None = None
    escalation_reason: str | None
    token_usage: dict[str, int]


class EventEnvelope(BaseModel):
    seq: int
    kind: Literal["action", "observation"]
    type_name: str
    timestamp: datetime
    payload: dict[str, Any]


class EventsResponse(BaseModel):
    task_id: str
    events: list[EventEnvelope]
    next_seq: int


class TaskListEntry(BaseModel):
    task_id: str
    status: TaskStatusName
    blueprint: BlueprintName
    created_at: datetime


class TaskListResponse(BaseModel):
    tasks: list[TaskListEntry]


class BlueprintInfo(BaseModel):
    name: str
    description: str
    nodes: list[str]


class BlueprintsResponse(BaseModel):
    blueprints: list[BlueprintInfo]


class AgentInfo(BaseModel):
    name: str
    description: str
    model: str


class AgentsResponse(BaseModel):
    agents: list[AgentInfo]


class ResumeRequest(BaseModel):
    note: str | None = None


class PRInfoResponse(BaseModel):
    task_id: str
    pr_url: str | None
    branch: str | None
    draft: bool = False


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"


class ReadinessResponse(BaseModel):
    status: Literal["ready", "degraded"]
    checks: dict[str, bool]
    details: dict[str, str] = Field(default_factory=dict)
