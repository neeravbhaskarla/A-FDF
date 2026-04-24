"""Maven helpers for agents and the runtime.

Two kinds of helpers live here:

1. **Action factories** (``invoke_*``): return a typed ``MavenAction`` / ``PomBumpAction``
   for agents to emit from ``step()``. Agents never execute Maven themselves.
2. **Workspace inspectors** (``changed_modules``, ``parse_dependency_tree_dot``):
   pure functions that read the workspace and return plain Python values. Used
   by deterministic blueprint nodes (e.g. the verify sub-gate) that need to
   decide *which* modules to run without asking the LLM.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from event_stream.actions_java import MavenAction, PomBumpAction


# --- Action factories ---------------------------------------------------------

def invoke(
    goals: list[str],
    *,
    modules: list[str] | None = None,
    profiles: list[str] | None = None,
    properties: dict[str, str] | None = None,
    timeout: float = 120.0,
) -> MavenAction:
    return MavenAction(
        goals=goals,
        modules=modules or [],
        profiles=profiles or [],
        properties=properties or {},
        timeout=timeout,
    )


def verify(modules: list[str] | None = None) -> MavenAction:
    return invoke(
        goals=["verify"],
        modules=modules,
        properties={"surefire.timeout.forkedProcessTimeoutInSeconds": "90"},
        timeout=120.0,
    )


def checkstyle() -> MavenAction:
    return invoke(goals=["checkstyle:check"], timeout=15.0)


def spotbugs() -> MavenAction:
    return invoke(goals=["spotbugs:check"], timeout=15.0)


def bump_version(
    pom_path: str, group_id: str, artifact_id: str, new_version: str, reason: str
) -> PomBumpAction:
    return PomBumpAction(
        pom_path=pom_path,
        group_id=group_id,
        artifact_id=artifact_id,
        new_version=new_version,
        reason=reason,
    )


# --- Workspace inspectors -----------------------------------------------------

@dataclass(frozen=True)
class Coordinate:
    group_id: str
    artifact_id: str
    version: str
    scope: str = "compile"


_DOT_EDGE_RE = re.compile(
    r'"[^"]+"\s*->\s*"(?P<coord>[^"]+)"(?:\s*\[[^\]]*\])?\s*;?'
)


def parse_dependency_tree_dot(dot: str) -> list[Coordinate]:
    """Parse ``mvn dependency:tree -DoutputType=dot`` output.

    The DOT output is used instead of the text output because the text form
    mangles scope markers in the presence of transitive conflicts, while the
    DOT form keeps ``group:artifact:type:version:scope`` intact on every node.
    """
    coords: list[Coordinate] = []
    seen: set[tuple[str, str, str]] = set()
    for m in _DOT_EDGE_RE.finditer(dot):
        raw = m.group("coord")
        parts = raw.split(":")
        # Canonical form: group:artifact:type:version[:scope]
        if len(parts) >= 4:
            g, a, _, v, *rest = parts
            scope = rest[0] if rest else "compile"
            key = (g, a, v)
            if key not in seen:
                seen.add(key)
                coords.append(Coordinate(group_id=g, artifact_id=a, version=v, scope=scope))
    return coords


def changed_modules(workspace: str | Path, base_ref: str = "HEAD~1") -> list[str]:
    """Return the reactor module paths (relative to workspace) whose files changed.

    A "module" is any directory containing a ``pom.xml`` — for each changed
    file, we walk up the directory tree until we hit the nearest ``pom.xml``
    and return that directory's path relative to the workspace root.
    """
    workspace = Path(workspace).resolve()
    try:
        result = subprocess.run(
            ["git", "-C", str(workspace), "diff", "--name-only", f"{base_ref}...HEAD"],
            capture_output=True,
            text=True,
            check=False,
            timeout=10,
        )
    except (subprocess.SubprocessError, FileNotFoundError):
        return []
    if result.returncode != 0:
        return []
    modules: set[str] = set()
    for raw in result.stdout.splitlines():
        rel = raw.strip()
        if not rel:
            continue
        p = workspace / rel
        cur = p.parent if p.is_file() or not p.exists() else p
        while cur != workspace and cur.parent != cur:
            if (cur / "pom.xml").exists():
                try:
                    modules.add(str(cur.relative_to(workspace)) or ".")
                except ValueError:
                    pass
                break
            cur = cur.parent
        else:
            if (workspace / "pom.xml").exists():
                modules.add(".")
    return sorted(modules)
