"""Coding agent — writes files, runs tests, fixes lint errors (CLAUDE.md §7).

The agent expects the LLM to return a JSON object of one of these shapes:

  {"write_file": {"path": "...", "content": "..."}}
  {"bash": {"command": "...", "timeout": 30}}
  {"done": true}

The agent returns exactly one Action per step(). Subsequent step() calls
receive the full event history and can respond to CIObservation failures.
"""

from __future__ import annotations

import json
import re
from typing import ClassVar

from agent_hub.base_agent import BaseAgent
from agent_hub.state import AgentState
from event_stream.actions import (
    Action,
    BashAction,
    HumanInterventionAction,
    TaskCompletedAction,
    WriteFileAction,
)
from event_stream.observations import CIObservation, FileWriteObservation
from llm.client import LLMClient, LLMMessage

SYSTEM_PROMPT = """You are the Coding Agent in an autonomous SDLC framework.

You receive a task description, the recent event history, and optionally a
failing CI observation. Your job is to return exactly ONE JSON object of one
of these shapes:

  {"write_file": {"path": "<relative path>", "content": "<full file content>"}}
  {"bash":       {"command": "<shell command>", "timeout": 30}}
  {"done":       true}

Rules:
- Write full file contents, not patches.
- Use relative paths from the workspace root.
- Prefer `write_file` for code changes and `bash` for investigating/reading.
- A "Files written so far" section shows every file you have already written
  in this task with its CURRENT content. Treat it as ground truth.
- When writing tests, import ONLY symbols that actually exist in the files
  listed in "Files written so far". Never invent function names. If a symbol
  you need is missing, first update the source file to add it, then write
  the test that imports it.
- DO NOT run pytest, linters, type checkers, or any validation commands
  yourself. The framework runs validation gates (ruff, mypy, pytest) after
  you return {"done": true}. Running them yourself wastes a turn and, if
  you repeat the same command, the runtime will escalate the task as stuck.
- Once the source file(s) and the test file(s) are written, return
  {"done": true}. Do not "verify" anything — the gates will.
- If a CI failure is reported back to you, fix the underlying code with
  write_file and then return {"done": true} again. Do not rerun the tests.

Respond with ONLY the JSON object, no prose.
"""


class CodingAgent(BaseAgent):
    name: ClassVar[str] = "coding_agent"
    description: ClassVar[str] = "Writes files, runs commands, and fixes failing checks."
    model: ClassVar[str] = "claude-sonnet-4-6"

    def __init__(self, llm_client: LLMClient) -> None:
        super().__init__(llm_client=llm_client)

    def step(self, state: AgentState) -> Action:
        decision = self._ask_llm(state)

        if decision.get("done"):
            return TaskCompletedAction(
                task_id=state.task_id,
                outcome="completed",
                source=self.name,
            )

        if "write_file" in decision:
            wf = decision["write_file"]
            return WriteFileAction(
                path=str(wf.get("path", "")),
                content=str(wf.get("content", "")),
                source=self.name,
            )

        if "bash" in decision:
            b = decision["bash"]
            return BashAction(
                command=str(b.get("command", "echo noop")),
                timeout=float(b.get("timeout", 30)),
                source=self.name,
            )

        # No valid decision shape. Surface this rather than silently looping on
        # `ls -la` — the runtime loop detector would trip eventually, but an
        # explicit escalation is cleaner and easier to debug.
        return HumanInterventionAction(
            reason="coding_agent LLM returned an unparseable or empty decision",
            source=self.name,
        )

    # ------------------------------------------------------------------ LLM

    def _ask_llm(self, state: AgentState) -> dict:
        if self._llm is None:
            return {"done": True}

        messages = [
            LLMMessage(role="user", content=_build_prompt(state)),
        ]
        resp = self._llm.complete(
            model=self.model,
            messages=messages,
            system=SYSTEM_PROMPT,
            max_tokens=3072,
            temperature=0.15,
        )
        return _parse_decision(resp.text) or {}


def _build_prompt(state: AgentState) -> str:
    recent = state.events.history()[-10:]
    history_lines: list[str] = []
    for seq, evt in recent:
        history_lines.append(f"[{seq}] {evt.type_name}: {_summarize(evt)}")

    files_section = _files_written_section(state)

    last_ci = _last_ci(state)
    ci_hint = ""
    if last_ci and not last_ci.passed:
        ci_hint = (
            f"\n\nLast CI failure ({last_ci.tool} tier {last_ci.tier}, attempt {last_ci.attempt}):\n"
            f"{last_ci.details[-1500:]}"
        )

    return (
        f"Task: {state.task}\n"
        f"Workspace: {state.metadata.workspace_path or state.metadata.repo_path}\n"
        f"Current node: {state.current_node}\n"
        f"Recent events:\n" + "\n".join(history_lines) +
        files_section + ci_hint +
        "\n\nReturn the JSON decision now."
    )


def _files_written_section(state: AgentState) -> str:
    """Collect the latest content of every file written during this task.

    Later writes to the same path supersede earlier ones. FileWriteObservation
    confirms the write landed; we pair it with its matching WriteFileAction to
    get the content.
    """
    latest: dict[str, str] = {}
    events = state.events.events()
    pending_write: WriteFileAction | None = None
    for evt in events:
        if isinstance(evt, WriteFileAction):
            pending_write = evt
            continue
        if isinstance(evt, FileWriteObservation) and pending_write is not None:
            latest[pending_write.path] = pending_write.content
            pending_write = None

    if not latest:
        return ""

    parts = ["\n\nFiles written so far (ground truth for symbol lookups):"]
    for path, content in latest.items():
        parts.append(f"\n--- {path} ---\n{content}")
    return "".join(parts)


def _summarize(evt) -> str:
    d = evt.model_dump(mode="json")
    d.pop("timestamp", None)
    d.pop("metadata", None)
    as_str = json.dumps(d, default=str)
    return as_str[:400]


def _last_ci(state: AgentState) -> CIObservation | None:
    for evt in reversed(state.events.events()):
        if isinstance(evt, CIObservation):
            return evt
    return None


def _parse_decision(text: str) -> dict | None:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
