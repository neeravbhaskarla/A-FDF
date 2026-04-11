"""Agent discovery routes."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from agent_hub.browser_agent import BrowserAgent
from agent_hub.codeact_agent import CodeActAgent
from agent_hub.coding_agent import CodingAgent
from agent_hub.planning_agent import PlanningAgent
from agent_hub.review_agent import ReviewAgent
from gateway.models import AgentInfo, AgentsResponse

router = APIRouter(prefix="/agents", tags=["agents"])

_AGENT_CLASSES = {
    "planning_agent": PlanningAgent,
    "coding_agent": CodingAgent,
    "review_agent": ReviewAgent,
    "codeact_agent": CodeActAgent,
    "browser_agent": BrowserAgent,
}


@router.get("", response_model=AgentsResponse, summary="List agents")
def list_agents() -> AgentsResponse:
    items: list[AgentInfo] = []
    for cls in _AGENT_CLASSES.values():
        items.append(
            AgentInfo(name=cls.name, description=cls.description, model=cls.model)
        )
    return AgentsResponse(agents=items)


@router.get("/{name}", response_model=AgentInfo, summary="Get an agent's metadata")
def get_agent(name: str) -> AgentInfo:
    cls = _AGENT_CLASSES.get(name)
    if cls is None:
        raise HTTPException(status_code=404, detail=f"Unknown agent {name!r}")
    return AgentInfo(name=cls.name, description=cls.description, model=cls.model)
