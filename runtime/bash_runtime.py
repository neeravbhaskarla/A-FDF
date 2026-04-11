"""Thin wrapper around Devbox.run_bash for callers that want a function style."""

from __future__ import annotations

from event_stream.actions import BashAction
from event_stream.observations import BashObservation
from runtime.devbox import Devbox


def run_bash(devbox: Devbox, command: str, timeout: float = 30.0, cwd: str | None = None) -> BashObservation:
    return devbox.run_bash(BashAction(command=command, timeout=timeout, cwd=cwd))
