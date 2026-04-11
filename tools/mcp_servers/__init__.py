"""MCP server stubs (CLAUDE.md §6). Interfaces are real, behaviour is stubbed in v1."""

from tools.mcp_servers.base import MCPClient, StubMCPClient, get_mcp_client

__all__ = ["MCPClient", "StubMCPClient", "get_mcp_client"]
