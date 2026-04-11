"""Task runner — drives a blueprint graph to completion in a background thread.

v1 uses Python's threading + an in-memory TaskStore. No Celery/Redis.
"""

from __future__ import annotations

import os
import threading
import traceback
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

from agent_hub.base_agent import BaseAgent
from agent_hub.browser_agent import BrowserAgent
from agent_hub.codeact_agent import CodeActAgent
from agent_hub.coding_agent import CodingAgent
from agent_hub.planning_agent import PlanningAgent
from agent_hub.review_agent import ReviewAgent
from agent_hub.state import AgentState, TaskMetadata
from config.loader import GlobalConfig, load_global
from event_stream.actions import (
    HumanInterventionAction,
    TaskCompletedAction,
    TaskCreatedAction,
)
from event_stream.observations import (
    CreatePRObservation,
    LocalDeliveryObservation,
    TaskAcceptedObservation,
)
from event_stream.stream import EventStream
from gateway.models import BlueprintName, TaskStatusName
from llm.client import AnthropicClient, LLMClient, StubLLMClient
from observability.jsonl_logger import JsonlLogger
from observability.token_counter import TokenCounter
from observability.tracer import get_tracer
from orchestrator import get_blueprint
from orchestrator.blueprints._common import BlueprintContext
from runtime.sandbox_manager import SandboxManager


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class TaskRecord:
    task_id: str
    description: str
    blueprint: BlueprintName
    repo_path: str
    branch: str
    metadata: dict[str, Any]
    events: EventStream

    status: TaskStatusName = "pending"
    current_node: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    pr_url: Optional[str] = None
    pr_branch: Optional[str] = None
    pr_draft: bool = False
    delivery_mode: str = "pr"
    local_delivery_path: Optional[str] = None
    escalation_reason: Optional[str] = None
    error: Optional[str] = None
    created_at: datetime = field(default_factory=_utcnow)


class TaskStore:
    """Thread-safe in-memory store keyed on task_id."""

    def __init__(self, *, global_config: Optional[GlobalConfig] = None) -> None:
        self._tasks: dict[str, TaskRecord] = {}
        self._lock = threading.Lock()
        self._global_config = global_config or load_global()
        self._loggers: dict[str, JsonlLogger] = {}

    def create(
        self,
        *,
        description: str,
        blueprint: BlueprintName,
        repo_path: str,
        branch: str,
        metadata: dict[str, Any],
    ) -> TaskRecord:
        task_id = "task_" + uuid.uuid4().hex[:12]
        logger = JsonlLogger(task_id, self._global_config.resolved_log_dir())
        self._loggers[task_id] = logger
        record = TaskRecord(
            task_id=task_id,
            description=description,
            blueprint=blueprint,
            repo_path=repo_path,
            branch=branch,
            metadata=dict(metadata),
            events=EventStream(task_id=task_id, on_append=logger.on_append),
        )
        record.events.append(
            TaskCreatedAction(
                task_id=task_id,
                description=description,
                blueprint=blueprint,
                repo_path=repo_path,
                branch=branch,
                source="gateway",
            )
        )
        record.events.append(TaskAcceptedObservation(task_id=task_id, source="gateway"))
        with self._lock:
            self._tasks[task_id] = record
        return record

    def get(self, task_id: str) -> Optional[TaskRecord]:
        with self._lock:
            return self._tasks.get(task_id)

    def list(self, status: Optional[TaskStatusName] = None) -> list[TaskRecord]:
        with self._lock:
            records = list(self._tasks.values())
        if status:
            records = [r for r in records if r.status == status]
        records.sort(key=lambda r: r.created_at, reverse=True)
        return records

    def update(self, task_id: str, **fields: Any) -> None:
        with self._lock:
            rec = self._tasks.get(task_id)
            if rec is None:
                return
            for k, v in fields.items():
                setattr(rec, k, v)

    def close_logger(self, task_id: str) -> None:
        """Flush and close the JSONL logger for a finished task."""
        logger = self._loggers.pop(task_id, None)
        if logger is not None:
            logger.close()


