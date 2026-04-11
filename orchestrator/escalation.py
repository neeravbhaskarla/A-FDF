"""Escalation graph node (CLAUDE.md §4).

Called by every blueprint after the tier-2 retry budget is exhausted.
Always proceeds to PR creation only when both tier-1 and tier-2 are passing
on the last attempt; otherwise it hands off to the human via tier 3.
"""

from __future__ import annotations

from typing import Literal

from agent_hub.state import AgentState
from runtime.devbox import Devbox
from validation.tier3_escalate import Tier3EscalationGate

Outcome = Literal["proceed_to_pr", "escalated"]


class EscalationDecider:
    """Pure-Python node. No LLM calls (CLAUDE.md §11)."""

    def __init__(self) -> None:
        self._tier3 = Tier3EscalationGate()

    def decide(
        self,
        *,
        state: AgentState,
        tier1_ok: bool,
        tier2_ok: bool,
        devbox: Devbox,
    ) -> Outcome:
        if tier1_ok and tier2_ok:
            return "proceed_to_pr"
        reason_bits = []
        if not tier1_ok:
            reason_bits.append("tier1 (lint/type) still failing after 1 retry")
        if not tier2_ok:
            reason_bits.append("tier2 (tests) still failing after 2 retries")
        reason = "; ".join(reason_bits) or "unknown failure"

        outcome = self._tier3.emit(
            reason=reason,
            context={
                "task_id": state.task_id,
                "current_node": state.current_node,
                "tier1_attempts": state.retries.tier1_attempts,
                "tier2_attempts": state.retries.tier2_attempts,
            },
            devbox=devbox,
        )
        state.events.append(outcome.action)
        return "escalated"
