"""Tier 1 static sub-gate for .gitlab-ci.yml (offline lint / YAML sanity)."""

from __future__ import annotations

from event_stream.actions_java import GitlabCiLintAction
from event_stream.observations import CIObservation
from event_stream.observations_java import GitlabCiLintObservation
from runtime.devbox import Devbox
from validation.sub_gates.base import StaticSubGate, gitlab_ci_to_ci


class GitlabCiStaticSubGate(StaticSubGate):
    tool_name = "gitlab-ci-lint"

    def run(self, devbox: Devbox, attempt: int) -> list[CIObservation]:
        obs = devbox.execute(GitlabCiLintAction(source="tier1_gitlab_ci"))
        if not isinstance(obs, GitlabCiLintObservation):
            return [
                CIObservation(
                    tier=1,
                    tool=self.tool_name,
                    passed=False,
                    details=f"runtime did not produce a GitlabCiLintObservation: {type(obs).__name__}",
                    attempt=attempt,
                    source="tier1_gitlab_ci",
                )
            ]
        return [gitlab_ci_to_ci(tier=1, tool=self.tool_name, attempt=attempt, obs=obs)]
