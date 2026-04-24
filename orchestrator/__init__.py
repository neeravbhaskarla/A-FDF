"""Blueprint orchestrator (CLAUDE.md §3.4).

Blueprints are registered here. Each blueprint is a LangGraph graph
alternating LLM (creative) steps with deterministic (gate) steps.
"""

from collections.abc import Callable

from orchestrator.blueprints import (
    bug_fix,
    dependency_upgrade,
    feature_delivery,
    pom_vuln_fix,
    refactor,
)

BLUEPRINTS: dict[str, Callable] = {
    "bug_fix": bug_fix.build_graph,
    "feature_delivery": feature_delivery.build_graph,
    "dependency_upgrade": dependency_upgrade.build_graph,
    "refactor": refactor.build_graph,
    "pom_vuln_fix": pom_vuln_fix.build_graph,
}


def get_blueprint(name: str) -> Callable:
    if name not in BLUEPRINTS:
        raise ValueError(f"Unknown blueprint: {name!r}. Available: {list(BLUEPRINTS)}")
    return BLUEPRINTS[name]


def list_blueprints() -> list[str]:
    return list(BLUEPRINTS.keys())


__all__ = ["BLUEPRINTS", "get_blueprint", "list_blueprints"]
