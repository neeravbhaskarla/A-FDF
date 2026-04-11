"""Shell operations — return Action subclasses."""

from __future__ import annotations

from event_stream.actions import BashAction, IPythonAction


def run_bash(command: str, timeout: float = 30.0, cwd: str | None = None) -> BashAction:
    return BashAction(command=command, timeout=timeout, cwd=cwd)


def run_ipython(code: str, timeout: float = 30.0) -> IPythonAction:
    return IPythonAction(code=code, timeout=timeout)
