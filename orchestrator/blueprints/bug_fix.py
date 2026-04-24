"""bug_fix blueprint (CLAUDE.md §3.4, §10).

Ordered nodes:
    analyze → verify_files → code → lint → fix_lint → test → fix_tests → escalate_or_pr → create_pr

Hard rules (CLAUDE.md §4):
- tier 1 (lint): 1 fix attempt
- tier 2 (tests): 2 fix attempts
- All gates are pure Python, NO LLM calls
"""

from __future__ import annotations

from orchestrator.blueprints._common import BlueprintContext, run_agent_turn, verify_files_exist
from orchestrator.escalation import EscalationDecider
from orchestrator.graph import END, StateGraph


def build_graph():
    g = StateGraph()
    decider = EscalationDecider()

    # --- LLM nodes --------------------------------------------------------

    def analyze(ctx: BlueprintContext) -> None:
        run_agent_turn(ctx, "planning_agent", max_iters=6)

    def code(ctx: BlueprintContext) -> None:
        run_agent_turn(ctx, "coding_agent", max_iters=10)

    def fix_lint(ctx: BlueprintContext) -> None:
        ctx.state.retries.tier1_attempts += 1
        run_agent_turn(ctx, "coding_agent", max_iters=6)

    def fix_tests(ctx: BlueprintContext) -> None:
        ctx.state.retries.tier2_attempts += 1
        run_agent_turn(ctx, "coding_agent", max_iters=8)

    def create_pr(ctx: BlueprintContext) -> None:
        run_agent_turn(ctx, "review_agent", max_iters=2)

    # --- Deterministic gates ---------------------------------------------

    def verify_files(ctx: BlueprintContext) -> str:
        ctx.state.current_node = "verify_files"
        return "ok" if verify_files_exist(ctx) else "missing"

    def lint(ctx: BlueprintContext) -> str:
        ctx.state.current_node = "lint"
        attempt = ctx.state.retries.tier1_attempts + 1
        result = ctx.tier1.run(ctx.devbox, attempt=attempt)
        for obs in result.observations:
            ctx.state.events.append(obs)
        if result.passed:
            return "pass"
        if ctx.state.retries.tier1_attempts >= 1:
            return "escalate"
        return "fail"

    def test(ctx: BlueprintContext) -> str:
        ctx.state.current_node = "test"
        attempt = ctx.state.retries.tier2_attempts + 1
        result = ctx.tier2.run(ctx.devbox, attempt=attempt)
        for obs in result.observations:
            ctx.state.events.append(obs)
        if result.passed:
            return "pass"
        if ctx.state.retries.tier2_attempts >= 2:
            return "escalate"
        return "fail"

    def escalation_gate(ctx: BlueprintContext) -> str:
        ctx.state.current_node = "escalation_gate"
        outcome = decider.decide(
            state=ctx.state,
            tier1_ok=True,       # we only reach here from explicit escalate branches
            tier2_ok=False,
            devbox=ctx.devbox,
        )
        return outcome

    # --- Wire ---------------------------------------------------------------

    g.add_node("analyze", analyze)
    g.add_node("verify_files", verify_files)
    g.add_node("code", code)
    g.add_node("lint", lint)
    g.add_node("fix_lint", fix_lint)
    g.add_node("test", test)
    g.add_node("fix_tests", fix_tests)
    g.add_node("escalation_gate", escalation_gate)
    g.add_node("create_pr", create_pr)

    g.set_entry("analyze")
    g.add_edge("analyze", "verify_files")
    g.add_conditional_edges(
        "verify_files",
        router=lambda _: "ok",  # unused fallback
        targets={"ok": "code", "missing": "code"},
    )
    g.add_edge("code", "lint")
    g.add_conditional_edges(
        "lint",
        router=lambda _: "pass",
        targets={"pass": "test", "fail": "fix_lint", "escalate": "escalation_gate"},
    )
    g.add_edge("fix_lint", "lint")
    g.add_conditional_edges(
        "test",
        router=lambda _: "pass",
        targets={"pass": "create_pr", "fail": "fix_tests", "escalate": "escalation_gate"},
    )
    g.add_edge("fix_tests", "test")
    g.add_conditional_edges(
        "escalation_gate",
        router=lambda _: "escalated",
        targets={"proceed_to_pr": "create_pr", "escalated": END},
    )
    g.add_edge("create_pr", END)
    return g.compile()
