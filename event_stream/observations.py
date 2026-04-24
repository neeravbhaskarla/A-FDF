"""Typed Observation models (CLAUDE.md §3.2).

An Observation is what the runtime produces when it executes an Action.
Agents read Observations from the event stream to decide their next move.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal, Union

from pydantic import BaseModel, ConfigDict, Field


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Observation(BaseModel):
    model_config = ConfigDict(frozen=False, extra="forbid")

    kind: str = Field(..., description="Discriminator")
    source: str = Field("runtime", description="Origin of the observation")
    timestamp: datetime = Field(default_factory=_utcnow)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @property
    def type_name(self) -> str:
        return self.__class__.__name__


# --- Filesystem ---------------------------------------------------------------

class FileReadObservation(Observation):
    kind: Literal["file_read"] = "file_read"
    path: str
    content: str
    exists: bool = True


class FileWriteObservation(Observation):
    kind: Literal["file_write"] = "file_write"
    path: str
    bytes_written: int
    created: bool = False


# --- Shell / compute ----------------------------------------------------------

class BashObservation(Observation):
    kind: Literal["bash"] = "bash"
    command: str
    exit_code: int
    stdout: str
    stderr: str
    duration_sec: float = 0.0


# --- Web ---------------------------------------------------------------------

class BrowserObservation(Observation):
    kind: Literal["browser"] = "browser"
    url: str
    status_code: int
    content: str


# --- Validation / CI ---------------------------------------------------------

class CIObservation(Observation):
    """Emitted by validation gates (tier 1 / tier 2)."""

    kind: Literal["ci"] = "ci"
    tier: int
    passed: bool
    tool: str
    details: str = ""
    duration_sec: float = 0.0
    attempt: int = 1


# --- Delegation --------------------------------------------------------------

class DelegationObservation(Observation):
    kind: Literal["delegation"] = "delegation"
    target: str
    result: dict[str, Any] = Field(default_factory=dict)
    events_count: int = 0


# --- Delivery ----------------------------------------------------------------

class CreatePRObservation(Observation):
    kind: Literal["create_pr"] = "create_pr"
    url: str
    number: int | None = None
    branch: str
    draft: bool = False


class LocalDeliveryObservation(Observation):
    kind: Literal["local_delivery"] = "local_delivery"
    destination: str
    files_copied: list[str] = Field(default_factory=list)
    bytes_copied: int = 0
    manifest_path: str | None = None


# --- Lifecycle ---------------------------------------------------------------

class TaskAcceptedObservation(Observation):
    kind: Literal["task_accepted"] = "task_accepted"
    task_id: str
    accepted_at: datetime = Field(default_factory=_utcnow)


# --- Errors / fallbacks ------------------------------------------------------

class ErrorObservation(Observation):
    kind: Literal["error"] = "error"
    message: str
    error_type: str = "RuntimeError"
    retryable: bool = False


class NotImplementedObservation(Observation):
    """Placeholder used by stubbed runtimes / MCP servers."""

    kind: Literal["not_implemented"] = "not_implemented"
    reason: str
    hint: str = "This surface is stubbed in v1. See CLAUDE.md §3 for the target implementation."


from event_stream.observations_java import (  # noqa: E402  (import after base class)
    AcrTagLookupObservation,
    CveFinding,
    GitlabCiLintObservation,
    MavenObservation,
    OwaspDepCheckObservation,
    PomBumpObservation,
    TerraformObservation,
    TrivyFinding,
    TrivyObservation,
)

AnyObservation = Union[
    FileReadObservation,
    FileWriteObservation,
    BashObservation,
    BrowserObservation,
    CIObservation,
    DelegationObservation,
    CreatePRObservation,
    LocalDeliveryObservation,
    TaskAcceptedObservation,
    ErrorObservation,
    NotImplementedObservation,
    MavenObservation,
    PomBumpObservation,
    TrivyObservation,
    OwaspDepCheckObservation,
    TerraformObservation,
    GitlabCiLintObservation,
    AcrTagLookupObservation,
]

__all__ = [
    "AcrTagLookupObservation",
    "AnyObservation",
    "BashObservation",
    "BrowserObservation",
    "CIObservation",
    "CreatePRObservation",
    "CveFinding",
    "DelegationObservation",
    "ErrorObservation",
    "FileReadObservation",
    "FileWriteObservation",
    "GitlabCiLintObservation",
    "LocalDeliveryObservation",
    "MavenObservation",
    "NotImplementedObservation",
    "Observation",
    "OwaspDepCheckObservation",
    "PomBumpObservation",
    "TaskAcceptedObservation",
    "TerraformObservation",
    "TrivyFinding",
    "TrivyObservation",
]
