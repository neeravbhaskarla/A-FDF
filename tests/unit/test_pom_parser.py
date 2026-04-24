"""Unit tests for tools/agent_skills/pom_parser.py.

These prove the invariants we care about for PR diffs:

1. A round-trip through ``load → save`` is byte-identical on unchanged poms.
2. ``set_version`` produces a minimal diff (one ``-`` / ``+`` pair).
3. XML comments are preserved across the edit.
4. ``dependencyManagement`` (BOM) takes precedence over plain ``dependencies``.
5. A bump targeting an unknown coordinate raises ``LookupError``.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tools.agent_skills import pom_parser


# Minimal namespaced pom — mirrors the shape of the spring-boot-vulnerable fixture.
POM_NAMESPACED = """<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://maven.apache.org/POM/4.0.0">
    <modelVersion>4.0.0</modelVersion>
    <groupId>com.example</groupId>
    <artifactId>demo</artifactId>
    <version>0.0.1-SNAPSHOT</version>

    <dependencies>
        <!-- Intentionally vulnerable for the fixture tests. -->
        <dependency>
            <groupId>org.apache.logging.log4j</groupId>
            <artifactId>log4j-core</artifactId>
            <version>2.14.0</version>
        </dependency>
        <dependency>
            <groupId>com.google.guava</groupId>
            <artifactId>guava</artifactId>
            <version>31.0-jre</version>
        </dependency>
    </dependencies>
</project>
"""


POM_WITH_BOM = """<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://maven.apache.org/POM/4.0.0">
    <modelVersion>4.0.0</modelVersion>
    <groupId>com.example</groupId>
    <artifactId>demo</artifactId>
    <version>0.0.1-SNAPSHOT</version>

    <dependencyManagement>
        <dependencies>
            <dependency>
                <groupId>org.apache.logging.log4j</groupId>
                <artifactId>log4j-core</artifactId>
                <version>2.14.0</version>
            </dependency>
        </dependencies>
    </dependencyManagement>

    <dependencies>
        <dependency>
            <groupId>org.apache.logging.log4j</groupId>
            <artifactId>log4j-core</artifactId>
        </dependency>
    </dependencies>
</project>
"""


@pytest.fixture()
def namespaced_pom(tmp_path: Path) -> Path:
    p = tmp_path / "pom.xml"
    p.write_text(POM_NAMESPACED, encoding="utf-8")
    return p


@pytest.fixture()
def bom_pom(tmp_path: Path) -> Path:
    p = tmp_path / "pom.xml"
    p.write_text(POM_WITH_BOM, encoding="utf-8")
    return p


def test_round_trip_preserves_bytes(namespaced_pom: Path) -> None:
    original = namespaced_pom.read_text(encoding="utf-8")
    doc = pom_parser.load_pom(namespaced_pom)
    pom_parser.save(doc)
    after = namespaced_pom.read_text(encoding="utf-8")
    assert after == original, "round-trip changed bytes on an unmodified pom"


def test_set_version_produces_minimal_diff(namespaced_pom: Path) -> None:
    original = namespaced_pom.read_text(encoding="utf-8")
    doc = pom_parser.load_pom(namespaced_pom)
    old = pom_parser.set_version(
        doc, "org.apache.logging.log4j", "log4j-core", "2.17.1"
    )
    pom_parser.save(doc)
    updated = namespaced_pom.read_text(encoding="utf-8")

    assert old == "2.14.0"
    assert "<version>2.17.1</version>" in updated
    assert "<version>2.14.0</version>" not in updated

    # Unified diff should have exactly one removed and one added version line.
    diff = pom_parser.diff(original, updated, "pom.xml")
    minus = [ln for ln in diff.splitlines() if ln.startswith("-") and not ln.startswith("---")]
    plus = [ln for ln in diff.splitlines() if ln.startswith("+") and not ln.startswith("+++")]
    assert len(minus) == 1
    assert len(plus) == 1
    assert "2.14.0" in minus[0]
    assert "2.17.1" in plus[0]


def test_set_version_preserves_comments(namespaced_pom: Path) -> None:
    doc = pom_parser.load_pom(namespaced_pom)
    pom_parser.set_version(doc, "org.apache.logging.log4j", "log4j-core", "2.17.1")
    pom_parser.save(doc)
    after = namespaced_pom.read_text(encoding="utf-8")
    assert "Intentionally vulnerable" in after, "comment was dropped by lxml save"


def test_bump_prefers_dependency_management_over_dependencies(bom_pom: Path) -> None:
    """When a coordinate lives in both ``<dependencyManagement>`` and
    ``<dependencies>``, the BOM version wins — that's the canonical source
    of truth for Maven transitive resolution."""
    doc = pom_parser.load_pom(bom_pom)
    old = pom_parser.set_version(
        doc, "org.apache.logging.log4j", "log4j-core", "2.17.1"
    )
    pom_parser.save(doc)
    after = bom_pom.read_text(encoding="utf-8")
    assert old == "2.14.0"
    # The BOM entry changed, but the plain <dependencies> one has no
    # <version> element, so the whole file only contains the new version.
    assert after.count("2.17.1") == 1
    assert "2.14.0" not in after


def test_bump_unknown_coordinate_raises_lookup_error(namespaced_pom: Path) -> None:
    doc = pom_parser.load_pom(namespaced_pom)
    with pytest.raises(LookupError):
        pom_parser.set_version(doc, "com.unknown", "nope", "1.0.0")
