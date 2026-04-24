"""Tier 1 static sub-gate for Maven projects: Checkstyle + SpotBugs."""

from __future__ import annotations

from event_stream.actions_java import MavenAction
from event_stream.observations import CIObservation
from event_stream.observations_java import MavenObservation
from runtime.devbox import Devbox
from validation.sub_gates.base import StaticSubGate, maven_to_ci


class MavenStaticSubGate(StaticSubGate):
    """Runs Checkstyle and SpotBugs via Maven plugins.

    Each tool is dispatched as its own ``MavenAction`` so the reactor output
    for one doesn't mask the other — and so we emit one CI observation per
    tool (the reviewer wants checkstyle + spotbugs results separately in
    the PR body).
    """

    tool_name = "maven-static"

    def run(self, devbox: Devbox, attempt: int) -> list[CIObservation]:
        observations: list[CIObservation] = []
        for tool, goal in (("checkstyle", "checkstyle:check"), ("spotbugs", "spotbugs:check")):
            action = MavenAction(
                goals=[goal],
                properties={"failOnError": "false"},
                timeout=15.0,
                source="tier1_maven_static",
            )
            obs = devbox.execute(action)
            if not isinstance(obs, MavenObservation):
                observations.append(
                    CIObservation(
                        tier=1,
                        tool=tool,
                        passed=False,
                        details=f"runtime did not produce a MavenObservation: {type(obs).__name__}",
                        attempt=attempt,
                        source="tier1_maven_static",
                    )
                )
                continue
            observations.append(maven_to_ci(tier=1, tool=tool, attempt=attempt, obs=obs))
        return observations
