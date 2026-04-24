"""Tier 1 static sub-gate for Dockerfile/IaC misconfig scanning via Trivy."""

from __future__ import annotations

from event_stream.actions_java import TrivyScanAction
from event_stream.observations import CIObservation
from event_stream.observations_java import TrivyObservation
from runtime.devbox import Devbox
from validation.sub_gates.base import StaticSubGate, trivy_to_ci


class TrivyConfigStaticSubGate(StaticSubGate):
    """``trivy config`` over the workspace — catches Dockerfile + IaC misconfig."""

    tool_name = "trivy-config"

    def run(self, devbox: Devbox, attempt: int) -> list[CIObservation]:
        obs = devbox.execute(
            TrivyScanAction(
                target_kind="config",
                target=".",
                source="tier1_trivy_config",
            )
        )
        if not isinstance(obs, TrivyObservation):
            return [
                CIObservation(
                    tier=1,
                    tool=self.tool_name,
                    passed=False,
                    details=f"runtime did not produce a TrivyObservation: {type(obs).__name__}",
                    attempt=attempt,
                    source="tier1_trivy_config",
                )
            ]
        return [trivy_to_ci(tier=1, tool=self.tool_name, attempt=attempt, obs=obs)]
