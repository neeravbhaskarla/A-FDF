"""Structured tracing (CLAUDE.md §8).

Wraps structlog. If ``LANGSMITH_API_KEY`` or ``OTEL_EXPORTER_OTLP_ENDPOINT``
is set, callers can plug their own tracer here — v1 just emits structured
logs to stdout.
"""

from __future__ import annotations

import contextlib
import time
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

try:
    import structlog

    _LOG = structlog.get_logger("enterprise_agentic")
except ImportError:  # pragma: no cover
    import logging

    _LOG = logging.getLogger("enterprise_agentic")


@dataclass
class Span:
    name: str
    span_id: str
    attributes: dict[str, Any] = field(default_factory=dict)
    started_at: float = field(default_factory=time.monotonic)

    def set_attribute(self, key: str, value: Any) -> None:
        self.attributes[key] = value

    def elapsed(self) -> float:
        return time.monotonic() - self.started_at


class Tracer:
    @contextlib.contextmanager
    def start_span(self, name: str, **attributes: Any) -> Iterator[Span]:
        span = Span(name=name, span_id=str(uuid.uuid4())[:8], attributes=dict(attributes))
        _LOG.info("span.start", name=name, span_id=span.span_id, **attributes)
        try:
            yield span
        except Exception as e:  # noqa: BLE001
            _LOG.error(
                "span.error",
                name=name,
                span_id=span.span_id,
                error=str(e),
                error_type=type(e).__name__,
                elapsed=span.elapsed(),
                **span.attributes,
            )
            raise
        else:
            _LOG.info(
                "span.end",
                name=name,
                span_id=span.span_id,
                elapsed=span.elapsed(),
                **span.attributes,
            )


_TRACER = Tracer()


def get_tracer() -> Tracer:
    return _TRACER
