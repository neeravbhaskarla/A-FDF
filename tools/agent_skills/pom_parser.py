"""Deterministic pom.xml editor — comment-preserving, whitespace-safe.

The runtime (LocalDevbox.run_pom_bump) calls this module when it handles a
``PomBumpAction``. Agents do not call it directly: per CLAUDE.md §3.3 the
agent returns the Action, and the runtime executes the edit. That discipline
is what makes pom edits deterministic and auditable.

Design notes:
- We use ``lxml`` with a parser that preserves comments. ``xml.etree`` drops
  comments entirely, and the Maven Model API (JVM) normalizes formatting and
  drops comments on serialize — both unacceptable for a PR humans will review.
- Maven's default namespace (``xmlns="http://maven.apache.org/POM/4.0.0"``) is
  awkward under lxml: every XPath query needs the ``mvn:`` prefix. We handle
  both namespaced and un-namespaced poms transparently by probing the root tag
  and building the xpath with the right prefix.
"""

from __future__ import annotations

import difflib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from lxml import etree

MAVEN_NS = "http://maven.apache.org/POM/4.0.0"


@dataclass
class PomDocument:
    tree: Any  # lxml._ElementTree
    root: Any  # lxml._Element
    nsmap: dict[str | None, str]
    path: Path


def load_pom(path: str | Path) -> PomDocument:
    p = Path(path)
    parser = etree.XMLParser(
        remove_blank_text=False, remove_comments=False, strip_cdata=False
    )
    tree = etree.parse(str(p), parser)
    root = tree.getroot()
    # Detect namespace from the root tag. lxml tag looks like
    # "{http://maven.apache.org/POM/4.0.0}project" when namespaced.
    nsmap: dict[str | None, str] = {}
    if root.tag.startswith("{"):
        ns = root.tag[1:].split("}", 1)[0]
        nsmap = {"mvn": ns}
    return PomDocument(tree=tree, root=root, nsmap=nsmap, path=p)


def _q(doc: PomDocument, tag: str) -> str:
    """Qualify a tag name with the Maven namespace if the pom uses one."""
    if doc.nsmap:
        return f"mvn:{tag}"
    return tag


def _xpath(doc: PomDocument, expr: str) -> list[Any]:
    return doc.tree.xpath(expr, namespaces=doc.nsmap or None)


@dataclass
class DependencyNode:
    element: Any  # the <dependency> lxml element
    group_id: str
    artifact_id: str
    version: str | None


def get_dependency(
    doc: PomDocument, group_id: str, artifact_id: str
) -> DependencyNode | None:
    """Find the first <dependency> that matches group+artifact.

    Searches under both ``<dependencies>`` (direct deps) and
    ``<dependencyManagement>/<dependencies>`` (BOM-style management).
    The management section wins over direct-dep when both match — matches
    Maven's resolution order.
    """
    locations = [
        f"//{_q(doc, 'dependencyManagement')}/{_q(doc, 'dependencies')}/{_q(doc, 'dependency')}",
        f"//{_q(doc, 'dependencies')}/{_q(doc, 'dependency')}",
    ]
    for xp in locations:
        for dep in _xpath(doc, xp):
            g = _child_text(dep, _q(doc, "groupId"), doc.nsmap)
            a = _child_text(dep, _q(doc, "artifactId"), doc.nsmap)
            if g == group_id and a == artifact_id:
                v = _child_text(dep, _q(doc, "version"), doc.nsmap)
                return DependencyNode(element=dep, group_id=g, artifact_id=a, version=v)
    return None


def _child_text(elem: Any, tag: str, nsmap: dict[str | None, str]) -> str | None:
    nodes = elem.xpath(tag, namespaces=nsmap or None)
    if not nodes:
        return None
    return (nodes[0].text or "").strip()


def set_version(
    doc: PomDocument, group_id: str, artifact_id: str, new_version: str
) -> str:
    """Update the ``<version>`` of the named coordinate in-place.

    Returns the old version string. Raises ``LookupError`` if the coordinate
    is not found. Raises ``ValueError`` if the coordinate is version-less
    (inherited from a parent/BOM) — the caller must bump the BOM instead.
    """
    node = get_dependency(doc, group_id, artifact_id)
    if node is None:
        raise LookupError(f"{group_id}:{artifact_id} not found in {doc.path}")
    nodes = node.element.xpath(_q(doc, "version"), namespaces=doc.nsmap or None)
    if not nodes:
        raise ValueError(
            f"{group_id}:{artifact_id} has no <version> element — it is inherited "
            "(parent POM or BOM). Bump the BOM entry instead."
        )
    old_version = (nodes[0].text or "").strip()
    nodes[0].text = new_version
    return old_version


def save(doc: PomDocument, path: str | Path | None = None) -> None:
    """Serialize the document back to disk, preserving the original declaration.

    lxml's serializer always emits the XML declaration with single quotes
    (``<?xml version='1.0' encoding='UTF-8'?>``). Maven pom.xml files in the
    wild overwhelmingly use double quotes, so we detect the original style
    and restore it after write to keep PR diffs minimal.
    """
    target = Path(path) if path else doc.path
    original_decl: str | None = None
    had_trailing_newline = False
    if target.exists():
        raw = target.read_text(encoding="utf-8")
        had_trailing_newline = raw.endswith("\n")
        first = raw.splitlines()[:1]
        if first and first[0].startswith("<?xml"):
            original_decl = first[0]
    doc.tree.write(
        str(target),
        xml_declaration=True,
        encoding="UTF-8",
        pretty_print=False,
    )
    content = target.read_text(encoding="utf-8")
    if original_decl:
        lines = content.splitlines(keepends=True)
        if lines and lines[0].startswith("<?xml"):
            eol = "\n" if lines[0].endswith("\n") else ""
            lines[0] = original_decl + eol
            content = "".join(lines)
    if had_trailing_newline and not content.endswith("\n"):
        content += "\n"
    target.write_text(content, encoding="utf-8")


def diff(old_text: str, new_text: str, path_label: str) -> str:
    """Unified diff — used in PomBumpObservation.diff so humans can review."""
    return "".join(
        difflib.unified_diff(
            old_text.splitlines(keepends=True),
            new_text.splitlines(keepends=True),
            fromfile=f"a/{path_label}",
            tofile=f"b/{path_label}",
            n=3,
        )
    )
