"""Review agent — drafts the PR title/body and returns CreatePRAction (CLAUDE.md §7)."""

from __future__ import annotations

import json
import re
from typing import ClassVar

from agent_hub.base_agent import BaseAgent
from agent_hub.state import AgentState
from event_stream.actions import Action, CreatePRAction, LocalDeliveryAction
from event_stream.observations import CIObservation
from llm.client import LLMClient, LLMMessage

SYSTEM_PROMPT = """You are the Review Agent in an autonomous SDLC framework.

You are handed a completed change (all validation tiers passing) and must
draft a pull request. Return a single JSON object:

  {"title": "<short title>", "body": "<markdown body>"}

The body should explain WHAT changed and WHY, reference any failing checks
that were fixed, and include a "Tests" section describing how you verified
the change. Respond with ONLY the JSON object, no prose.
"""


class ReviewAgent(BaseAgent):
    name: ClassVar[str] = "review_agent"
    description: ClassVar[str] = "Drafts the PR title and body, then returns CreatePRAction."
    model: ClassVar[str] = "claude-sonnet-4-6"

    def __init__(self, llm_client: LLMClient) -> None:
        super().__init__(llm_client=llm_client)

    def step(self, state: AgentState) -> Action:
        decision = self._ask_llm(state)
        title = decision.get("title") or f"[agentic] {state.task[:60]}"
        body = decision.get("body") or _default_body(state)

        delivery = state.metadata.extra.get("delivery") or {}
        mode = str(delivery.get("mode", "pr")).lower()
        if mode == "local_folder":
            destination = str(delivery.get("destination") or "").strip()
            if not destination:
                raise ValueError(
                    "delivery.mode='local_folder' requires delivery.destination"
                )
            return LocalDeliveryAction(
                destination=destination,
                title=title,
                body=body,
                overwrite=bool(delivery.get("overwrite", False)),
                source=self.name,
            )

        branch = f"agentic/{state.task_id}"
        return CreatePRAction(
            title=title,
            body=body,
            branch=branch,
            base=state.metadata.branch,
            draft=False,
            source=self.name,
        )

    def _ask_llm(self, state: AgentState) -> dict:
        if self._llm is None:
            return {}
        tiers_summary = _summarize_tiers(state)
        user = (
            f"Task: {state.task}\n"
            f"Task id: {state.task_id}\n"
            f"Validation summary:\n{tiers_summary}\n\n"
            "Return the JSON decision now."
        )
        resp = self._llm.complete(
            model=self.model,
            messages=[LLMMessage(role="user", content=user)],
            system=SYSTEM_PROMPT,
            max_tokens=1024,
            temperature=0.2,
        )
        return _parse(resp.text) or {}


def _summarize_tiers(state: AgentState) -> str:
    rows = []
    for evt in state.events.events():
        if isinstance(evt, CIObservation):
            flag = "PASS" if evt.passed else "FAIL"
            rows.append(f"- tier {evt.tier} {evt.tool} attempt {evt.attempt}: {flag}")
    return "\n".join(rows) or "(no CI observations recorded)"


def _default_body(state: AgentState) -> str:
    return (
        f"## Summary\n\nAutomated change by the enterprise-agentic framework.\n\n"
        f"**Task:** {state.task}\n"
        f"**Task ID:** {state.task_id}\n\n"
        f"## Validation\n\n{_summarize_tiers(state)}\n"
    )


def _parse(text: str) -> dict | None:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
