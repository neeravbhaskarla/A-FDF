"""Append-only event log (CLAUDE.md §3.2).

In-memory by default. `persist_jsonl()` writes the current history to a
JSONL file for post-hoc inspection. A DB-backed store is v2.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Callable, Iterator
from datetime import datetime
from pathlib import Path
from typing import Union, Optional

from event_stream.actions import Action
from event_stream.observations import Observation

Event = Union[Action, Observation]
OnAppend = Callable[[int, Event], None]


class EventStream:
    """Thread-safe, append-only sequence of Actions and Observations.

    Each entry is assigned a monotonically increasing ``seq``. Readers can
    tail with ``iter_since(seq)``. The stream is intended to be owned by a
    single Task; create one per task_id.
    """

    def __init__(
        self,
        task_id: str,
        *,
        on_append: Optional[OnAppend] = None,
    ) -> None:
        self.task_id = task_id
        self._events: list[tuple[int, Event]] = []
        self._lock = threading.Lock()
        self._next_seq = 0
        self._on_append = on_append

    # ------------------------------------------------------------------ write

    def append(self, event: Event) -> int:
        if not isinstance(event, (Action, Observation)):
            raise TypeError(
                f"EventStream.append expects Action or Observation, got {type(event).__name__}"
            )
        with self._lock:
            seq = self._next_seq
            self._events.append((seq, event))
            self._next_seq += 1
        if self._on_append is not None:
            try:
                self._on_append(seq, event)
            except Exception:
                # A broken log sink must never take the task down with it.
                pass
        return seq

    def set_on_append(self, on_append: Optional[OnAppend]) -> None:
        self._on_append = on_append

    # ------------------------------------------------------------------ read

    def history(self) -> list[tuple[int, Event]]:
        with self._lock:
            return list(self._events)

    def events(self) -> list[Event]:
        """Flat list of events (no seq numbers)."""
        return [e for _, e in self.history()]

    def __len__(self) -> int:
        with self._lock:
            return len(self._events)

    def iter_since(self, seq: int) -> Iterator[tuple[int, Event]]:
        """Yield events with seq >= given seq. Snapshot at call time."""
        with self._lock:
            snapshot = [(s, e) for s, e in self._events if s >= seq]
        yield from snapshot

    def last(self) -> Optional[Event]:
        with self._lock:
            return self._events[-1][1] if self._events else None

    # ------------------------------------------------------------ serialize

    def to_envelopes(self) -> list[dict]:
        """JSON-serializable representation used by the gateway."""
        out: list[dict] = []
        for seq, evt in self.history():
            is_action = isinstance(evt, Action)
            out.append(
                {
                    "seq": seq,
                    "kind": "action" if is_action else "observation",
                    "type_name": evt.type_name,
                    "timestamp": evt.timestamp.isoformat(),
                    "payload": evt.model_dump(mode="json", exclude={"timestamp"}),
                }
            )
        return out

    def persist_jsonl(self, path: Union[str, Path]) -> None:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("w", encoding="utf-8") as f:
            for envelope in self.to_envelopes():
                f.write(json.dumps(envelope, default=_json_default) + "\n")


def _json_default(obj):
    if isinstance(obj, datetime):
        return obj.isoformat()
    raise TypeError(f"Not JSON serializable: {type(obj).__name__}")
