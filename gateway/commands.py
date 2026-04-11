"""Slash-command registry — Vodale's /help, /cost, /resume, /doctor, /compact.

Vodale classifies slash commands into three kinds:

- **local**   — runs immediately on the client, no LLM call
- **prompt**  — assembles a specialized system prompt and sends it to the LLM
- **jsx**     — renders a React component inline in the TUI

Here we're headless (no TUI), so ``jsx`` commands are client-owned: the
registry reports their name + description and the portal renders them. The
gateway only dispatches ``local`` and ``prompt`` commands.

Each command receives a ``SlashContext`` holding references to the app
state (TaskStore, TaskRunner, TokenCounter, CostCalculator) and returns a
``SlashResult`` that the HTTP route JSON-encodes.
"""

from __future__ import annotations

import shutil
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from observability.cost_calculator import CostCalculator
from observability.token_counter import TokenCounter

SlashKind = Literal["local", "prompt", "jsx"]


@dataclass
class SlashContext:
    store: Any               # gateway.task_runner.TaskStore (avoid cycle)
    runner: Any              # gateway.task_runner.TaskRunner
    tokens: TokenCounter
    costs: CostCalculator
    task_id: str | None = None
    args: dict[str, Any] = field(default_factory=dict)


@dataclass
class SlashResult:
    ok: bool
    kind: SlashKind
    data: dict[str, Any] = field(default_factory=dict)
    message: str | None = None


@dataclass
class SlashCommand:
    name: str
    kind: SlashKind
    description: str
    run: Callable[[SlashContext], SlashResult]


REGISTRY: dict[str, SlashCommand] = {}


def register(cmd: SlashCommand) -> None:
    REGISTRY[cmd.name] = cmd


def dispatch(name: str, ctx: SlashContext) -> SlashResult:
    cmd = REGISTRY.get(name)
    if cmd is None:
        return SlashResult(
            ok=False, kind="local", message=f"unknown command: /{name}"
        )
    if cmd.kind == "jsx":
        # JSX commands are portal-owned; gateway just advertises them.
        return SlashResult(
            ok=True, kind="jsx", data={"name": name}, message="render on client"
        )
    return cmd.run(ctx)


# ------------------------------------------------------------------ /help


def _help_cmd(ctx: SlashContext) -> SlashResult:
    return SlashResult(
        ok=True,
        kind="local",
        data={
            "commands": [
                {"name": c.name, "kind": c.kind, "description": c.description}
                for c in REGISTRY.values()
            ],
        },
    )


# ------------------------------------------------------------------ /cost


def _cost_cmd(ctx: SlashContext) -> SlashResult:
    if ctx.task_id is None:
        return SlashResult(ok=False, kind="local", message="task_id is required")
    report = ctx.costs.report(ctx.task_id)
    return SlashResult(
        ok=True,
        kind="local",
        data={
            "task_id": report.task_id,
            "model": report.model,
            "usage": report.usage.to_dict(),
            "usd": round(report.usd, 4),
            "warning": report.warning,
        },
    )


# ------------------------------------------------------------------ /resume


def _resume_cmd(ctx: SlashContext) -> SlashResult:
    if ctx.task_id is None:
        return SlashResult(ok=False, kind="local", message="task_id is required")
    record = ctx.store.get(ctx.task_id)
    if record is None:
        return SlashResult(
            ok=False, kind="local", message=f"unknown task_id {ctx.task_id}"
        )
    if record.status != "escalated":
        return SlashResult(
            ok=False,
            kind="local",
            message=f"task is {record.status}, not escalated — nothing to resume",
        )
    ctx.store.update(ctx.task_id, status="running", error=None, escalation_reason=None)
    ctx.runner.launch(ctx.task_id)
    return SlashResult(ok=True, kind="local", message="task relaunched")


# ------------------------------------------------------------------ /doctor


def _doctor_cmd(ctx: SlashContext) -> SlashResult:
    checks: dict[str, Any] = {}
    checks["python"] = sys.version.split()[0]
    checks["python_ok"] = sys.version_info >= (3, 10)
    checks["ruff"] = shutil.which("ruff") is not None
    checks["mypy"] = shutil.which("mypy") is not None
    checks["pytest"] = (
        shutil.which("pytest") is not None or shutil.which("py.test") is not None
    )
    checks["git"] = shutil.which("git") is not None
    try:
        from config.loader import load_global

        checks["global_config"] = str(load_global().resolved_log_dir())
    except Exception as e:  # noqa: BLE001
        checks["global_config_error"] = str(e)

    healthy = all(
        v for k, v in checks.items() if k.endswith("_ok") or k in {"ruff", "git"}
    )
    return SlashResult(ok=healthy, kind="local", data=checks)


# ------------------------------------------------------------------ /compact


def _compact_cmd(ctx: SlashContext) -> SlashResult:
    # Summarization is an agent-side concern (the orchestrator will grow a
    # summarizer node in a later change); for now this command marks the
    # intent in the event stream so the next agent turn can pick it up.
    if ctx.task_id is None:
        return SlashResult(ok=False, kind="local", message="task_id is required")
    record = ctx.store.get(ctx.task_id)
    if record is None:
        return SlashResult(
            ok=False, kind="local", message=f"unknown task_id {ctx.task_id}"
        )
    from event_stream.actions import HumanInterventionAction

    record.events.append(
        HumanInterventionAction(
            reason="user-triggered /compact — summarize event stream on next turn",
            tier=0,
            source="user",
        )
    )
    return SlashResult(ok=True, kind="local", message="compaction marker posted")


# ------------------------------------------------------------------ /config (JSX)


def _config_cmd(ctx: SlashContext) -> SlashResult:
    # Portal-owned — the gateway just advertises the command.
    return SlashResult(ok=True, kind="jsx", data={"name": "config"})


def _register_defaults() -> None:
    register(SlashCommand("help", "local", "List available slash commands", _help_cmd))
    register(SlashCommand("cost", "local", "Show token + USD cost for a task", _cost_cmd))
    register(
        SlashCommand("resume", "local", "Relaunch an escalated task", _resume_cmd)
    )
    register(
        SlashCommand("doctor", "local", "Check framework health", _doctor_cmd)
    )
    register(
        SlashCommand(
            "compact", "local", "Mark event stream for summarization", _compact_cmd
        )
    )
    register(
        SlashCommand(
            "config", "jsx", "Open the portal config editor", _config_cmd
        )
    )


_register_defaults()
