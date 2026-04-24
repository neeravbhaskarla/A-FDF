"""Tier 2 test sub-gate for Maven projects: ``mvn verify`` on changed modules."""

from __future__ import annotations

from event_stream.actions_java import MavenAction
from event_stream.observations import CIObservation
from event_stream.observations_java import MavenObservation
from runtime.devbox import Devbox
from tools.agent_skills.maven_ops import changed_modules
from validation.sub_gates.base import TestSubGate, maven_to_ci


class MavenVerifyTestsSubGate(TestSubGate):
    """``mvn -pl <changed> -am verify`` with a 120s ceiling.

    Selective reactor: walks ``git diff --name-only`` up to the nearest
    ``pom.xml`` and runs only those modules (plus their ``-am`` dependants).
    If no changed modules are detected (e.g. dirty-tree or single-module
    repo), falls back to a full-reactor ``mvn verify``.
    """

    tool_name = "mvn-verify"

    def run(self, devbox: Devbox, attempt: int) -> list[CIObservation]:
        modules = changed_modules(devbox.workspace_path)
        # Drop the "." entry — passing "-pl ." is redundant and some Maven
        # versions choke on it; an empty list = full-reactor verify.
        modules = [m for m in modules if m != "."]
        action = MavenAction(
            goals=["verify"],
            modules=modules,
            properties={"surefire.timeout.forkedProcessTimeoutInSeconds": "90"},
            timeout=120.0,
            source="tier2_maven_verify",
        )
        obs = devbox.execute(action)
        if not isinstance(obs, MavenObservation):
            return [
                CIObservation(
                    tier=2,
                    tool=self.tool_name,
                    passed=False,
                    details=f"runtime did not produce a MavenObservation: {type(obs).__name__}",
                    attempt=attempt,
                    source="tier2_maven_verify",
                )
            ]
        return [maven_to_ci(tier=2, tool=self.tool_name, attempt=attempt, obs=obs)]
