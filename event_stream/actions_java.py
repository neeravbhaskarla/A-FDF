"""Java / Maven / Terraform / GitLab-CI / ACR target-domain Actions.

Kept in a sibling file rather than dumped into ``actions.py`` so the base
contract stays readable and the Java surface can grow without polluting diffs.
Every type here is re-exported from ``event_stream/__init__.py`` and wired
into the ``AnyAction`` union in ``actions.py``.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from event_stream.actions import Action


class MavenAction(Action):
    """Invoke Maven with a set of goals on a set of reactor modules."""

    kind: Literal["maven"] = "maven"
    goals: list[str]
    modules: list[str] = Field(default_factory=list)
    profiles: list[str] = Field(default_factory=list)
    properties: dict[str, str] = Field(default_factory=dict)
    timeout: float = 120.0


class PomBumpAction(Action):
    """Bump a Maven coordinate to a new version in a pom.xml.

    The runtime translates this into a deterministic ``pom_parser.set_version``
    call — agents never emit raw XML edits for pom files.
    """

    kind: Literal["pom_bump"] = "pom_bump"
    pom_path: str
    group_id: str
    artifact_id: str
    new_version: str
    reason: str


class TrivyScanAction(Action):
    """Run Trivy in one of three modes."""

    kind: Literal["trivy_scan"] = "trivy_scan"
    target_kind: Literal["image", "fs", "config"]
    target: str
    severities: list[str] = Field(default_factory=lambda: ["HIGH", "CRITICAL"])


class OwaspDepCheckAction(Action):
    """Run OWASP Dependency-Check against a pom.xml."""

    kind: Literal["owasp_depcheck"] = "owasp_depcheck"
    pom_path: str
    fail_on_cvss: float = 7.0


class TerraformAction(Action):
    """Run a Terraform subcommand inside the devbox.

    ``apply`` is permission-denied in v1. The runtime rejects it with an
    ``ErrorObservation`` so escalation rules catch it.
    """

    kind: Literal["terraform"] = "terraform"
    command: Literal["init", "fmt", "validate", "plan", "apply"]
    cwd: str
    vars: dict[str, str] = Field(default_factory=dict)


class GitlabCiLintAction(Action):
    """Validate a .gitlab-ci.yml offline (schema + local rule checks)."""

    kind: Literal["gitlab_ci_lint"] = "gitlab_ci_lint"
    ci_file: str = ".gitlab-ci.yml"


class AcrTagLookupAction(Action):
    """Look up image tags in an Azure Container Registry."""

    kind: Literal["acr_tag_lookup"] = "acr_tag_lookup"
    registry: str
    repository: str
    query: Literal["latest_patched", "all"] = "latest_patched"
