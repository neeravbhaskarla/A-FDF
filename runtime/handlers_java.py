"""Pure-function parsers for Java / Maven / Trivy / Terraform / GitLab-CI outputs.

Kept out of ``local_devbox.py`` so the devbox file stays under 400 lines and
the parsers can be unit-tested in isolation (see ``tests/unit/test_*_parser.py``).

Every parser is total: it never raises on malformed input — it returns the
best-effort observation with ``exit_code=1`` or ``valid=False`` instead, so
blueprints can escalate on a parse failure rather than crash the runtime.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from event_stream.observations_java import (
    CveFinding,
    GitlabCiLintObservation,
    MavenObservation,
    OwaspDepCheckObservation,
    TerraformObservation,
    TrivyFinding,
    TrivyObservation,
)


# ---------------------------------------------------------------------- Maven

_REACTOR_ROW = re.compile(
    r"^\[INFO\]\s+(?P<name>[^\.]+?)\s+\.+\s+(?P<status>SUCCESS|FAILURE|SKIPPED)\s*(?:\[\s*(?P<duration>[\d.]+)\s*(?P<unit>s|min)\s*\])?"
)


def parse_maven_output(
    goals: list[str],
    exit_code: int,
    stdout: str,
    duration_sec: float,
) -> MavenObservation:
    """Extract the Maven Reactor Summary from stdout.

    Tolerates non-multi-module runs (no Reactor Summary block) — in that case
    returns an empty ``reactor_summary`` and derives ``failed_modules`` from
    the first ``BUILD FAILURE`` marker only.
    """
    reactor: list[dict[str, Any]] = []
    failed: list[str] = []
    in_summary = False
    for line in stdout.splitlines():
        if "Reactor Summary" in line:
            in_summary = True
            continue
        if in_summary:
            m = _REACTOR_ROW.match(line)
            if m:
                name = m.group("name").strip()
                status = m.group("status")
                duration = float(m.group("duration")) if m.group("duration") else 0.0
                if m.group("unit") == "min":
                    duration *= 60.0
                reactor.append({"name": name, "status": status, "duration_sec": duration})
                if status == "FAILURE":
                    failed.append(name)
            elif line.startswith("[INFO] ------"):
                continue
            elif line.strip() == "" or "BUILD" in line:
                in_summary = False
    # Single-module fallback: Maven prints BUILD FAILURE without a Reactor block.
    if exit_code != 0 and not failed:
        failed = ["(single-module)"]
    return MavenObservation(
        goals=goals,
        exit_code=exit_code,
        reactor_summary=reactor,
        failed_modules=failed,
        stdout_tail="\n".join(stdout.splitlines()[-40:]),
        duration_sec=duration_sec,
    )


# ---------------------------------------------------------------- OWASP DC

def parse_owasp_report(pom_path: str, report_path: str | Path) -> OwaspDepCheckObservation:
    """Parse the JSON report produced by org.owasp:dependency-check-maven:check.

    OWASP DC JSON schema (abridged)::

        {
          "dependencies": [
            {
              "fileName": "log4j-core-2.14.0.jar",
              "packages": [{"id": "pkg:maven/org.apache.logging.log4j/log4j-core@2.14.0"}],
              "vulnerabilities": [
                {
                  "name": "CVE-2021-44228",
                  "cvssv3": {"baseScore": 10.0},
                  "description": "...",
                  "versionEndExcluding": "2.15.0",
                }
              ]
            }
          ]
        }
    """
    path = Path(report_path)
    if not path.exists():
        return OwaspDepCheckObservation(
            pom_path=pom_path,
            report_path=str(path),
            findings=[],
            max_cvss=0.0,
        )
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return OwaspDepCheckObservation(
            pom_path=pom_path,
            report_path=str(path),
            findings=[],
            max_cvss=0.0,
        )

    findings: list[CveFinding] = []
    max_cvss = 0.0
    for dep in data.get("dependencies", []) or []:
        coord = _extract_maven_coord(dep)
        if coord is None:
            continue
        group_id, artifact_id, version = coord
        for v in dep.get("vulnerabilities", []) or []:
            cvss = _extract_cvss(v)
            patched = _extract_patched(v)
            findings.append(
                CveFinding(
                    cve_id=v.get("name", "UNKNOWN"),
                    cvss=cvss,
                    group_id=group_id,
                    artifact_id=artifact_id,
                    current_version=version,
                    patched_versions=patched,
                    description=(v.get("description") or "")[:500],
                )
            )
            max_cvss = max(max_cvss, cvss)
    return OwaspDepCheckObservation(
        pom_path=pom_path,
        report_path=str(path),
        findings=findings,
        max_cvss=max_cvss,
    )


_MAVEN_PKG_RE = re.compile(r"^pkg:maven/([^/]+)/([^@]+)@(.+)$")


def _extract_maven_coord(dep: dict[str, Any]) -> tuple[str, str, str] | None:
    for pkg in dep.get("packages", []) or []:
        pkg_id = pkg.get("id", "")
        m = _MAVEN_PKG_RE.match(pkg_id)
        if m:
            return m.group(1), m.group(2), m.group(3)
    return None


def _extract_cvss(vuln: dict[str, Any]) -> float:
    for key in ("cvssv3", "cvssv2"):
        block = vuln.get(key) or {}
        score = block.get("baseScore")
        if isinstance(score, (int, float)):
            return float(score)
    return 0.0


def _extract_patched(vuln: dict[str, Any]) -> list[str]:
    patched: list[str] = []
    for vs in vuln.get("vulnerableSoftware", []) or []:
        software = vs.get("software") or {}
        end_excluding = software.get("versionEndExcluding")
        if end_excluding:
            patched.append(str(end_excluding))
    # Flat keys on the vulnerability itself (older report format).
    for k in ("versionEndExcluding", "versionEndIncluding"):
        val = vuln.get(k)
        if val and str(val) not in patched:
            patched.append(str(val))
    return patched


# --------------------------------------------------------------------- Trivy

def parse_trivy_report(target: str, report_path: str | Path) -> TrivyObservation:
    """Parse Trivy JSON into a typed observation.

    Handles both fs scans and image scans (same top-level schema: ``Results[]``).
    """
    path = Path(report_path)
    if not path.exists():
        return TrivyObservation(target=target, raw_report_path=str(path))
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return TrivyObservation(target=target, raw_report_path=str(path))

    vulnerabilities: list[TrivyFinding] = []
    for result in data.get("Results", []) or []:
        for v in result.get("Vulnerabilities", []) or []:
            sev = str(v.get("Severity", "UNKNOWN")).upper()
            if sev not in ("UNKNOWN", "LOW", "MEDIUM", "HIGH", "CRITICAL"):
                sev = "UNKNOWN"
            vulnerabilities.append(
                TrivyFinding(
                    vuln_id=str(v.get("VulnerabilityID", "")),
                    severity=sev,  # type: ignore[arg-type]
                    pkg_name=str(v.get("PkgName", "")),
                    installed_version=str(v.get("InstalledVersion", "")),
                    fixed_version=v.get("FixedVersion"),
                    title=str(v.get("Title", ""))[:200],
                )
            )
    critical = sum(1 for v in vulnerabilities if v.severity == "CRITICAL")
    high = sum(1 for v in vulnerabilities if v.severity == "HIGH")
    return TrivyObservation(
        target=target,
        vulnerabilities=vulnerabilities,
        critical_count=critical,
        high_count=high,
        raw_report_path=str(path),
    )


# ----------------------------------------------------------------- Terraform

_TF_PLAN_SUMMARY = re.compile(
    r"Plan:\s+(?P<add>\d+)\s+to add,\s+(?P<change>\d+)\s+to change,\s+(?P<destroy>\d+)\s+to destroy"
)


def parse_terraform_output(command: str, exit_code: int, stdout: str) -> TerraformObservation:
    summary: dict[str, int] = {}
    m = _TF_PLAN_SUMMARY.search(stdout)
    if m:
        summary = {
            "add": int(m.group("add")),
            "change": int(m.group("change")),
            "destroy": int(m.group("destroy")),
        }
    return TerraformObservation(
        command=command,
        exit_code=exit_code,
        plan_summary=summary,
        stdout_tail="\n".join(stdout.splitlines()[-30:]),
    )


# --------------------------------------------------------------- GitLab CI

def parse_gitlab_ci_lint(
    ci_file: str, exit_code: int, stdout: str, stderr: str
) -> GitlabCiLintObservation:
    """Parse ``glab ci lint`` or offline schema-check output.

    Defaults:
    - exit_code 0 → valid
    - non-zero → errors extracted line-by-line from stderr+stdout
    """
    if exit_code == 0:
        return GitlabCiLintObservation(ci_file=ci_file, valid=True)
    errors = [
        line.strip()
        for line in (stderr + "\n" + stdout).splitlines()
        if line.strip() and "error" in line.lower()
    ]
    if not errors:
        errors = [f"gitlab-ci-lint exited with {exit_code}"]
    return GitlabCiLintObservation(ci_file=ci_file, valid=False, errors=errors)
