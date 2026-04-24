"""Tier 1: static analysis dispatcher (CLAUDE.md §4).

Pure Python. NO LLM calls. Detects the project kinds in the workspace and
runs the applicable ``StaticSubGate`` implementations. Each sub-gate emits
its own ``CIObservation``(s) — the dispatcher only aggregates them and
computes the overall pass/fail.

The outer ``Tier1StaticGate().run(devbox, attempt=...)`` API is preserved so
blueprints and tests don't need to know that the internals changed.
"""

from __future__ import annotations

from dataclasses import dataclass

from event_stream.observations import CIObservation
from runtime.devbox import Devbox
from validation.project_type import ProjectKind, detect_project_type
from validation.sub_gates import (
    GitlabCiStaticSubGate,
    MavenStaticSubGate,
    StaticSubGate,
    TerraformStaticSubGate,
    TrivyConfigStaticSubGate,
)


@dataclass
class Tier1Result:
    passed: bool
    observations: list[CIObservation]


#: Map from project kind → the static sub-gates that apply. A workspace
#: that belongs to multiple kinds runs all of their sub-gates. Order is
#: stable for reproducible event streams.
_STATIC_GATES: dict[ProjectKind, list[type[StaticSubGate]]] = {
    ProjectKind.MAVEN: [MavenStaticSubGate],
    ProjectKind.TERRAFORM: [TerraformStaticSubGate, TrivyConfigStaticSubGate],
    ProjectKind.GITLAB_CI: [GitlabCiStaticSubGate],
    ProjectKind.DOCKER: [TrivyConfigStaticSubGate],
}


class Tier1StaticGate:
    """Project-type dispatcher for Tier 1 static checks.

    Detects the workspace's project kinds via
    :func:`validation.project_type.detect_project_type` and runs the
    corresponding :class:`StaticSubGate` implementations. If no known
    project kind is detected the gate returns ``passed=True`` with no
    observations (vacuously true — there's nothing to lint).
    """

    def run(self, devbox: Devbox, attempt: int = 1) -> Tier1Result:
        kinds = detect_project_type(devbox.workspace_path)
        observations: list[CIObservation] = []
        seen: set[type[StaticSubGate]] = set()

        for kind in kinds:
            for gate_cls in _STATIC_GATES.get(kind, []):
                # Trivy config applies to both TERRAFORM and DOCKER kinds —
                # dedupe so we don't scan the workspace twice.
                if gate_cls in seen:
                    continue
                seen.add(gate_cls)
                observations.extend(gate_cls().run(devbox, attempt=attempt))

        passed = all(obs.passed for obs in observations)
        return Tier1Result(passed=passed, observations=observations)
