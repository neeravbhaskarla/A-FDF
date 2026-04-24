"""pom_vuln_fix blueprint — the first target-domain blueprint (CLAUDE.md §3.4).

Ordered nodes::

    scan_deps → triage → verify_pom_exists → bump →
      static → fix_static? → verify → fix_verify? →
        rescan → (loop to triage once) →
          escalation_gate → create_pr

The LLM never decides whether a gate runs — the graph mandates it (Stripe
Minions rule). The two LLM decision points are:

- **triage**: pick the highest-CVSS coordinate and the minimum patched
  version. Emits a ``PomBumpAction`` (*not* a raw ``WriteFileAction`` — the
  deterministic ``pom_parser`` does the edit so the diff stays minimal).
- **fix_static / fix_verify**: only reachable on tier-1 / tier-2 failure.

Retry budgets (hard): tier1=1, tier2=2, rescan→triage loop bounded by
``state.scratch["rescan_loops"] < 1``. Exceeding any budget hands off to
the existing ``EscalationDecider`` — this blueprint does *not* reinvent
escalation.
"""

from __future__ import annotations

from event_stream.actions_java import OwaspDepCheckAction
from event_stream.observations_java import OwaspDepCheckObservation
from orchestrator.blueprints._common import BlueprintContext, run_agent_turn
from orchestrator.escalation import EscalationDecider
from orchestrator.graph import END, StateGraph

# Where in ``state.scratch`` we persist the triage pick and the rescan
# counter. Kept in constants so the graph and the agents (which read
# scratch to build prompts) can't drift apart.
_SCRATCH_PICK = "pom_vuln_fix.pick"          # dict: {group_id, artifact_id, new_version, cve_id}
_SCRATCH_RESCAN_LOOPS = "pom_vuln_fix.rescan_loops"
_MAX_RESCAN_LOOPS = 1


