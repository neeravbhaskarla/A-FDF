"""Blueprint discovery routes."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from gateway.models import BlueprintInfo, BlueprintsResponse
from orchestrator import get_blueprint, list_blueprints

router = APIRouter(prefix="/blueprints", tags=["blueprints"])


_DESCRIPTIONS = {
    "bug_fix": "Analyze → code → lint → test → escalate/PR. 1 lint retry, 2 test retries.",
    "feature_delivery": "Analyze → implement → add_tests → lint → test → escalate/PR.",
    "dependency_upgrade": "Micro-agent-only; no LLM planning. Bumps a pin and runs tests.",
    "refactor": "Stub in v1 — structurally identical to bug_fix.",
    "pom_vuln_fix": (
        "Scan pom.xml with OWASP Dependency-Check → triage highest-CVSS → pom_bump → "
        "Maven static + verify → rescan → local delivery. v1 target-domain blueprint."
    ),
}


@router.get("", response_model=BlueprintsResponse, summary="List registered blueprints")
def get_all_blueprints() -> BlueprintsResponse:
    items: list[BlueprintInfo] = []
    for name in list_blueprints():
        graph = get_blueprint(name)()
        items.append(
            BlueprintInfo(
                name=name,
                description=_DESCRIPTIONS.get(name, ""),
                nodes=list(graph._g.nodes.keys()),  # noqa: SLF001
            )
        )
    return BlueprintsResponse(blueprints=items)


@router.get("/{name}", response_model=BlueprintInfo, summary="Get a blueprint's definition")
def get_one(name: str) -> BlueprintInfo:
    if name not in list_blueprints():
        raise HTTPException(status_code=404, detail=f"Unknown blueprint {name!r}")
    graph = get_blueprint(name)()
    return BlueprintInfo(
        name=name,
        description=_DESCRIPTIONS.get(name, ""),
        nodes=list(graph._g.nodes.keys()),  # noqa: SLF001
    )
