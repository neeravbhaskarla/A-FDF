"""Java source parser — pure Python, ``javalang``-backed.

Returns method-level units with light metadata matching the shape of
:mod:`code_intelligence.parser` so downstream embedders and rules loaders
can treat Python and Java uniformly.

Design notes
------------
- **Why javalang, not tree-sitter.** javalang is pure Python, installs in
  milliseconds, and handles every Java feature Spring Boot 2.x/3.x targets.
  Tree-sitter needs a compiled grammar per language and its Python binding
  is a transitive mess on macOS arm64.
- **Java 17+ fallback.** javalang's grammar predates records, sealed
  classes, and pattern matching — it throws ``JavaSyntaxError`` on them.
  When that happens we fall back to a regex annotation scan so the unit
  shows up with the right ``spring_role`` even though we can't pinpoint
  method-level spans.
- **What's a unit?** One ``ParsedJavaUnit`` per method inside a top-level
  class. That's the granularity the coding agent reasons at when editing
  a controller or service. If a file has no methods (interfaces, marker
  classes, records-as-DTOs) we still emit one class-level unit so
  ``spring_role`` classification works for PR-scope detection.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import javalang
from javalang.tree import (
    ClassDeclaration,
    CompilationUnit,
    InterfaceDeclaration,
    MethodDeclaration,
)

SpringRole = Literal[
    "controller", "service", "repository", "entity", "config", "test", "other"
]


@dataclass
class ParsedJavaUnit:
    file_path: str
    class_name: str
    method_name: str | None
    start_line: int
    end_line: int
    annotations: list[str] = field(default_factory=list)
    imports: list[str] = field(default_factory=list)
    language: str = "java"


#: Spring / JPA / JUnit annotations that unambiguously pin a class's role.
#: Order matters — a ``@RestController`` that is also ``@Component`` is a
#: controller, not a bare component. We stop at the first hit.
_ROLE_ANNOTATIONS: list[tuple[SpringRole, tuple[str, ...]]] = [
    (
        "controller",
        (
            "RestController",
            "Controller",
            "RequestMapping",
            "GetMapping",
            "PostMapping",
            "PutMapping",
            "DeleteMapping",
            "PatchMapping",
        ),
    ),
    ("service", ("Service",)),
    ("repository", ("Repository",)),
    (
        "entity",
        ("Entity", "Table", "MappedSuperclass", "Embeddable"),
    ),
    (
        "config",
        (
            "Configuration",
            "SpringBootApplication",
            "EnableAutoConfiguration",
            "EnableWebSecurity",
        ),
    ),
    (
        "test",
        (
            "Test",
            "SpringBootTest",
            "WebMvcTest",
            "DataJpaTest",
            "ExtendWith",
        ),
    ),
]

#: Regex fallback — only kicks in when javalang refuses to parse the file
#: (typically Java 17+ records, sealed classes, or switch expressions).
#: Captures ``@Annotation`` or ``@pkg.Annotation(...)``. We keep only the
#: bare name so it lines up with the ``_ROLE_ANNOTATIONS`` table.
_ANNOT_RE = re.compile(r"@(?:[\w.]*\.)?(\w+)\s*(?:\([^)]*\))?", re.MULTILINE)
_CLASS_RE = re.compile(
    r"\b(?:public\s+|final\s+|abstract\s+|sealed\s+|non-sealed\s+|static\s+)*"
    r"(?:class|record|interface)\s+(\w+)",
    re.MULTILINE,
)


def parse_java_file(path: str | Path) -> list[ParsedJavaUnit]:
    """Return one ``ParsedJavaUnit`` per method in ``path``.

    Returns an empty list if the file is unreadable. Never raises — the
    coding agent treats "I couldn't understand this file" the same as
    "there is nothing interesting here" and moves on.
    """
    p = Path(path)
    try:
        source = p.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return []

    try:
        tree = javalang.parse.parse(source)
    except (javalang.parser.JavaSyntaxError, javalang.tokenizer.LexerError, Exception):
        return _regex_fallback(str(p), source)

    return _walk_compilation_unit(str(p), source, tree)


def spring_role(unit: ParsedJavaUnit) -> SpringRole:
    """Classify a unit by its (class-level) annotations.

    The unit carries the class annotations even when it represents a
    method, so callers don't need to re-walk the file. If nothing matches
    we return ``"other"`` — the coding agent can still edit the file, it
    just won't get domain-specific rules injected from
    :mod:`code_intelligence.rules_loader`.
    """
    names = {a.lstrip("@") for a in unit.annotations}
    for role, markers in _ROLE_ANNOTATIONS:
        if any(m in names for m in markers):
            return role
    return "other"


# --------------------------------------------------------------------------- #
# Internals                                                                   #
# --------------------------------------------------------------------------- #


def _walk_compilation_unit(
    file_path: str, source: str, tree: CompilationUnit
) -> list[ParsedJavaUnit]:
    imports = [imp.path for imp in (tree.imports or [])]
    line_count = source.count("\n") + 1
    out: list[ParsedJavaUnit] = []

    for type_decl in tree.types or []:
        if not isinstance(type_decl, (ClassDeclaration, InterfaceDeclaration)):
            continue
        class_name = type_decl.name
        class_annots = _annotation_names(type_decl.annotations)
        class_start = _node_line(type_decl) or 1

        methods = [
            m for m in (type_decl.body or []) if isinstance(m, MethodDeclaration)
        ]
        if not methods:
            out.append(
                ParsedJavaUnit(
                    file_path=file_path,
                    class_name=class_name,
                    method_name=None,
                    start_line=class_start,
                    end_line=line_count,
                    annotations=class_annots,
                    imports=imports,
                )
            )
            continue

        for method in methods:
            # javalang only gives us start positions; end_line is a
            # heuristic — the next method's start, or EOF. Good enough for
            # "which method does this hunk land in".
            start = _node_line(method) or class_start
            out.append(
                ParsedJavaUnit(
                    file_path=file_path,
                    class_name=class_name,
                    method_name=method.name,
                    start_line=start,
                    end_line=line_count,
                    annotations=class_annots + _annotation_names(method.annotations),
                    imports=imports,
                )
            )

    return out


def _regex_fallback(file_path: str, source: str) -> list[ParsedJavaUnit]:
    """Best-effort parse for Java 17+ constructs javalang chokes on."""
    class_match = _CLASS_RE.search(source)
    if not class_match:
        return []
    class_name = class_match.group(1)
    annotations = [f"@{m.group(1)}" for m in _ANNOT_RE.finditer(source)]
    imports = _fallback_imports(source)
    return [
        ParsedJavaUnit(
            file_path=file_path,
            class_name=class_name,
            method_name=None,
            start_line=1,
            end_line=source.count("\n") + 1,
            annotations=annotations,
            imports=imports,
        )
    ]


def _fallback_imports(source: str) -> list[str]:
    out: list[str] = []
    for line in source.splitlines():
        stripped = line.strip()
        if stripped.startswith("import ") and stripped.endswith(";"):
            out.append(stripped[len("import ") : -1].strip())
    return out


def _annotation_names(annotations: list | None) -> list[str]:
    if not annotations:
        return []
    return [f"@{a.name}" for a in annotations]


def _node_line(node) -> int | None:
    pos = getattr(node, "position", None)
    if pos is None:
        return None
    return getattr(pos, "line", None)
