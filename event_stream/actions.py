"""Typed Action models (CLAUDE.md §3.2).

Agents return exactly one Action per step(). The runtime executes it and
appends the resulting Observation to the event stream. Never pass raw
strings across this boundary — always use a concrete Action subclass.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal, Union

from pydantic import BaseModel, ConfigDict, Field


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Action(BaseModel):
    """Base class for every Action. Concrete subclasses set ``kind``."""

    model_config = ConfigDict(frozen=False, extra="forbid")

    kind: str = Field(..., description="Discriminator; concrete subclasses set this.")
    source: str = Field("agent", description="Origin (agent name, 'gateway', 'orchestrator', ...).")
    timestamp: datetime = Field(default_factory=_utcnow)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @property
    def type_name(self) -> str:
        return self.__class__.__name__


# --- Filesystem ---------------------------------------------------------------

class ReadFileAction(Action):
    kind: Literal["read_file"] = "read_file"
    path: str
    start_line: int | None = None
    end_line: int | None = None


class WriteFileAction(Action):
    kind: Literal["write_file"] = "write_file"
    path: str
    content: str
    create_dirs: bool = True


# --- Shell / compute ----------------------------------------------------------

class BashAction(Action):
    kind: Literal["bash"] = "bash"
    command: str
    timeout: float = 30.0
    cwd: str | None = None  # resolved relative to devbox workspace


class IPythonAction(Action):
    kind: Literal["ipython"] = "ipython"
    code: str
    timeout: float = 30.0


# --- Web ---------------------------------------------------------------------

class BrowseAction(Action):
    kind: Literal["browse"] = "browse"
    url: str
    selector: str | None = None


# --- Delegation + control flow -----------------------------------------------

class AgentDelegateAction(Action):
    kind: Literal["agent_delegate"] = "agent_delegate"
    target: str = Field(..., description="Name of the agent to delegate to")
    subtask: str
    inputs: dict[str, Any] = Field(default_factory=dict)


class HumanInterventionAction(Action):
    kind: Literal["human_intervention"] = "human_intervention"
    reason: str
    tier: int = 3
    context: dict[str, Any] = Field(default_factory=dict)


# --- Delivery ----------------------------------------------------------------

class CreatePRAction(Action):
    kind: Literal["create_pr"] = "create_pr"
    title: str
    body: str
    branch: str
    base: str = "main"
    draft: bool = False


class LocalDeliveryAction(Action):
    """Copy the workspace out to a host folder instead of opening a PR.

    Use this for offline workflows where the task target is an empty folder
    and the user wants the generated files dropped there verbatim.
    """

    kind: Literal["local_delivery"] = "local_delivery"
    destination: str
    title: str
    body: str
    overwrite: bool = False


# --- Task lifecycle (used by the gateway/orchestrator) ------------------------

class TaskCreatedAction(Action):
    kind: Literal["task_created"] = "task_created"
    task_id: str
    description: str
    blueprint: str
    repo_path: str
    branch: str


class TaskCompletedAction(Action):
    kind: Literal["task_completed"] = "task_completed"
    task_id: str
    outcome: Literal["completed", "escalated", "failed", "cancelled"]
    pr_url: str | None = None


from event_stream.actions_java import (  # noqa: E402  (import after base class)
    AcrTagLookupAction,
    GitlabCiLintAction,
    MavenAction,
    OwaspDepCheckAction,
    PomBumpAction,
    TerraformAction,
    TrivyScanAction,
)

AnyAction = Union[
    ReadFileAction,
    WriteFileAction,
    BashAction,
    IPythonAction,
    BrowseAction,
    AgentDelegateAction,
    HumanInterventionAction,
    CreatePRAction,
    LocalDeliveryAction,
    TaskCreatedAction,
    TaskCompletedAction,
    MavenAction,
    PomBumpAction,
    TrivyScanAction,
    OwaspDepCheckAction,
    TerraformAction,
    GitlabCiLintAction,
    AcrTagLookupAction,
]
