"""Tool registry — metadata for every Action class.

Inspired by Vodale / Claude Code's `Tool` interface. In Vodale each tool is a
TypeScript object with `name`, `inputSchema`, `isReadOnly()`, `needsPermissions()`
and a `call()` method. Here the "tool" is the Action subclass itself — agents
emit Actions, the runtime executes them — so this registry only carries the
metadata (is_read_only, needs_permissions, description, summarize).

A single ``ToolSpec`` per Action gives the rest of the system three things it
was lacking:

1. A discoverable list of every operation an agent can request.
2. A uniform place to mark which actions are read-only (cheap, concurrent-safe)
   vs. write-family (must go through the permission gate).
3. A one-line summarizer used by logs, UI rows, and telemetry.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from event_stream.actions import (
    Action,
    AgentDelegateAction,
    BashAction,
    BrowseAction,
    CreatePRAction,
    HumanInterventionAction,
    IPythonAction,
    LocalDeliveryAction,
    ReadFileAction,
    TaskCompletedAction,
    TaskCreatedAction,
    WriteFileAction,
)


@dataclass(frozen=True)
class ToolSpec:
    name: str
    action_cls: type[Action]
    is_read_only: bool
    needs_permissions: bool
    description: str
    summarize: Callable[[Action], str]


def _sum_bash(a: Action) -> str:
    assert isinstance(a, BashAction)
    cmd = a.command.strip().replace("\n", " ")
    return f"$ {cmd[:120]}" + ("…" if len(cmd) > 120 else "")


def _sum_read(a: Action) -> str:
    assert isinstance(a, ReadFileAction)
    rng = ""
    if a.start_line is not None or a.end_line is not None:
        rng = f":{a.start_line or ''}-{a.end_line or ''}"
    return f"read {a.path}{rng}"


def _sum_write(a: Action) -> str:
    assert isinstance(a, WriteFileAction)
    return f"write {a.path} ({len(a.content)} bytes)"


def _sum_browse(a: Action) -> str:
    assert isinstance(a, BrowseAction)
    return f"browse {a.url}"


def _sum_ipython(a: Action) -> str:
    assert isinstance(a, IPythonAction)
    return f"ipython ({len(a.code)} chars)"


def _sum_delegate(a: Action) -> str:
    assert isinstance(a, AgentDelegateAction)
    return f"delegate → {a.target}: {a.subtask[:80]}"


def _sum_human(a: Action) -> str:
    assert isinstance(a, HumanInterventionAction)
    return f"escalate (tier {a.tier}): {a.reason[:100]}"


def _sum_pr(a: Action) -> str:
    assert isinstance(a, CreatePRAction)
    return f"create PR → {a.branch}: {a.title[:80]}"


def _sum_local(a: Action) -> str:
    assert isinstance(a, LocalDeliveryAction)
    return f"deliver → {a.destination}"


def _sum_task_created(a: Action) -> str:
    assert isinstance(a, TaskCreatedAction)
    return f"task created {a.task_id} ({a.blueprint})"


def _sum_task_completed(a: Action) -> str:
    assert isinstance(a, TaskCompletedAction)
    return f"task {a.task_id}: {a.outcome}"


_SPECS: list[ToolSpec] = [
    ToolSpec(
        name="bash",
        action_cls=BashAction,
        is_read_only=False,
        needs_permissions=True,
        description="Run a shell command inside the devbox workspace.",
        summarize=_sum_bash,
    ),
    ToolSpec(
        name="read_file",
        action_cls=ReadFileAction,
        is_read_only=True,
        needs_permissions=False,
        description="Read a file from the devbox workspace.",
        summarize=_sum_read,
    ),
    ToolSpec(
        name="write_file",
        action_cls=WriteFileAction,
        is_read_only=False,
        needs_permissions=True,
        description="Create or overwrite a file in the devbox workspace.",
        summarize=_sum_write,
    ),
    ToolSpec(
        name="browse",
        action_cls=BrowseAction,
        is_read_only=True,
        needs_permissions=False,
        description="Fetch a URL for research / documentation lookup.",
        summarize=_sum_browse,
    ),
    ToolSpec(
        name="ipython",
        action_cls=IPythonAction,
        is_read_only=False,
        needs_permissions=True,
        description="Execute Python in a persistent IPython kernel.",
        summarize=_sum_ipython,
    ),
    ToolSpec(
        name="agent_delegate",
        action_cls=AgentDelegateAction,
        is_read_only=False,
        needs_permissions=False,
        description="Delegate a subtask to another agent in the hub.",
        summarize=_sum_delegate,
    ),
    ToolSpec(
        name="human_intervention",
        action_cls=HumanInterventionAction,
        is_read_only=True,
        needs_permissions=False,
        description="Escalate to a human (tier-3). Terminal.",
        summarize=_sum_human,
    ),
    ToolSpec(
        name="create_pr",
        action_cls=CreatePRAction,
        is_read_only=False,
        needs_permissions=True,
        description="Open a pull request with the finished workspace diff.",
        summarize=_sum_pr,
    ),
    ToolSpec(
        name="local_delivery",
        action_cls=LocalDeliveryAction,
        is_read_only=False,
        needs_permissions=True,
        description="Copy the workspace out to a local host folder.",
        summarize=_sum_local,
    ),
    ToolSpec(
        name="task_created",
        action_cls=TaskCreatedAction,
        is_read_only=True,
        needs_permissions=False,
        description="Lifecycle marker: task accepted by the gateway.",
        summarize=_sum_task_created,
    ),
    ToolSpec(
        name="task_completed",
        action_cls=TaskCompletedAction,
        is_read_only=True,
        needs_permissions=False,
        description="Lifecycle marker: task reached a terminal outcome.",
        summarize=_sum_task_completed,
    ),
]

REGISTRY: dict[str, ToolSpec] = {s.name: s for s in _SPECS}
_BY_CLS: dict[type[Action], ToolSpec] = {s.action_cls: s for s in _SPECS}


def list_specs() -> list[ToolSpec]:
    return list(_SPECS)


def spec_for(action: Action) -> ToolSpec | None:
    return _BY_CLS.get(type(action))


def summarize(action: Action) -> str:
    spec = spec_for(action)
    if spec is None:
        return action.type_name
    return spec.summarize(action)
