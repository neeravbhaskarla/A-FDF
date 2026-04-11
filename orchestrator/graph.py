"""Lightweight StateGraph — a LangGraph-shaped runner (CLAUDE.md §3.4).

We intentionally avoid importing LangGraph at runtime so v1 stays small and
testable. The API mirrors LangGraph's StateGraph (``add_node``, ``add_edge``,
``add_conditional_edges``, ``compile``) so blueprints can be ported as-is
when we graduate to the real library.

Nodes are plain callables ``(context) -> None | str``:
- Return ``None`` to follow the unconditional outgoing edge.
- Return a string key to select the branch from ``add_conditional_edges``.

The context is opaque to the graph — blueprints use it to pass shared state
(AgentState, Devbox, agents, gates). The graph only cares about routing.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Optional

NodeFn = Callable[[Any], Optional[str]]
END = "__END__"


@dataclass
class _ConditionalEdges:
    router: Callable[[Any], str]
    targets: dict[str, str]


@dataclass
class StateGraph:
    """Directed graph with unconditional and conditional edges."""

    nodes: dict[str, NodeFn] = field(default_factory=dict)
    edges: dict[str, str] = field(default_factory=dict)
    conditional_edges: dict[str, _ConditionalEdges] = field(default_factory=dict)
    entry: Optional[str] = None

    # ------------------------------------------------------------------ build

    def add_node(self, name: str, fn: NodeFn) -> None:
        if name in self.nodes:
            raise ValueError(f"Node already exists: {name}")
        self.nodes[name] = fn

    def add_edge(self, src: str, dst: str) -> None:
        if src in self.edges:
            raise ValueError(f"Unconditional edge already set for {src!r}")
        if src in self.conditional_edges:
            raise ValueError(f"{src!r} already has conditional edges")
        self.edges[src] = dst

    def add_conditional_edges(
        self,
        src: str,
        router: Callable[[Any], str],
        targets: dict[str, str],
    ) -> None:
        if src in self.edges or src in self.conditional_edges:
            raise ValueError(f"{src!r} already has edges")
        self.conditional_edges[src] = _ConditionalEdges(router=router, targets=targets)

    def set_entry(self, name: str) -> None:
        if name not in self.nodes:
            raise ValueError(f"Unknown entry node: {name}")
        self.entry = name

    # ------------------------------------------------------------------ run

    def compile(self) -> CompiledGraph:
        if self.entry is None:
            raise ValueError("Graph has no entry node; call set_entry() before compile().")
        return CompiledGraph(self)


class CompiledGraph:
    def __init__(self, graph: StateGraph) -> None:
        self._g = graph

    def invoke(self, context: Any, *, max_steps: int = 64) -> str:
        """Run the graph until an END edge is reached or max_steps is hit.

        Returns the name of the last node that executed.
        """
        current = self._g.entry
        assert current is not None
        step = 0
        last = current
        while current is not None and current != END:
            if step >= max_steps:
                raise RuntimeError(f"Graph exceeded max_steps={max_steps}")
            step += 1
            fn = self._g.nodes.get(current)
            if fn is None:
                raise RuntimeError(f"Missing node {current!r}")
            last = current
            branch = fn(context)
            current = self._next(current, branch)
        return last

    def _next(self, src: str, branch: Optional[str]) -> Optional[str]:
        if src in self._g.edges:
            return self._g.edges[src]
        if src in self._g.conditional_edges:
            ce = self._g.conditional_edges[src]
            key = branch if branch is not None else ce.router(None)
            if key not in ce.targets:
                raise RuntimeError(f"Unknown conditional branch {key!r} from {src!r}")
            return ce.targets[key]
        return None  # terminal node
