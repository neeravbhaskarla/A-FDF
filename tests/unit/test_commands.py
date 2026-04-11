"""Tests for gateway/commands.py — slash-command registry + dispatch."""

from __future__ import annotations

from gateway.commands import SlashContext, dispatch
from gateway.task_runner import TaskRunner, TaskStore
from observability.cost_calculator import CostCalculator


def _make_ctx(task_id: str | None = None) -> SlashContext:
    store = TaskStore()
    runner = TaskRunner(store)
    costs = CostCalculator(runner.token_counter())
    return SlashContext(
        store=store,
        runner=runner,
        tokens=runner.token_counter(),
        costs=costs,
        task_id=task_id,
    )


def test_help_lists_registered_commands() -> None:
    result = dispatch("help", _make_ctx())
    assert result.ok
    names = {c["name"] for c in result.data["commands"]}
    assert {"help", "cost", "resume", "doctor", "compact", "config"} <= names


def test_unknown_command_returns_error() -> None:
    result = dispatch("nope", _make_ctx())
    assert not result.ok
    assert "unknown command" in (result.message or "")


def test_cost_requires_task_id() -> None:
    result = dispatch("cost", _make_ctx())
    assert not result.ok
    assert "task_id" in (result.message or "")


def test_cost_reports_zero_for_fresh_task() -> None:
    ctx = _make_ctx()
    record = ctx.store.create(
        description="x",
        blueprint="bug_fix",
        repo_path=".",
        branch="main",
        metadata={},
    )
    ctx.task_id = record.task_id
    result = dispatch("cost", ctx)
    assert result.ok
    assert result.data["usd"] == 0.0


def test_doctor_returns_checks() -> None:
    result = dispatch("doctor", _make_ctx())
    assert "python" in result.data
    assert "git" in result.data


def test_config_is_jsx() -> None:
    result = dispatch("config", _make_ctx())
    assert result.ok
    assert result.kind == "jsx"


def test_resume_rejects_non_escalated_task() -> None:
    ctx = _make_ctx()
    record = ctx.store.create(
        description="x",
        blueprint="bug_fix",
        repo_path=".",
        branch="main",
        metadata={},
    )
    ctx.task_id = record.task_id
    result = dispatch("resume", ctx)
    assert not result.ok
    assert "not escalated" in (result.message or "")
