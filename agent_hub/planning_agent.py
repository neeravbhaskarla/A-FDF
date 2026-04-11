"""Planning agent — uses claude-opus-4-6 for higher reasoning (CLAUDE.md §7).

Analyzes the task against the repo state, proposes a plan, and returns its
first concrete Action. A full plan is stored on state.scratch["plan"] so
subsequent nodes can read it.

In v1 the plan is a list of step descriptors; future versions may emit a
richer structured plan.
"""

from __future__ import annotations

import json
import re
from typing import ClassVar

from agent_hub.base_agent import BaseAgent
from agent_hub.state import AgentState
from event_stream.actions import (
    Action,
    AgentDelegateAction,
    ReadFileAction,
    TaskCompletedAction,
)
from event_stream.observations import FileReadObservation
from llm.client import LLMClient, LLMMessage

SYSTEM_PROMPT = """You are the Planning Agent in an autonomous SDLC framework.

You are given a task description and a workspace path. Your job is to:
1. Decide which files to inspect first.
2. Return a JSON plan of the form:
   {"read_files": ["<path1>", "<path2>"], "delegate": {"agent": "coding_agent", "subtask": "..."}}
3. Keep the list of files short (at most 3).

Respond with ONLY the JSON object, no prose.
"""


class PlanningAgent(BaseAgent):
    name: ClassVar[str] = "planning_agent"
    description: ClassVar[str] = "Analyzes the task and produces an initial plan."
    model: ClassVar[str] = "claude-opus-4-6"

    def __init__(self, llm_client: LLMClient) -> None:
        super().__init__(llm_client=llm_client)

    def step(self, state: AgentState) -> Action:
        scratch = state.scratch
        plan = scratch.get("planning_agent_plan")

        # First visit: ask the LLM for a plan.
        if plan is None:
            plan = self._make_plan(state)
            scratch["planning_agent_plan"] = plan
            scratch["planning_agent_files_to_read"] = list(plan.get("read_files", []))

        # Read pending files one at a time.
        files_to_read: list[str] = scratch.get("planning_agent_files_to_read", [])
        already_read = {
            o.path
            for o in state.events.events()
            if isinstance(o, FileReadObservation)
        }

        for path in list(files_to_read):
            if path in already_read:
                files_to_read.remove(path)
                continue
            scratch["planning_agent_files_to_read"] = files_to_read
            return ReadFileAction(path=path, source=self.name)

        # All files read — delegate to coding agent.
        delegate = plan.get("delegate") or {
            "agent": "coding_agent",
            "subtask": state.task,
        }
        if scratch.get("planning_agent_delegated"):
            return TaskCompletedAction(
                task_id=state.task_id,
                outcome="completed",
                source=self.name,
            )
        scratch["planning_agent_delegated"] = True
        return AgentDelegateAction(
            target=delegate.get("agent", "coding_agent"),
            subtask=delegate.get("subtask", state.task),
            inputs={"plan": plan},
            source=self.name,
        )

    # ------------------------------------------------------------------ LLM

    def _make_plan(self, state: AgentState) -> dict:
        if self._llm is None:
            return {"read_files": [], "delegate": {"agent": "coding_agent", "subtask": state.task}}
        resp = self._llm.complete(
            model=self.model,
            messages=[
                LLMMessage(role="user", content=_build_user_prompt(state)),
            ],
            system=SYSTEM_PROMPT,
            max_tokens=1024,
            temperature=0.2,
        )
        return _parse_plan(resp.text) or {
            "read_files": [],
            "delegate": {"agent": "coding_agent", "subtask": state.task},
        }


def _build_user_prompt(state: AgentState) -> str:
    md = state.metadata
    return (
        f"Task: {state.task}\n"
        f"Repo path (devbox): {md.workspace_path or md.repo_path}\n"
        f"Branch: {md.branch}\n"
        f"Blueprint: {md.blueprint}\n"
        "Respond with the JSON plan now."
    )


def _parse_plan(text: str) -> dict | None:
    # Pull the first {...} block out of the response.
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
