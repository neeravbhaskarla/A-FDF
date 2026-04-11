"""BaseAgent ABC (CLAUDE.md §3.3).

Every agent implements ``step(state) -> Action``. Agents MUST NOT touch the
filesystem, spawn processes, or call tools directly. They return an Action
describing what should happen; the runtime executes it.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import ClassVar

from agent_hub.state import AgentState
from event_stream.actions import Action


class BaseAgent(ABC):
    """Abstract base for all agents."""

    name: ClassVar[str] = "base_agent"
    description: ClassVar[str] = "Abstract base agent — subclass and implement step()."
    model: ClassVar[str] = "claude-sonnet-4-6"

    def __init__(self, llm_client=None) -> None:
        # llm_client is optional: gates and stubs can skip it entirely
        self._llm = llm_client

    @abstractmethod
    def step(self, state: AgentState) -> Action:
        """Return exactly one Action. The orchestrator executes it, appends
        the resulting Observation to the event stream, and calls step() again.

        Implementations MUST be pure with respect to the filesystem and
        external services — all side effects happen through the returned
        Action and the runtime's execution of it.
        """
        raise NotImplementedError

    # ---------------------------------------------------------------- helpers

    def info(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "model": self.model,
        }
