"""Streaming JSONL logger for EventStream.

Vodale persists every conversation to ``~/.claude/projects/<hash>/logs/*.jsonl``
so a crashed session is still inspectable. Same idea here: each EventStream
gets a callback that flushes one envelope per ``append()``, so killing the
process mid-task still leaves an audit trail on disk.

One logger per task. The file handle stays open for the life of the task.
``close()`` is idempotent and called from ``TaskRunner._run`` in a finally
block.
"""

from __future__ import annotations

import json
import threading
from datetime import datetime
from pathlib import Path

from event_stream.actions import Action
from event_stream.observations import Observation
from event_stream.stream import Event


def _json_default(obj: object) -> object:
    if isinstance(obj, datetime):
        return obj.isoformat()
    raise TypeError(f"Not JSON serializable: {type(obj).__name__}")


def _envelope(seq: int, event: Event) -> dict:
    is_action = isinstance(event, Action)
    return {
        "seq": seq,
        "kind": "action" if is_action else "observation",
        "type_name": event.type_name,
        "timestamp": event.timestamp.isoformat(),
        "payload": event.model_dump(mode="json", exclude={"timestamp"}),
    }


class JsonlLogger:
    """Append one envelope per event to ``<log_dir>/<task_id>.jsonl``."""

    def __init__(self, task_id: str, log_dir: Path) -> None:
        self.task_id = task_id
        log_dir = Path(log_dir).expanduser()
        log_dir.mkdir(parents=True, exist_ok=True)
        self.path = log_dir / f"{task_id}.jsonl"
        self._lock = threading.Lock()
        # Open in append mode — resume / restart of the same task_id extends
        # the existing log rather than truncating it.
        self._fh = self.path.open("a", encoding="utf-8")

    def on_append(self, seq: int, event: Event) -> None:
        if not isinstance(event, (Action, Observation)):
            return
        line = json.dumps(_envelope(seq, event), default=_json_default)
        with self._lock:
            if self._fh.closed:
                return
            self._fh.write(line + "\n")
            self._fh.flush()

    def close(self) -> None:
        with self._lock:
            if not self._fh.closed:
                self._fh.close()
