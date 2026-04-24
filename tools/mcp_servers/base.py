"""MCP client ABC + stub registry (CLAUDE.md §6).

v1 exposes the interfaces; every call returns a NotImplementedObservation.
Real gitlab / jira / slack / aws / kubernetes / terraform integration is v2.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

import yaml  # type: ignore[import-untyped]

from event_stream.observations import NotImplementedObservation, Observation


class MCPClient(ABC):
    name: str

    @abstractmethod
    def call(self, method: str, params: dict[str, Any] | None = None) -> Observation:
        ...


class StubMCPClient(MCPClient):
    def __init__(self, name: str) -> None:
        self.name = name

    def call(self, method: str, params: dict[str, Any] | None = None) -> Observation:
        return NotImplementedObservation(
            reason=f"MCP server {self.name!r} is stubbed in v1 (method={method!r}).",
            hint="See CLAUDE.md §6 for the target real implementation.",
            source=f"mcp:{self.name}",
        )


_REGISTRY: dict[str, MCPClient] = {}


def _load_configs() -> dict[str, dict]:
    cfg_path = Path(__file__).resolve().parent / "configs.yaml"
    if not cfg_path.exists():
        return {}
    with cfg_path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def get_mcp_client(name: str) -> MCPClient:
    if name in _REGISTRY:
        return _REGISTRY[name]
    configs = _load_configs()
    if name not in configs:
        raise ValueError(f"Unknown MCP server {name!r}. Configured: {list(configs)}")
    # Typed clients (schema-validating) take precedence over the generic
    # stub. Lazy-imported so tools/mcp_servers/base.py has no import-cycle
    # risk and tests can stub the registry without loading every MCP.
    client: MCPClient
    if name == "gitlab_mcp":
        from tools.mcp_servers.gitlab_mcp import GitlabMCPClient
        client = GitlabMCPClient()
    elif name == "azure_mcp":
        from tools.mcp_servers.azure_mcp import AzureMCPClient
        client = AzureMCPClient()
    else:
        client = StubMCPClient(name)
    _REGISTRY[name] = client
    return client


def list_mcp_servers() -> list[str]:
    return list(_load_configs().keys())
