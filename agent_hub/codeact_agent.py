"""CodeAct agent — generalist (planning + coding + test). Stub in v1."""

from __future__ import annotations

from typing import ClassVar

from agent_hub.base_agent import BaseAgent
from agent_hub.state import AgentState
from event_stream.actions import Action


class CodeActAgent(BaseAgent):
    name: ClassVar[str] = "codeact_agent"
    description: ClassVar[str] = "Generalist agent — deferred to v2."
    model: ClassVar[str] = "claude-sonnet-4-6"

    def step(self, state: AgentState) -> Action:
        raise NotImplementedError(
            "CodeActAgent is a v2 feature. Use the planning_agent + coding_agent + review_agent "
            "triple via the bug_fix or feature_delivery blueprint instead."
        )
