"""IPython runtime (v2 feature — stub in v1)."""

from __future__ import annotations

from event_stream.observations import NotImplementedObservation


def run_ipython(*_args, **_kwargs) -> NotImplementedObservation:
    return NotImplementedObservation(
        reason="IPython runtime is deferred to v2.",
        hint="Use BashAction('python -c ...') for inline Python in v1.",
    )
