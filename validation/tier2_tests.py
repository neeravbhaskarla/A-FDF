"""Tier 2: test dispatcher (CLAUDE.md §4).

Pure Python. NO LLM calls. Detects project kinds and runs the applicable
:class:`TestSubGate` implementations. Currently the only registered test
sub-gate is :class:`MavenVerifyTestsSubGate` — Terraform/GitLab-CI/Docker
projects have no Tier 2 counterpart (their "tests" are their static
checks), so those kinds produce zero observations here and a vacuous pass.

Budget: each sub-gate owns its own timeout. The dispatcher imposes no
additional ceiling — a Maven ``verify`` already caps itself at 120s.
"""

from __future__ import annotations

from dataclasses import dataclass

from event_stream.observations import CIObservation
from runtime.devbox import Devbox
from validation.project_type import ProjectKind, detect_project_type
from validation.sub_gates import MavenVerifyTestsSubGate, TestSubGate


@dataclass
class Tier2Result:
    passed: bool
    observations: list[CIObservation]


_TEST_GATES: dict[ProjectKind, list[type[TestSubGate]]] = {
    ProjectKind.MAVEN: [MavenVerifyTestsSubGate],
    # TERRAFORM/GITLAB_CI/DOCKER intentionally omitted — no Tier 2 work.
}


class Tier2TestsGate:
    """Project-type dispatcher for Tier 2 test sub-gates."""

    def run(self, devbox: Devbox, attempt: int = 1) -> Tier2Result:
        kinds = detect_project_type(devbox.workspace_path)
        observations: list[CIObservation] = []
        seen: set[type[TestSubGate]] = set()

        for kind in kinds:
            for gate_cls in _TEST_GATES.get(kind, []):
                if gate_cls in seen:
                    continue
                seen.add(gate_cls)
                observations.extend(gate_cls().run(devbox, attempt=attempt))

        passed = all(obs.passed for obs in observations)
        return Tier2Result(passed=passed, observations=observations)
