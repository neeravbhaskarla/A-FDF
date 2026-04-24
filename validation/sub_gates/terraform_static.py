"""Tier 1 static sub-gate for Terraform: fmt + validate."""

from __future__ import annotations

from event_stream.actions_java import TerraformAction
from event_stream.observations import CIObservation
from event_stream.observations_java import TerraformObservation
from runtime.devbox import Devbox
from validation.sub_gates.base import StaticSubGate, terraform_to_ci


class TerraformStaticSubGate(StaticSubGate):
    tool_name = "terraform-static"

    def run(self, devbox: Devbox, attempt: int) -> list[CIObservation]:
        observations: list[CIObservation] = []
        for tool, cmd in (("terraform-fmt", "fmt"), ("terraform-validate", "validate")):
            obs = devbox.execute(TerraformAction(command=cmd, cwd=".", source="tier1_terraform"))  # type: ignore[arg-type]
            if not isinstance(obs, TerraformObservation):
                observations.append(
                    CIObservation(
                        tier=1,
                        tool=tool,
                        passed=False,
                        details=f"runtime did not produce a TerraformObservation: {type(obs).__name__}",
                        attempt=attempt,
                        source="tier1_terraform",
                    )
                )
                continue
            observations.append(terraform_to_ci(tier=1, tool=tool, attempt=attempt, obs=obs))
        return observations