def build_graph():
    g = StateGraph()
    decider = EscalationDecider()

    # --- Deterministic gates ---------------------------------------------

    def scan_deps(ctx: BlueprintContext) -> None:
        """Run OWASP Dependency-Check against the workspace pom.xml."""
        ctx.state.current_node = "scan_deps"
        action = OwaspDepCheckAction(pom_path="pom.xml", source="pom_vuln_fix")
        ctx.state.events.append(action)
        obs = ctx.devbox.execute(action)
        ctx.state.events.append(obs)

    def verify_pom_exists(ctx: BlueprintContext) -> str:
        """Cheap sanity check: is the pom the triage step pointed at on disk?"""
        from pathlib import Path

        ctx.state.current_node = "verify_pom_exists"
        pick = ctx.state.scratch.get(_SCRATCH_PICK) or {}
        # If triage produced no pick there's nothing to bump — escalate.
        if not pick:
            return "missing"
        pom_rel = pick.get("pom_path", "pom.xml")
        full = Path(ctx.devbox.workspace_path) / pom_rel
        return "ok" if full.exists() else "missing"

    def static(ctx: BlueprintContext) -> str:
        """Tier 1 dispatcher — Maven Checkstyle + SpotBugs for Maven repos."""
        ctx.state.current_node = "static"
        attempt = ctx.state.retries.tier1_attempts + 1
        result = ctx.tier1.run(ctx.devbox, attempt=attempt)
        for obs in result.observations:
            ctx.state.events.append(obs)
        if result.passed:
            return "pass"
        if ctx.state.retries.tier1_attempts >= 1:
            return "escalate"
        return "fail"

    def verify(ctx: BlueprintContext) -> str:
        """Tier 2 dispatcher — ``mvn verify`` on changed modules."""
        ctx.state.current_node = "verify"
        attempt = ctx.state.retries.tier2_attempts + 1
        result = ctx.tier2.run(ctx.devbox, attempt=attempt)
        for obs in result.observations:
            ctx.state.events.append(obs)
        if result.passed:
            return "pass"
        if ctx.state.retries.tier2_attempts >= 2:
            return "escalate"
        return "fail"

    def rescan(ctx: BlueprintContext) -> str:
        """Re-run OWASP Dependency-Check after the bump + verify succeed.

        If the offending CVE is *still* present (transitive pinning
        needed), loop back to ``triage`` — but only once. The bounded loop
        keeps blueprint execution deterministic; if a single bump can't
        fix it, an engineer should look.
        """
        ctx.state.current_node = "rescan"
        action = OwaspDepCheckAction(pom_path="pom.xml", source="pom_vuln_fix_rescan")
        ctx.state.events.append(action)
        obs = ctx.devbox.execute(action)
        ctx.state.events.append(obs)

        loops = int(ctx.state.scratch.get(_SCRATCH_RESCAN_LOOPS, 0))
        picked_cve = (ctx.state.scratch.get(_SCRATCH_PICK) or {}).get("cve_id", "")
        still_present = (
            isinstance(obs, OwaspDepCheckObservation)
            and any(f.cve_id == picked_cve for f in obs.findings)
        )

        if not still_present:
            return "clean"
        if loops >= _MAX_RESCAN_LOOPS:
            return "escalate"
        ctx.state.scratch[_SCRATCH_RESCAN_LOOPS] = loops + 1
        return "loop"

    def escalation_gate(ctx: BlueprintContext) -> str:
        ctx.state.current_node = "escalation_gate"
        return decider.decide(
            state=ctx.state,
            tier1_ok=True,       # reached via explicit escalate branches only
            tier2_ok=False,
            devbox=ctx.devbox,
        )

    # --- LLM nodes --------------------------------------------------------

    def triage(ctx: BlueprintContext) -> None:
        """planning_agent picks highest-CVSS coord + min patched version.

        The agent reads the event stream (which now contains the
        OwaspDepCheckObservation) and writes its pick into
        ``state.scratch[_SCRATCH_PICK]`` before returning. The graph
        downstream reads from scratch, not from the agent's final action.
        """
        ctx.state.current_node = "triage"
        run_agent_turn(ctx, "planning_agent", max_iters=6)

    def bump(ctx: BlueprintContext) -> None:
        """coding_agent emits a PomBumpAction based on scratch["pick"]."""
        ctx.state.current_node = "bump"
        run_agent_turn(ctx, "coding_agent", max_iters=4)

    def fix_static(ctx: BlueprintContext) -> None:
        ctx.state.current_node = "fix_static"
        ctx.state.retries.tier1_attempts += 1
        run_agent_turn(ctx, "coding_agent", max_iters=6)

    def fix_verify(ctx: BlueprintContext) -> None:
        ctx.state.current_node = "fix_verify"
        ctx.state.retries.tier2_attempts += 1
        run_agent_turn(ctx, "coding_agent", max_iters=8)

    def create_pr(ctx: BlueprintContext) -> None:
        """review_agent emits a LocalDeliveryAction (v1 stand-in for MR).

        PR body should reference CVE id, old/new version, and advisory
        link — the agent prompt owns that formatting; the blueprint only
        guarantees the node runs.
        """
        ctx.state.current_node = "create_pr"
        run_agent_turn(ctx, "review_agent", max_iters=2)

    # --- Wire -------------------------------------------------------------

    g.add_node("scan_deps", scan_deps)
    g.add_node("triage", triage)
    g.add_node("verify_pom_exists", verify_pom_exists)
    g.add_node("bump", bump)
    g.add_node("static", static)
    g.add_node("fix_static", fix_static)
    g.add_node("verify", verify)
    g.add_node("fix_verify", fix_verify)
    g.add_node("rescan", rescan)
    g.add_node("escalation_gate", escalation_gate)
    g.add_node("create_pr", create_pr)

    g.set_entry("scan_deps")
    g.add_edge("scan_deps", "triage")
    g.add_edge("triage", "verify_pom_exists")
    g.add_conditional_edges(
        "verify_pom_exists",
        router=lambda _: "ok",
        targets={"ok": "bump", "missing": "escalation_gate"},
    )
    g.add_edge("bump", "static")
    g.add_conditional_edges(
        "static",
        router=lambda _: "pass",
        targets={"pass": "verify", "fail": "fix_static", "escalate": "escalation_gate"},
    )
    g.add_edge("fix_static", "static")
    g.add_conditional_edges(
        "verify",
        router=lambda _: "pass",
        targets={"pass": "rescan", "fail": "fix_verify", "escalate": "escalation_gate"},
    )
    g.add_edge("fix_verify", "verify")
    g.add_conditional_edges(
        "rescan",
        router=lambda _: "clean",
        targets={
            "clean": "create_pr",
            "loop": "triage",
            "escalate": "escalation_gate",
        },
    )
    g.add_conditional_edges(
        "escalation_gate",
        router=lambda _: "escalated",
        targets={"proceed_to_pr": "create_pr", "escalated": END},
    )
    g.add_edge("create_pr", END)
    return g.compile()
