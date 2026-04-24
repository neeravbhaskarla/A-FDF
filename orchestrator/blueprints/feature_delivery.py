"""feature_delivery blueprint (CLAUDE.md §10).

Like bug_fix, but adds an extra `code` pass after the first one so the
coding agent can implement tests before the validation loop begins. The
validation gates are identical (CLAUDE.md §4).
"""

from __future__ import annotations

from orchestrator.blueprints._common import BlueprintContext, run_agent_turn, verify_files_exist
from orchestrator.escalation import EscalationDecider
from orchestrator.graph import END, StateGraph


def build_graph():
    g = StateGraph()
    decider = EscalationDecider()

    def analyze(ctx: BlueprintContext) -> None:
        run_agent_turn(ctx, "planning_agent", max_iters=6)

    def implement(ctx: BlueprintContext) -> None:
        run_agent_turn(ctx, "coding_agent", max_iters=10)

    def add_tests(ctx: BlueprintContext) -> None:
        run_agent_turn(ctx, "coding_agent", max_iters=8)

    def fix_lint(ctx: BlueprintContext) -> None:
        ctx.state.retries.tier1_attempts += 1
        run_agent_turn(ctx, "coding_agent", max_iters=6)

    def fix_tests(ctx: BlueprintContext) -> None:
        ctx.state.retries.tier2_attempts += 1
        run_agent_turn(ctx, "coding_agent", max_iters=8)

    def create_pr(ctx: BlueprintContext) -> None:
        run_agent_turn(ctx, "review_agent", max_iters=2)

    def verify_files(ctx: BlueprintContext) -> str:
        return "ok" if verify_files_exist(ctx) else "missing"

    def lint(ctx: BlueprintContext) -> str:
        attempt = ctx.state.retries.tier1_attempts + 1
        res = ctx.tier1.run(ctx.devbox, attempt=attempt)
        for obs in res.observations:
            ctx.state.events.append(obs)
        if res.passed:
            return "pass"
        if ctx.state.retries.tier1_attempts >= 1:
            return "escalate"
        return "fail"

    def test(ctx: BlueprintContext) -> str:
        attempt = ctx.state.retries.tier2_attempts + 1
        res = ctx.tier2.run(ctx.devbox, attempt=attempt)
        for obs in res.observations:
            ctx.state.events.append(obs)
        if res.passed:
            return "pass"
        if ctx.state.retries.tier2_attempts >= 2:
            return "escalate"
        return "fail"

    def escalation_gate(ctx: BlueprintContext) -> str:
        return decider.decide(state=ctx.state, tier1_ok=True, tier2_ok=False, devbox=ctx.devbox)

    g.add_node("analyze", analyze)
    g.add_node("verify_files", verify_files)
    g.add_node("implement", implement)
    g.add_node("add_tests", add_tests)
    g.add_node("lint", lint)
    g.add_node("fix_lint", fix_lint)
    g.add_node("test", test)
    g.add_node("fix_tests", fix_tests)
    g.add_node("escalation_gate", escalation_gate)
    g.add_node("create_pr", create_pr)

    g.set_entry("analyze")
    g.add_edge("analyze", "implement")
    g.add_edge("implement", "verify_files")
    g.add_conditional_edges(
        "verify_files",
        router=lambda _: "ok",
        targets={"ok": "add_tests", "missing": "implement"},
    )
    g.add_edge("add_tests", "lint")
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
