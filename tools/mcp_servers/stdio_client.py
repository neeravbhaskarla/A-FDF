"""Stdio JSON-RPC MCP client — Vodale-style.

Implements the Model Context Protocol stdio transport: line-delimited
JSON-RPC 2.0 over a subprocess's stdin/stdout. Supports the three methods
we actually use — ``initialize``, ``tools/list``, ``tools/call`` — and
returns typed observations so the event stream stays homogeneous.

We deliberately don't depend on the ``mcp`` Python package: the stdio
transport is small enough to implement directly, and keeping it in-tree
means the test suite can drive it with a fake process without extra
fixtures or optional-import dances.
"""

from __future__ import annotations

import json
import subprocess
import threading
from dataclasses import dataclass, field
from typing import Any

from config.loader import MCPServerConfig
from event_stream.observations import ErrorObservation, NotImplementedObservation, Observation
from tools.mcp_servers.base import MCPClient


@dataclass
class MCPToolSpec:
    name: str
    description: str
    input_schema: dict[str, Any] = field(default_factory=dict)


class StdioMCPClient(MCPClient):
    """Line-delimited JSON-RPC client over a subprocess's stdio.

    Lifecycle:
        client = StdioMCPClient("gitlab", cfg)
        client.start()              # spawns subprocess, sends initialize
        client.list_tools()         # returns list[MCPToolSpec]
        client.call("tools/call", {"name": "x", "arguments": {...}})
        client.close()

    Thread-safety: one request/response pair at a time, guarded by a lock.
    MCP stdio is single-threaded by spec — we just serialize callers.
    """

    def __init__(self, name: str, config: MCPServerConfig) -> None:
        self.name = name
        self.config = config
        self._proc: subprocess.Popen[bytes] | None = None
        self._lock = threading.Lock()
        self._next_id = 0
        self._initialized = False

    # ----------------------------------------------------------- lifecycle
    def start(self, timeout: float = 5.0) -> None:
        if self._proc is not None:
            return
        if self.config.transport != "stdio":
            raise ValueError(
                f"StdioMCPClient requires transport='stdio', got {self.config.transport!r}"
            )
        self._proc = subprocess.Popen(
            [self.config.command, *self.config.args],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env={**self.config.env} if self.config.env else None,
            bufsize=0,
        )
        init = self._rpc(
            "initialize",
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "enterprise-agentic", "version": "0.1.0"},
            },
            timeout=timeout,
        )
        if "error" in init:
            raise RuntimeError(f"MCP {self.name} initialize failed: {init['error']}")
        self._notify("notifications/initialized", {})
        self._initialized = True

    def close(self) -> None:
        proc = self._proc
        self._proc = None
        if proc is None:
            return
        try:
            if proc.stdin and not proc.stdin.closed:
                proc.stdin.close()
        except Exception:  # noqa: BLE001
            pass
        try:
            proc.wait(timeout=1.0)
        except subprocess.TimeoutExpired:
            proc.kill()

    # ----------------------------------------------------------- public API
    def list_tools(self, timeout: float = 5.0) -> list[MCPToolSpec]:
        resp = self._rpc("tools/list", {}, timeout=timeout)
        if "error" in resp:
            raise RuntimeError(f"tools/list failed: {resp['error']}")
        result = resp.get("result", {})
        return [
            MCPToolSpec(
                name=t["name"],
                description=t.get("description", ""),
                input_schema=t.get("inputSchema", {}),
            )
            for t in result.get("tools", [])
        ]

    def call(self, method: str, params: dict[str, Any] | None = None) -> Observation:
        """Implements MCPClient.call — translates JSON-RPC results to observations."""
        if self._proc is None:
            return NotImplementedObservation(
                reason=f"MCP {self.name} not started (call start() first)",
                hint="StdioMCPClient must be started before calls are made.",
                source=f"mcp:{self.name}",
            )
        try:
            resp = self._rpc(method, params or {})
        except Exception as e:  # noqa: BLE001
            return ErrorObservation(
                message=f"MCP {self.name} transport error: {e}",
                error_type="MCPTransportError",
                source=f"mcp:{self.name}",
            )
        if "error" in resp:
            err = resp["error"]
            return ErrorObservation(
                message=f"MCP {self.name} {method} error: {err.get('message', err)}",
                error_type="MCPError",
                source=f"mcp:{self.name}",
            )
        return NotImplementedObservation(
            reason=f"MCP {self.name} {method} ok; agents don't yet consume raw MCP results",
            hint=f"Raw result: {json.dumps(resp.get('result', {}))[:200]}",
            source=f"mcp:{self.name}",
        )

    # ----------------------------------------------------------- transport
    def _rpc(
        self,
        method: str,
        params: dict[str, Any],
        *,
        timeout: float = 5.0,
    ) -> dict[str, Any]:
        with self._lock:
            self._next_id += 1
            rid = self._next_id
            self._write({"jsonrpc": "2.0", "id": rid, "method": method, "params": params})
            return self._read_until(rid, timeout=timeout)

    def _notify(self, method: str, params: dict[str, Any]) -> None:
        with self._lock:
            self._write({"jsonrpc": "2.0", "method": method, "params": params})

    def _write(self, msg: dict[str, Any]) -> None:
        assert self._proc is not None and self._proc.stdin is not None
        data = (json.dumps(msg) + "\n").encode("utf-8")
        self._proc.stdin.write(data)
        self._proc.stdin.flush()

    def _read_until(self, rid: int, *, timeout: float) -> dict[str, Any]:
        assert self._proc is not None and self._proc.stdout is not None
        # MCP stdio is a strict request/response pair on our side (we never
        # issue a second request before receiving the first response because
        # of the _lock), so the next non-notification frame belongs to rid.
        # We skip notifications / mismatched ids defensively.
        while True:
            line = self._proc.stdout.readline()
            if not line:
                raise RuntimeError(f"MCP {self.name} closed stdout unexpectedly")
            try:
                msg = json.loads(line.decode("utf-8").strip())
            except json.JSONDecodeError:
                continue
            if msg.get("id") == rid:
                return msg
            # notification or unrelated frame — ignore and keep reading
