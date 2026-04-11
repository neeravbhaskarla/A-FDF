"""Unit tests for the append-only EventStream (CLAUDE.md §3.2)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from event_stream.actions import BashAction, WriteFileAction
from event_stream.observations import BashObservation, FileWriteObservation
from event_stream.stream import EventStream


def test_append_assigns_monotonic_sequences() -> None:
    stream = EventStream(task_id="t1")
    seq0 = stream.append(BashAction(command="ls"))
    seq1 = stream.append(BashObservation(command="ls", exit_code=0, stdout="", stderr=""))
    seq2 = stream.append(WriteFileAction(path="x.py", content="pass\n"))
    assert (seq0, seq1, seq2) == (0, 1, 2)
    assert len(stream) == 3


def test_history_returns_in_order() -> None:
    stream = EventStream(task_id="t1")
    a = BashAction(command="echo hi")
    o = BashObservation(command="echo hi", exit_code=0, stdout="hi\n", stderr="")
    stream.append(a)
    stream.append(o)
    pairs = stream.history()
    assert [seq for seq, _ in pairs] == [0, 1]
    assert pairs[0][1] is a
    assert pairs[1][1] is o


def test_iter_since_filters_by_seq() -> None:
    stream = EventStream(task_id="t1")
    for i in range(5):
        stream.append(BashAction(command=f"c{i}"))
    tail = list(stream.iter_since(3))
    assert [seq for seq, _ in tail] == [3, 4]


def test_append_rejects_non_event() -> None:
    stream = EventStream(task_id="t1")
    with pytest.raises(TypeError):
        stream.append("not an event")  # type: ignore[arg-type]


def test_to_envelopes_roundtrip() -> None:
    stream = EventStream(task_id="t1")
    stream.append(WriteFileAction(path="a.py", content="pass\n"))
    stream.append(FileWriteObservation(path="a.py", bytes_written=5, created=True))
    envelopes = stream.to_envelopes()
    assert len(envelopes) == 2
    assert envelopes[0]["kind"] == "action"
    assert envelopes[0]["type_name"] == "WriteFileAction"
    assert envelopes[0]["payload"]["path"] == "a.py"
    assert envelopes[1]["kind"] == "observation"
    assert envelopes[1]["type_name"] == "FileWriteObservation"


def test_persist_jsonl_writes_one_line_per_event(tmp_path: Path) -> None:
    stream = EventStream(task_id="t1")
    stream.append(BashAction(command="ls"))
    stream.append(BashObservation(command="ls", exit_code=0, stdout="", stderr=""))
    out = tmp_path / "events.jsonl"
    stream.persist_jsonl(out)
    lines = out.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 2
    records = [json.loads(line) for line in lines]
    assert records[0]["type_name"] == "BashAction"
    assert records[1]["type_name"] == "BashObservation"
    assert records[0]["seq"] == 0
    assert records[1]["seq"] == 1


def test_last_returns_latest_or_none() -> None:
    stream = EventStream(task_id="t1")
    assert stream.last() is None
    action = BashAction(command="pwd")
    stream.append(action)
    assert stream.last() is action
