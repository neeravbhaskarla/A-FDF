"""Stripe-style 3-tier validation gates (CLAUDE.md §4).

Hard rules:
- Tier 1 (lint + type):  5-10s budget,  1 fix attempt
- Tier 2 (tests):        120s budget,   2 fix attempts
- Tier 3 (escalate):     emit HumanInterventionAction, pause devbox

All gates are pure Python with NO LLM calls.
"""

from validation.tier1_static import Tier1StaticGate
from validation.tier2_tests import Tier2TestsGate
from validation.tier3_escalate import Tier3EscalationGate

__all__ = ["Tier1StaticGate", "Tier2TestsGate", "Tier3EscalationGate"]
