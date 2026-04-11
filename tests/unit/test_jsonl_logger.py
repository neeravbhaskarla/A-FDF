"""Tests for observability/jsonl_logger.py + config/loader.py."""

from __future__ import annotations

import json
from pathlib import Path

from config.loader import (
    GlobalConfig,
    ProjectConfig,
    load_global,
    load_project,
    save_global,
    save_project,
)
from event_stream.actions import BashAction
from event_stream.observations import BashObservation
from event_stream.stream import EventStream
from observability.jsonl_logger import JsonlLogger


def test_jsonl_logger_writes_one_line_per_event(tmp_path: Path) -> None:
    logger = JsonlLogger("task_abc", tmp_path)
    stream = EventStream(task_id="task_abc", on_append=logger.on_append)

    stream.append(BashAction(command="ls", source="test"))
    stream.append(
        BashObservation(command="ls", exit_code=0, stdout="a b", stderr="")
    )
    logger.close()

    lines = (tmp_path / "task_abc.jsonl").read_text().splitlines()
    assert len(lines) == 2
    envelopes = [json.loads(line) for line in lines]
    assert envelopes[0]["type_name"] == "BashAction"
    assert envelopes[0]["seq"] == 0
    assert envelopes[1]["type_name"] == "BashObservation"
    assert envelopes[1]["seq"] == 1


def test_jsonl_logger_survives_mid_run_crash(tmp_path: Path) -> None:
    """Killing before close() still leaves a readable partial log."""
    logger = JsonlLogger("task_crash", tmp_path)
    stream = EventStream(task_id="task_crash", on_append=logger.on_append)
    stream.append(BashAction(command="ls", source="test"))
    # simulate a crash — DON'T call logger.close()
    lines = (tmp_path / "task_crash.jsonl").read_text().splitlines()
    assert len(lines) == 1


def test_global_config_roundtrip(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    cfg = GlobalConfig(theme="light", default_model="claude-opus-4-6")
    save_global(cfg, path)
    loaded = load_global(path)
    assert loaded.theme == "light"
    assert loaded.default_model == "claude-opus-4-6"


def test_project_config_roundtrip(tmp_path: Path) -> None:
    cfg = ProjectConfig(
        allowed_tools=["bash(deadbeef00)"], total_cost_usd=1.23
    )
    save_project(cfg, tmp_path)
    loaded = load_project(tmp_path)
    assert loaded.allowed_tools == ["bash(deadbeef00)"]
    assert loaded.total_cost_usd == 1.23


def test_project_config_missing_returns_default(tmp_path: Path) -> None:
    loaded = load_project(tmp_path)
    assert loaded.allowed_tools == []
    assert loaded.total_cost_usd == 0.0
