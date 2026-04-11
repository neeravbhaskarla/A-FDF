"""Tier 2: tests (CLAUDE.md §4).

Runs ``pytest -x -q`` in the devbox. In v1 we do not try to limit to
affected tests — the pytest collection pass filters by changed paths is a
v2 refinement. Budget: 120s.
"""

from __future__ import annotations

import shlex
import sys
from dataclasses import dataclass

from event_stream.actions import BashAction
from event_stream.observations import BashObservation, CIObservation
from runtime.devbox import Devbox


@dataclass
class Tier2Result:
    passed: bool
    observation: CIObservation
    raw: BashObservation


class Tier2TestsGate:
    def __init__(self, *, timeout: float = 120.0, extra_args: str = "-x -q") -> None:
        self.timeout = timeout
        self.extra_args = extra_args

    def run(self, devbox: Devbox, attempt: int = 1) -> Tier2Result:
        cmd = f"{shlex.quote(sys.executable)} -m pytest {self.extra_args}"
        raw = devbox.run_bash(
            BashAction(command=cmd, timeout=self.timeout, source="tier2_tests")
        )
        ci = CIObservation(
            tier=2,
            tool="pytest",
            passed=raw.exit_code == 0,
            details=(raw.stdout or "") + ("\n" + raw.stderr if raw.stderr else ""),
            duration_sec=raw.duration_sec,
            attempt=attempt,
            source="tier2_tests",
        )
        return Tier2Result(passed=raw.exit_code == 0, observation=ci, raw=raw)
