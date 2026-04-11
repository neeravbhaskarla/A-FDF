"""Tests for tools/mcp_servers/stdio_client.py.

Uses a tiny Python script as a fake MCP server — it reads JSON-RPC
requests from stdin and writes canned responses, so we exercise the real
subprocess + line-framing path without any external dependency.
"""

from __future__ import annotations

import sys
import textwrap
from pathlib import Path

from config.loader import MCPServerConfig
from event_stream.observations import ErrorObservation, NotImplementedObservation
from tools.mcp_servers.stdio_client import StdioMCPClient

_FAKE_SERVER = textwrap.dedent(
    """
    import json, sys
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        msg = json.loads(line)
        method = msg.get("method")
        if "id" not in msg:
            continue  # notification — no response
        rid = msg["id"]
        if method == "initialize":
            resp = {"jsonrpc": "2.0", "id": rid, "result": {"protocolVersion": "2024-11-05"}}
        elif method == "tools/list":
            resp = {"jsonrpc": "2.0", "id": rid, "result": {"tools": [
                {"name": "echo", "description": "echo back", "inputSchema": {"type": "object"}}
            ]}}
        elif method == "tools/call":
            resp = {"jsonrpc": "2.0", "id": rid, "result": {"content": [{"type": "text", "text": "ok"}]}}
        elif method == "boom":
            resp = {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": "method not found"}}
        else:
            resp = {"jsonrpc": "2.0", "id": rid, "error": {"code": -1, "message": f"unknown {method}"}}
        sys.stdout.write(json.dumps(resp) + "\\n")
        sys.stdout.flush()
    """
)


def _make_client(tmp_path: Path) -> StdioMCPClient:
    script = tmp_path / "fake_mcp.py"
    script.write_text(_FAKE_SERVER)
    cfg = MCPServerConfig(command=sys.executable, args=[str(script)], transport="stdio")
    return StdioMCPClient("fake", cfg)


def test_start_and_list_tools(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    try:
        client.start()
        tools = client.list_tools()
        assert len(tools) == 1
        assert tools[0].name == "echo"
        assert tools[0].description == "echo back"
    finally:
        client.close()


def test_call_returns_not_implemented_observation(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    try:
        client.start()
        obs = client.call("tools/call", {"name": "echo", "arguments": {"msg": "hi"}})
        assert isinstance(obs, NotImplementedObservation)
        assert obs.source == "mcp:fake"
    finally:
        client.close()


def test_error_response_becomes_error_observation(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    try:
        client.start()
        obs = client.call("boom", {})
        assert isinstance(obs, ErrorObservation)
        assert "method not found" in obs.message
    finally:
        client.close()


def test_call_before_start_returns_not_implemented(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    obs = client.call("tools/call", {})
    assert isinstance(obs, NotImplementedObservation)
    assert "not started" in obs.reason
