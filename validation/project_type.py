"""Project-type detection for the target-repo validation dispatcher.

A workspace can belong to multiple kinds at once (e.g. a Spring Boot repo
that also contains a Dockerfile) — all applicable sub-gates run. Detection
is shallow on purpose: we scan only a bounded number of directories so the
dispatcher stays fast on very large monorepos.
"""

from __future__ import annotations

from enum import Enum
from pathlib import Path


class ProjectKind(str, Enum):
    MAVEN = "maven"
    TERRAFORM = "terraform"
    GITLAB_CI = "gitlab_ci"
    DOCKER = "docker"


#: Maximum number of directories ``detect_project_type`` will walk before
#: giving up. Keeps cold-start detection well under 100ms on a repo of any
#: realistic size — we only need "is there *any* pom.xml", not a census.
_MAX_WALK_DIRS = 500


def detect_project_type(workspace: str | Path) -> list[ProjectKind]:
    """Return the project kinds applicable to ``workspace``.

    Order is stable: MAVEN, TERRAFORM, GITLAB_CI, DOCKER. Empty list means
    the dispatcher has no sub-gates to run — the tier gate should return
    ``passed=True`` with no observations in that case.
    """
    root = Path(workspace).resolve()
    kinds: list[ProjectKind] = []

    has_pom = False
    has_tf = False
    has_gitlab_ci = (root / ".gitlab-ci.yml").exists()
    has_dockerfile = False

    walked = 0
    for path in root.rglob("*"):
        walked += 1
        if walked > _MAX_WALK_DIRS:
            break
        name = path.name
        if name == "pom.xml":
            has_pom = True
        elif name == "Dockerfile" or name.startswith("Dockerfile."):
            has_dockerfile = True
        elif path.suffix == ".tf":
            has_tf = True
        if has_pom and has_tf and has_dockerfile:
            break

    if has_pom:
        kinds.append(ProjectKind.MAVEN)
    if has_tf:
        kinds.append(ProjectKind.TERRAFORM)
    if has_gitlab_ci:
        kinds.append(ProjectKind.GITLAB_CI)
    if has_dockerfile:
        kinds.append(ProjectKind.DOCKER)
    return kinds
