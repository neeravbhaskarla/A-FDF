"""dependency_upgrade blueprint — micro-agent, no LLM planning (CLAUDE.md §10).

v1 stub: emits a pair of BashActions that a real dependency_upgrade micro
agent would produce. The validation gates still run to prove the pipeline.
"""

from __future__ import annotations

from event_stream.actions import BashAction, TaskCompletedAction
from orchestrator.blueprints._common import BlueprintContext, verify_files_exist
from orchestrator.escalation import EscalationDecider
from orchestrator.graph import END, StateGraph


def build_graph():
    g = StateGraph()
    decider = EscalationDecider()

    def micro_agent_step(ctx: BlueprintContext) -> None:
        ctx.state.current_node = "micro_agent"
        action = BashAction(
            command="echo 'dependency_upgrade micro-agent stub: pip install -r requirements.txt'",
            timeout=10.0,
            source="dependency_upgrade_micro",
        )
        ctx.state.events.append(action)
        obs = ctx.devbox.execute(action)
        ctx.state.events.append(obs)

    def verify_files(ctx: BlueprintContext) -> str:
        return "ok" if verify_files_exist(ctx) else "missing"

    def lint(ctx: BlueprintContext) -> str:
        res = ctx.tier1.run(ctx.devbox, attempt=1)
        for obs in res.observations:
            ctx.state.events.append(obs)
        return "pass" if res.passed else "escalate"

    def test(ctx: BlueprintContext) -> str:
        res = ctx.tier2.run(ctx.devbox, attempt=1)
        for obs in res.observations:
            ctx.state.events.append(obs)
        return "pass" if res.passed else "escalate"

    def escalation_gate(ctx: BlueprintContext) -> str:
        return decider.decide(state=ctx.state, tier1_ok=True, tier2_ok=False, devbox=ctx.devbox)

    def finish(ctx: BlueprintContext) -> None:
        ctx.state.events.append(
            TaskCompletedAction(task_id=ctx.state.task_id, outcome="completed", source="orchestrator")
        )

    g.add_node("micro", micro_agent_step)
    g.add_node("verify_files", verify_files)
    g.add_node("lint", lint)
    g.add_node("test", test)
    g.add_node("escalation_gate", escalation_gate)
    g.add_node("finish", finish)

    g.set_entry("micro")
    g.add_edge("micro", "verify_files")
    g.add_conditional_edges(
        "verify_files",
        router=lambda _: "ok",
        targets={"ok": "lint", "missing": "escalation_gate"},
    )
    g.add_conditional_edges(
        "lint",
        router=lambda _: "pass",
        targets={"pass": "test", "escalate": "escalation_gate"},
    )
    g.add_conditional_edges(
        "test",
        router=lambda _: "pass",
        targets={"pass": "finish", "escalate": "escalation_gate"},
    )
    g.add_conditional_edges(
        "escalation_gate",
        router=lambda _: "escalated",
        targets={"proceed_to_pr": "finish", "escalated": END},
    )
    g.add_edge("finish", END)
    return g.compile()
