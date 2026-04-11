"""Tier 1: lint + type-check (CLAUDE.md §4).

Pure Python. NO LLM calls. Shells out to ``ruff`` and (optionally) ``mypy``
inside the devbox via BashActions.
"""

from __future__ import annotations

import shlex
import sys
from dataclasses import dataclass

from event_stream.actions import BashAction
from event_stream.observations import BashObservation, CIObservation
from runtime.devbox import Devbox


@dataclass
class Tier1Result:
    passed: bool
    observations: list[CIObservation]


class Tier1StaticGate:
    """Shell out to ruff + mypy. Budget: 10s each."""

    def __init__(self, *, run_mypy: bool = True) -> None:
        self.run_mypy = run_mypy

    def run(self, devbox: Devbox, attempt: int = 1) -> Tier1Result:
        observations: list[CIObservation] = []
        py = shlex.quote(sys.executable)

        ruff_obs = devbox.run_bash(
            BashAction(command=f"{py} -m ruff check .", timeout=10.0, source="tier1_static")
        )
        observations.append(self._to_ci(tier=1, tool="ruff", attempt=attempt, bash=ruff_obs))

        ok = ruff_obs.exit_code == 0

        if self.run_mypy:
            mypy_obs = devbox.run_bash(
                BashAction(
                    command=f"{py} -m mypy --ignore-missing-imports --hide-error-context .",
                    timeout=10.0,
                    source="tier1_static",
                )
            )
            observations.append(self._to_ci(tier=1, tool="mypy", attempt=attempt, bash=mypy_obs))
            ok = ok and mypy_obs.exit_code == 0

        return Tier1Result(passed=ok, observations=observations)

    @staticmethod
    def _to_ci(*, tier: int, tool: str, attempt: int, bash: BashObservation) -> CIObservation:
        return CIObservation(
            tier=tier,
            tool=tool,
            passed=bash.exit_code == 0,
            details=(bash.stdout or "") + ("\n" + bash.stderr if bash.stderr else ""),
            duration_sec=bash.duration_sec,
            attempt=attempt,
            source="tier1_static",
        )