class TaskRunner:
    """Executes a task's blueprint in a background thread."""

    def __init__(
        self,
        store: TaskStore,
        *,
        llm_client: Optional[LLMClient] = None,
        sandbox_manager: Optional[SandboxManager] = None,
        token_counter: Optional[TokenCounter] = None,
    ) -> None:
        self.store = store
        self._llm = llm_client or _default_llm_client()
        self._sandbox = sandbox_manager or SandboxManager()
        self._tokens = token_counter or TokenCounter()
        self._tracer = get_tracer()

    def token_counter(self) -> TokenCounter:
        return self._tokens

    def launch(self, task_id: str) -> None:
        """Fire-and-forget: run the blueprint in a daemon thread."""
        threading.Thread(target=self._run, args=(task_id,), daemon=True).start()

    # ------------------------------------------------------------------ core

    def _run(self, task_id: str) -> None:
        record = self.store.get(task_id)
        if record is None:
            return

        self.store.update(task_id, status="running", started_at=_utcnow())
        try:
            with self._sandbox.create_devbox(record.repo_path, branch=record.branch) as devbox:
                agents = self._build_agents()
                metadata = TaskMetadata(
                    task_id=task_id,
                    description=record.description,
                    blueprint=record.blueprint,
                    repo_path=record.repo_path,
                    branch=record.branch,
                    workspace_path=devbox.workspace_path,
                    ticket_id=record.metadata.get("ticket_id"),
                    priority=record.metadata.get("priority", "normal"),
                    extra=record.metadata,
                )
                state = AgentState(
                    task=record.description,
                    metadata=metadata,
                    events=record.events,
                )
                ctx = BlueprintContext(state=state, devbox=devbox, agents=agents)

                with self._tracer.start_span(
                    "blueprint.run", task_id=task_id, blueprint=record.blueprint
                ) as span:
                    graph = get_blueprint(record.blueprint)()
                    last_node = graph.invoke(ctx, max_steps=64)
                    span.set_attribute("last_node", last_node)

                self._finalize(record, state)
        except Exception as e:  # noqa: BLE001
            self.store.update(
                task_id,
                status="failed",
                error=f"{type(e).__name__}: {e}\n{traceback.format_exc()}",
                completed_at=_utcnow(),
            )
        finally:
            self.store.close_logger(task_id)

    # -------------------------------------------------------------- helpers

    def _build_agents(self) -> dict[str, BaseAgent]:
        return {
            "planning_agent": PlanningAgent(llm_client=self._llm),
            "coding_agent": CodingAgent(llm_client=self._llm),
            "review_agent": ReviewAgent(llm_client=self._llm),
            "codeact_agent": CodeActAgent(llm_client=self._llm),
            "browser_agent": BrowserAgent(llm_client=self._llm),
        }

    def _finalize(self, record: TaskRecord, state: AgentState) -> None:
        # Inspect the final event stream to determine outcome.
        events = state.events.events()
        pr_url: Optional[str] = None
        pr_branch: Optional[str] = None
        pr_draft = False
        local_path: Optional[str] = None
        escalated_reason: Optional[str] = None

        for evt in reversed(events):
            if isinstance(evt, CreatePRObservation) and pr_url is None:
                pr_url = evt.url
                pr_branch = evt.branch
                pr_draft = evt.draft
            if isinstance(evt, LocalDeliveryObservation) and local_path is None:
                local_path = evt.destination
            if isinstance(evt, HumanInterventionAction) and escalated_reason is None:
                escalated_reason = evt.reason

        delivered = pr_url or local_path

        # Mid-run HumanInterventionActions (e.g. from the loop detector in
        # run_agent_turn) signal "this node is stuck" rather than a task-level
        # escalation. If the blueprint subsequently got through validation and
        # produced a real delivery, the task actually succeeded — so clear the
        # stale escalation reason and report completed.
        if delivered:
            status: TaskStatusName = "completed"
            escalated_reason = None
            state.events.append(
                TaskCompletedAction(
                    task_id=record.task_id,
                    outcome="completed",
                    pr_url=pr_url,
                    source="orchestrator",
                )
            )
        elif escalated_reason:
            status = "escalated"
        else:
            status = "failed"

        self.store.update(
            record.task_id,
            status=status,
            completed_at=_utcnow(),
            current_node=state.current_node,
            pr_url=pr_url,
            pr_branch=pr_branch,
            pr_draft=pr_draft,
            local_delivery_path=local_path,
            escalation_reason=escalated_reason,
        )


def _default_llm_client() -> LLMClient:
    if os.environ.get("ANTHROPIC_API_KEY"):
        try:
            return AnthropicClient()
        except Exception:  # noqa: BLE001
            return StubLLMClient({"__default__": '{"done": true}'})
    return StubLLMClient({"__default__": '{"done": true}'})
