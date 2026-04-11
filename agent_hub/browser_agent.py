"""Browser agent — web research. Stub in v1 (BrowserGym deferred)."""

from __future__ import annotations

from typing import ClassVar

from agent_hub.base_agent import BaseAgent
from agent_hub.state import AgentState
from event_stream.actions import Action


class BrowserAgent(BaseAgent):
    name: ClassVar[str] = "browser_agent"
    description: ClassVar[str] = "Web research agent — deferred to v2."
    model: ClassVar[str] = "claude-sonnet-4-6"

    def step(self, state: AgentState) -> Action:
        raise NotImplementedError(
            "BrowserAgent is a v2 feature (requires BrowserGym). See CLAUDE.md §3.5."
        )
