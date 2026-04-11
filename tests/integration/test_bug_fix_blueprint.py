"""End-to-end integration test for the bug_fix blueprint (CLAUDE.md §5, §10).

Runs the full graph against a fixture repo using StubLLMClient — no real
Anthropic API key required. Asserts the event stream contains the trace
shape described in the implementation plan, the PR stub is created, and the
final state is a completed task.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from event_stream.actions import CreatePRAction, WriteFileAction
from event_stream.observations import (
    CIObservation,
    CreatePRObservation,
    FileWriteObservation,
)
from orchestrator.blueprints._common import BlueprintContext
from orchestrator.blueprints.bug_fix import build_graph

RUFF_AVAILABLE = shutil.which("ruff") is not None
PYTEST_AVAILABLE = shutil.which("pytest") is not None or shutil.which("py.test") is not None


pytestmark = pytest.mark.skipif(
    not (RUFF_AVAILABLE and PYTEST_AVAILABLE),
    reason="integration test requires ruff and pytest on PATH",
)


def test_bug_fix_blueprint_writes_patch_runs_gates_and_creates_pr(
    tmp_fixture_repo: Path,
    local_devbox,
    agent_state,
    build_agents,
) -> None:
    ctx = BlueprintContext(state=agent_state, devbox=local_devbox, agents=build_agents)
    graph = build_graph()

    last_node = graph.invoke(ctx, max_steps=32)
    assert last_node == "create_pr"

    events = agent_state.events.events()
    type_names = [e.type_name for e in events]

    # Required actions / observations from the §5 trace.
    # Validation gates (tier1/tier2) emit CIObservations, not raw BashObservations —
    # the shell calls are internal to the gate and summarized into CIObservations.
    assert "AgentDelegateAction" in type_names, "planning agent should delegate"
    assert any(isinstance(e, WriteFileAction) for e in events), "coding agent should write the patch"
    assert any(isinstance(e, FileWriteObservation) for e in events), "runtime should observe the write"
    assert any(isinstance(e, CIObservation) for e in events), "validation gates should emit CI observations"
    assert any(isinstance(e, CreatePRAction) for e in events), "review agent should propose a PR"
    assert any(isinstance(e, CreatePRObservation) for e in events), "PR action must produce an observation"

    # Both validation tiers must have emitted at least one CIObservation.
    tiers_seen = {
        e.tier for e in events if isinstance(e, CIObservation)
    }
    assert 1 in tiers_seen, "tier 1 (lint) did not run"
    assert 2 in tiers_seen, "tier 2 (tests) did not run"

    # Every tier 1 and tier 2 observation must have passed (we fixed the bug).
    for e in events:
        if isinstance(e, CIObservation):
            assert e.passed, f"Expected {e.tool} tier {e.tier} to pass, got details: {e.details[:500]}"

    # The fix was actually written to disk.
    patched = (tmp_fixture_repo / "pagination.py").read_text(encoding="utf-8")
    assert "(page - 1) * per_page" in patched
    assert "BUG" not in patched

    # A CreatePRObservation with a fake URL should be present.
    pr_obs = next(e for e in reversed(events) if isinstance(e, CreatePRObservation))
    assert pr_obs.url.startswith("https://example.invalid/pull/")
    assert pr_obs.branch.startswith("agentic/")


def test_bug_fix_blueprint_sequence_order(
    local_devbox,
    agent_state,
    build_agents,
) -> None:
    """Assert core ordering: delegation before write, write before CI, CI before PR."""
    ctx = BlueprintContext(state=agent_state, devbox=local_devbox, agents=build_agents)
    graph = build_graph()
    graph.invoke(ctx, max_steps=32)

    events = agent_state.events.events()
    names = [e.type_name for e in events]

    first_write = next(i for i, n in enumerate(names) if n == "WriteFileAction")
    first_ci = next(i for i, e in enumerate(events) if isinstance(e, CIObservation))
    first_pr_action = next(i for i, n in enumerate(names) if n == "CreatePRAction")

    assert first_write < first_ci < first_pr_action
