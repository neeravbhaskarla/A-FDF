"""refactor blueprint — stub graph in v1 that delegates to bug_fix's shape."""

from __future__ import annotations

from orchestrator.blueprints import bug_fix


def build_graph():
    # Structurally identical to bug_fix for v1. A full refactor blueprint
    # would add an architecture-analysis node and a cross-file impact pass.
    return bug_fix.build_graph()
