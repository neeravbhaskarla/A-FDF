"""Tier 3: escalation (CLAUDE.md §4).

Emits a HumanInterventionAction describing the failure, and signals the
runtime to pause (not destroy) the devbox so an engineer can inspect it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from event_stream.actions import HumanInterventionAction
from runtime.devbox import Devbox


@dataclass
class EscalationOutcome:
    action: HumanInterventionAction
    paused: bool


class Tier3EscalationGate:
    def emit(
        self,
        *,
        reason: str,
        context: Optional[dict[str, Any]] = None,
        devbox: Optional[Devbox] = None,
    ) -> EscalationOutcome:
        action = HumanInterventionAction(
            reason=reason,
            tier=3,
            context=context or {},
            source="tier3_escalate",
        )
        paused = False
        if devbox is not None:
            try:
                devbox.pause()
                paused = True
            except Exception:  # noqa: BLE001
                paused = False
        return EscalationOutcome(action=action, paused=paused)
