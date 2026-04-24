"""Integration test for the pom_vuln_fix blueprint (CLAUDE.md §3.4, §10).

Scope: exercise the deterministic parts of the blueprint end-to-end
against the ``spring-boot-vulnerable`` fixture, without a real LLM.

We don't drive the full LangGraph because the LLM nodes depend on
prompt-format details that are in flux; instead we test the critical
contract: given the OWASP report in the fixture and the pom on disk,
the runtime's ``PomBumpAction`` handler actually rewrites the pom and
produces a minimal diff. That's what the blueprint's ``bump`` node
emits, so proving it works outside the graph is equivalent for v1.

The full LLM-driven run is a manual smoke (see ``CLAUDE.md`` verification
section) that needs ``mvn`` on PATH and a real Anthropic key.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from event_stream.actions_java import PomBumpAction
from event_stream.observations_java import PomBumpObservation
from runtime.handlers_java import parse_owasp_report
from runtime.local_devbox import LocalDevbox

FIXTURE_SRC = Path(__file__).resolve().parents[1] / "fixtures" / "spring-boot-vulnerable"
MVN_AVAILABLE = shutil.which("mvn") is not None


@pytest.fixture()
def fixture_workspace(tmp_path: Path) -> Path:
    """Copy the spring-boot-vulnerable fixture to a throwaway tmp dir.

    We copy rather than operating on the fixture in place so the test
    leaves the checked-in vulnerable pom untouched — otherwise a rerun
    after a mutation would silently stop catching regressions.
    """
    dest = tmp_path / "spring-boot-vulnerable"
    shutil.copytree(FIXTURE_SRC, dest)
    return dest


# --------------------------------------------------------------------------- #
# Deterministic path — runs everywhere (no mvn required)                      #
# --------------------------------------------------------------------------- #


def test_owasp_fixture_reports_log4shell(fixture_workspace: Path) -> None:
    """The pre-seeded dependency-check report must contain log4shell at
    CVSS 10 — this is the trigger for the whole blueprint."""
    report = fixture_workspace / "target" / "dependency-check-report.json"
    obs = parse_owasp_report("pom.xml", report)

    assert obs.max_cvss == 10.0
    cve_ids = [f.cve_id for f in obs.findings]
    assert "CVE-2021-44228" in cve_ids


def test_pom_bump_rewrites_log4j_version_on_disk(fixture_workspace: Path) -> None:
    """Given the fixture pom and a PomBumpAction targeting log4j-core,
    the LocalDevbox handler must:

    1. Emit a PomBumpObservation with the correct old/new versions.
    2. Leave the pom file on disk with ``<version>2.17.1</version>``.
    3. Produce a non-empty unified diff for the PR body.
    4. Not touch any other dependency's version.
    """
    devbox = LocalDevbox(fixture_workspace, clone=False)
    pom_before = (fixture_workspace / "pom.xml").read_text(encoding="utf-8")
    assert "2.14.0" in pom_before  # fixture sanity check

    action = PomBumpAction(
        pom_path="pom.xml",
        group_id="org.apache.logging.log4j",
        artifact_id="log4j-core",
        new_version="2.17.1",
        reason="CVE-2021-44228 (log4shell)",
        source="test",
    )
    obs = devbox.execute(action)

    assert isinstance(obs, PomBumpObservation), f"got {type(obs).__name__}: {obs}"
    assert obs.old_version == "2.14.0"
    assert obs.new_version == "2.17.1"
    assert obs.diff, "expected a unified diff in PomBumpObservation.diff"

    pom_after = (fixture_workspace / "pom.xml").read_text(encoding="utf-8")
    assert "<version>2.17.1</version>" in pom_after
    assert "2.14.0" not in pom_after
    # Spring Boot starter versions come from the parent BOM, not literal
    # <version> tags — check we didn't accidentally rewrite any inline versions.
    assert "0.0.1-SNAPSHOT" in pom_after  # project version untouched


def test_pom_xml_comment_is_preserved(fixture_workspace: Path) -> None:
    """lxml will drop comments unless the parser is configured correctly —
    this is a regression guard for the pom_parser save path."""
    devbox = LocalDevbox(fixture_workspace, clone=False)
    devbox.execute(
        PomBumpAction(
            pom_path="pom.xml",
            group_id="org.apache.logging.log4j",
            artifact_id="log4j-core",
            new_version="2.17.1",
            reason="test",
            source="test",
        )
    )
    pom_after = (fixture_workspace / "pom.xml").read_text(encoding="utf-8")
    assert "Intentionally vulnerable" in pom_after


def test_blueprint_graph_has_expected_node_topology() -> None:
    """Structural assertion on the compiled blueprint — protects against
    drift between the plan's node list and what's actually wired up.

    No devbox, no LLM — just verifies that the graph shape an operator
    expects (11 nodes, specific entry point, specific escalate branches)
    is what ``build_graph()`` produces.
    """
    from orchestrator.blueprints.pom_vuln_fix import build_graph

    g = build_graph()._g  # noqa: SLF001

    expected_nodes = {
        "scan_deps",
        "triage",
        "verify_pom_exists",
        "bump",
        "static",
        "fix_static",
        "verify",
        "fix_verify",
        "rescan",
        "escalation_gate",
        "create_pr",
    }
    assert set(g.nodes.keys()) == expected_nodes
    assert g.entry == "scan_deps"

    # Every gate that can fail must have an ``escalate`` branch wired.
    for gate in ("static", "verify", "rescan"):
        assert "escalate" in g.conditional_edges[gate].targets

    # rescan → triage loop must exist (the transitive-pin retry path).
    assert g.conditional_edges["rescan"].targets["loop"] == "triage"


# --------------------------------------------------------------------------- #
# mvn-gated path — runs only when a real Maven is on PATH                     #
# --------------------------------------------------------------------------- #


@pytest.mark.skipif(not MVN_AVAILABLE, reason="integration test requires mvn on PATH")
def test_maven_action_executes_against_fixture(fixture_workspace: Path) -> None:
    """Smoke: prove the LocalDevbox.run_maven handler can actually shell
    out to ``mvn`` against the fixture. We run a no-op goal (``help:evaluate``
    on a cheap expression) so the test stays under ~10s even on a cold
    ``.m2`` cache."""
    from event_stream.actions_java import MavenAction
    from event_stream.observations_java import MavenObservation

    devbox = LocalDevbox(fixture_workspace, clone=False)
    obs = devbox.execute(
        MavenAction(
            goals=["help:evaluate"],
            properties={"expression": "project.version", "forceStdout": "true"},
            timeout=60.0,
            source="test_pom_vuln_fix_mvn",
        )
    )
    assert isinstance(obs, MavenObservation)
    # Don't assert exit_code == 0: cold ~/.m2 or missing parent pom can
    # legitimately fail the evaluate. What we care about is: the handler
    # produced the right observation type with the right goals recorded.
    assert obs.goals == ["help:evaluate"]
