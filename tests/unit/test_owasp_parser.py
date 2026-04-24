"""Unit tests for the OWASP Dependency-Check JSON parser.

Uses the canned ``dependency-check-report.json`` under the
``spring-boot-vulnerable`` fixture so the fixture and the parser can't
drift apart without a test failing.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from runtime.handlers_java import parse_owasp_report

FIXTURE_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "spring-boot-vulnerable"
REPORT_PATH = FIXTURE_DIR / "target" / "dependency-check-report.json"


def test_parser_extracts_log4shell_finding() -> None:
    obs = parse_owasp_report("pom.xml", REPORT_PATH)
    assert obs.pom_path == "pom.xml"
    assert obs.report_path == str(REPORT_PATH)

    cves = [f.cve_id for f in obs.findings]
    assert "CVE-2021-44228" in cves, f"missing log4shell in {cves}"
    assert "CVE-2021-45046" in cves


def test_parser_populates_maven_coords() -> None:
    obs = parse_owasp_report("pom.xml", REPORT_PATH)
    log4shell = next(f for f in obs.findings if f.cve_id == "CVE-2021-44228")
    assert log4shell.group_id == "org.apache.logging.log4j"
    assert log4shell.artifact_id == "log4j-core"
    assert log4shell.current_version == "2.14.0"
    assert log4shell.cvss == 10.0
    # The minimum patched version that closes log4shell *and* 45046 is
    # 2.17.1. The parser reports every versionEndExcluding it finds —
    # callers pick the max.
    assert "2.17.1" in log4shell.patched_versions


def test_parser_reports_max_cvss_across_findings() -> None:
    obs = parse_owasp_report("pom.xml", REPORT_PATH)
    assert obs.max_cvss == 10.0


def test_missing_report_returns_empty_observation(tmp_path: Path) -> None:
    obs = parse_owasp_report("pom.xml", tmp_path / "nope.json")
    assert obs.findings == []
    assert obs.max_cvss == 0.0


def test_malformed_json_does_not_raise(tmp_path: Path) -> None:
    report = tmp_path / "bad.json"
    report.write_text("{not valid json", encoding="utf-8")
    obs = parse_owasp_report("pom.xml", report)
    assert obs.findings == []
    assert obs.max_cvss == 0.0


def test_dependency_without_maven_coord_is_skipped(tmp_path: Path) -> None:
    """Non-Maven entries (e.g. a JS npm dep captured by OWASP) must not
    crash the parser — it's total by design."""
    report = tmp_path / "dc.json"
    report.write_text(
        json.dumps(
            {
                "dependencies": [
                    {
                        "fileName": "left-pad.tgz",
                        "packages": [{"id": "pkg:npm/left-pad@1.0.0"}],
                        "vulnerabilities": [
                            {"name": "CVE-2222-0001", "cvssv3": {"baseScore": 5.0}}
                        ],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    obs = parse_owasp_report("pom.xml", report)
    assert obs.findings == []


def test_parser_tolerates_empty_vulnerabilities_list() -> None:
    """spring-core is in the fixture with ``vulnerabilities: []`` — it
    must not produce a spurious finding."""
    obs = parse_owasp_report("pom.xml", REPORT_PATH)
    spring = [f for f in obs.findings if f.artifact_id == "spring-core"]
    assert spring == []


@pytest.mark.parametrize("variant", ["cvssv3", "cvssv2"])
def test_parser_falls_back_to_cvssv2_when_cvssv3_absent(
    tmp_path: Path, variant: str
) -> None:
    report = tmp_path / "dc.json"
    vuln = {"name": "CVE-2020-0000", "description": "test", variant: {"baseScore": 7.5}}
    report.write_text(
        json.dumps(
            {
                "dependencies": [
                    {
                        "packages": [{"id": "pkg:maven/g/a@1.0.0"}],
                        "vulnerabilities": [vuln],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    obs = parse_owasp_report("pom.xml", report)
    assert obs.max_cvss == 7.5
