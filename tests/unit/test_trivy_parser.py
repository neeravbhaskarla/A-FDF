"""Unit tests for the Trivy JSON report parser."""

from __future__ import annotations

import json
from pathlib import Path

from runtime.handlers_java import parse_trivy_report


def _write(path: Path, data: dict) -> Path:
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_parses_critical_and_high_counts(tmp_path: Path) -> None:
    report = _write(
        tmp_path / "trivy.json",
        {
            "Results": [
                {
                    "Target": "my/app:1.0.0",
                    "Vulnerabilities": [
                        {
                            "VulnerabilityID": "CVE-2021-44228",
                            "Severity": "CRITICAL",
                            "PkgName": "log4j-core",
                            "InstalledVersion": "2.14.0",
                            "FixedVersion": "2.17.1",
                            "Title": "log4shell",
                        },
                        {
                            "VulnerabilityID": "CVE-2022-1234",
                            "Severity": "HIGH",
                            "PkgName": "openssl",
                            "InstalledVersion": "1.1.1",
                        },
                        {
                            "VulnerabilityID": "CVE-2022-5678",
                            "Severity": "MEDIUM",
                            "PkgName": "zlib",
                            "InstalledVersion": "1.2.11",
                        },
                    ],
                }
            ]
        },
    )
    obs = parse_trivy_report("my/app:1.0.0", report)
    assert obs.target == "my/app:1.0.0"
    assert len(obs.vulnerabilities) == 3
    assert obs.critical_count == 1
    assert obs.high_count == 1


def test_coerces_unknown_severity_to_unknown(tmp_path: Path) -> None:
    report = _write(
        tmp_path / "trivy.json",
        {
            "Results": [
                {
                    "Vulnerabilities": [
                        {"VulnerabilityID": "X", "Severity": "WEIRD", "PkgName": "p"}
                    ]
                }
            ]
        },
    )
    obs = parse_trivy_report("x", report)
    assert obs.vulnerabilities[0].severity == "UNKNOWN"


def test_missing_report_returns_empty_observation(tmp_path: Path) -> None:
    obs = parse_trivy_report("x", tmp_path / "nope.json")
    assert obs.vulnerabilities == []
    assert obs.critical_count == 0


def test_malformed_json_does_not_raise(tmp_path: Path) -> None:
    report = tmp_path / "trivy.json"
    report.write_text("}}}not json{{{", encoding="utf-8")
    obs = parse_trivy_report("x", report)
    assert obs.vulnerabilities == []


def test_empty_results_block(tmp_path: Path) -> None:
    report = _write(tmp_path / "trivy.json", {"Results": []})
    obs = parse_trivy_report("x", report)
    assert obs.vulnerabilities == []
    assert obs.critical_count == 0
    assert obs.high_count == 0


def test_results_with_no_vulnerabilities_key(tmp_path: Path) -> None:
    """Trivy omits ``Vulnerabilities`` entirely when a result is clean."""
    report = _write(
        tmp_path / "trivy.json",
        {"Results": [{"Target": "my/app", "Type": "jar"}]},
    )
    obs = parse_trivy_report("my/app", report)
    assert obs.vulnerabilities == []


def test_fixed_version_optional(tmp_path: Path) -> None:
    report = _write(
        tmp_path / "trivy.json",
        {
            "Results": [
                {
                    "Vulnerabilities": [
                        {"VulnerabilityID": "X", "Severity": "HIGH", "PkgName": "p"}
                    ]
                }
            ]
        },
    )
    obs = parse_trivy_report("x", report)
    assert obs.vulnerabilities[0].fixed_version is None
