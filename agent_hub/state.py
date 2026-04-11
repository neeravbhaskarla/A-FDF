"""AgentState and TaskMetadata (CLAUDE.md §3.3)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

from event_stream.stream import EventStream


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class TaskMetadata:
    task_id: str
    description: str
    blueprint: str
    repo_path: str                 # path on the host (cloned into the devbox)
    branch: str = "main"
    workspace_path: Optional[str] = None   # devbox-scoped path (set by SandboxManager)
    ticket_id: Optional[str] = None
    priority: str = "normal"
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class RetryCounters:
    """Enforces the 1/2-retry caps from CLAUDE.md §4."""

    tier1_attempts: int = 0
    tier2_attempts: int = 0

    @property
    def tier1_budget_exhausted(self) -> bool:
        return self.tier1_attempts >= 2   # 1 initial + 1 retry

    @property
    def tier2_budget_exhausted(self) -> bool:
        return self.tier2_attempts >= 3   # 1 initial + 2 retries


@dataclass
class AgentState:
    """All the context an agent sees in step().

    - ``events``: the append-only event stream (full history is visible)
    - ``task``: the original task description
    - ``metadata``: repo_path, branch, ticket_id, etc.
    - ``current_node``: the graph node currently executing (for observability)
    - ``retries``: hard retry counters enforced by validation gates
    """

    task: str
    metadata: TaskMetadata
    events: EventStream
    current_node: Optional[str] = None
    retries: RetryCounters = field(default_factory=RetryCounters)
    scratch: dict[str, Any] = field(default_factory=dict)
    started_at: datetime = field(default_factory=_utcnow)

    @property
    def task_id(self) -> str:
        return self.metadata.task_id
