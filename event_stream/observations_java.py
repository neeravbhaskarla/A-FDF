"""Observations produced by Java / Maven / Terraform / GitLab-CI / ACR handlers.

See ``actions_java.py`` for the paired Action types. Re-exported from
``event_stream/__init__.py`` and wired into the ``AnyObservation`` union in
``observations.py``.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from event_stream.observations import Observation


class CveFinding(BaseModel):
    """Single CVE row pulled out of an OWASP Dependency-Check report."""

    model_config = ConfigDict(extra="forbid")

    cve_id: str
    cvss: float
    group_id: str
    artifact_id: str
    current_version: str
    patched_versions: list[str] = Field(default_factory=list)
    description: str = ""


class TrivyFinding(BaseModel):
    """Single vulnerability row pulled out of a Trivy JSON report."""

    model_config = ConfigDict(extra="forbid")

    vuln_id: str
    severity: Literal["UNKNOWN", "LOW", "MEDIUM", "HIGH", "CRITICAL"]
    pkg_name: str
    installed_version: str
    fixed_version: str | None = None
    title: str = ""


class MavenObservation(Observation):
    kind: Literal["maven"] = "maven"
    goals: list[str]
    exit_code: int
    reactor_summary: list[dict[str, Any]] = Field(default_factory=list)
    failed_modules: list[str] = Field(default_factory=list)
    stdout_tail: str = ""
    duration_sec: float = 0.0


class PomBumpObservation(Observation):
    kind: Literal["pom_bump"] = "pom_bump"
    pom_path: str
    group_id: str
    artifact_id: str
    old_version: str
    new_version: str
    diff: str = ""


class TrivyObservation(Observation):
    kind: Literal["trivy"] = "trivy"
    target: str
    vulnerabilities: list[TrivyFinding] = Field(default_factory=list)
    critical_count: int = 0
    high_count: int = 0
    raw_report_path: str | None = None


class OwaspDepCheckObservation(Observation):
    kind: Literal["owasp_depcheck"] = "owasp_depcheck"
    pom_path: str
    findings: list[CveFinding] = Field(default_factory=list)
    max_cvss: float = 0.0
    report_path: str | None = None


class TerraformObservation(Observation):
    kind: Literal["terraform"] = "terraform"
    command: str
    exit_code: int
    plan_summary: dict[str, int] = Field(default_factory=dict)
    stdout_tail: str = ""


class GitlabCiLintObservation(Observation):
    kind: Literal["gitlab_ci_lint"] = "gitlab_ci_lint"
    ci_file: str
    valid: bool
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class AcrTagLookupObservation(Observation):
    kind: Literal["acr_tag_lookup"] = "acr_tag_lookup"
    registry: str
    repository: str
    tags: list[str] = Field(default_factory=list)
    recommended_tag: str | None = None
