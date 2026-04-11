"""Browser runtime (BrowserGym — v2 feature, stub in v1)."""

from __future__ import annotations

from event_stream.observations import NotImplementedObservation


def browse(*_args, **_kwargs) -> NotImplementedObservation:
    return NotImplementedObservation(
        reason="Browser runtime is deferred to v2 (requires BrowserGym).",
        hint="Use tools/mcp_servers for structured external integrations instead.",
    )
