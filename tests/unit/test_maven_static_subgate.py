"""Unit test for MavenStaticSubGate with a FakeDevbox.

Proves the sub-gate:
1. Dispatches Checkstyle and SpotBugs as **two** separate MavenActions.
2. Emits one CIObservation per tool (not a merged one).
3. Propagates per-tool pass/fail from ``MavenObservation.exit_code``.
4. Propagates ``failed_modules`` into the CIObservation details.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from event_stream.actions_java import MavenAction
from event_stream.observations_java import MavenObservation
from validation.sub_gates.maven_static import MavenStaticSubGate


@dataclass
class FakeDevbox:
    """Minimal Devbox stand-in: records every action it sees and returns a
    caller-supplied Maven observation. No permission gate, no subprocess."""

    workspace_path: str = "/tmp/fake"
    scripted: dict[str, MavenObservation] = field(default_factory=dict)
    calls: list[MavenAction] = field(default_factory=list)

    def execute(self, action: Any) -> Any:
        assert isinstance(action, MavenAction), f"unexpected action {type(action).__name__}"
        self.calls.append(action)
        # Key by the goal's tool portion ("checkstyle:check" → "checkstyle").
        goal = action.goals[0]
        tool = goal.split(":")[0]
        if tool in self.scripted:
            return self.scripted[tool]
        # Default: pass with an empty reactor summary.
        return MavenObservation(goals=action.goals, exit_code=0, stdout_tail="ok")


def test_dispatches_checkstyle_and_spotbugs_separately() -> None:
    box = FakeDevbox()
    gate = MavenStaticSubGate()
    obs_list = gate.run(box, attempt=1)  # type: ignore[arg-type]

    assert len(box.calls) == 2
    goal_lists = [call.goals for call in box.calls]
    assert ["checkstyle:check"] in goal_lists
    assert ["spotbugs:check"] in goal_lists

    assert len(obs_list) == 2
    tools = {o.tool for o in obs_list}
    assert tools == {"checkstyle", "spotbugs"}


def test_reports_failure_per_tool_independently() -> None:
    """If Checkstyle fails and SpotBugs passes, the sub-gate must emit
    one failing and one passing CIObservation — not a merged verdict."""
    box = FakeDevbox(
        scripted={
            "checkstyle": MavenObservation(
                goals=["checkstyle:check"],
                exit_code=1,
                failed_modules=["service-a"],
                stdout_tail="[ERROR] Checkstyle violations on 3 files",
            ),
            "spotbugs": MavenObservation(
                goals=["spotbugs:check"],
                exit_code=0,
                stdout_tail="BUILD SUCCESS",
            ),
        }
    )
    gate = MavenStaticSubGate()
    obs_list = gate.run(box, attempt=2)  # type: ignore[arg-type]

    by_tool = {o.tool: o for o in obs_list}
    assert by_tool["checkstyle"].passed is False
    assert by_tool["checkstyle"].attempt == 2
    assert "service-a" in by_tool["checkstyle"].details
    assert by_tool["spotbugs"].passed is True


def test_emits_ci_observation_shape() -> None:
    box = FakeDevbox()
    gate = MavenStaticSubGate()
    obs_list = gate.run(box, attempt=1)  # type: ignore[arg-type]
    for obs in obs_list:
        assert obs.kind == "ci"
        assert obs.tier == 1
        assert obs.source.startswith("tier1")
        assert obs.attempt == 1
        assert isinstance(obs.passed, bool)
