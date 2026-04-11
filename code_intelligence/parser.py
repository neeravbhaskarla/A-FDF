"""Python-only ast parser. Tree-sitter multi-language is v2.

Returns function-level units with light metadata per CLAUDE.md §3.6.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class ParsedFunction:
    file_path: str
    function_name: str
    start_line: int
    end_line: int
    source: str
    imports: list[str] = field(default_factory=list)
    calls: list[str] = field(default_factory=list)
    language: str = "python"


def parse_python_file(path: str | Path) -> list[ParsedFunction]:
    p = Path(path)
    try:
        source = p.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(p))
    except (SyntaxError, UnicodeDecodeError, OSError):
        return []

    imports = _collect_imports(tree)
    out: list[ParsedFunction] = []

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            func_source = ast.get_source_segment(source, node) or ""
            out.append(
                ParsedFunction(
                    file_path=str(p),
                    function_name=node.name,
                    start_line=node.lineno,
                    end_line=getattr(node, "end_lineno", node.lineno),
                    source=func_source,
                    imports=list(imports),
                    calls=_collect_calls(node),
                )
            )
    return out


def _collect_imports(tree: ast.AST) -> list[str]:
    out: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            out.append(node.module)
    return out


def _collect_calls(func: ast.FunctionDef | ast.AsyncFunctionDef) -> list[str]:
    out: list[str] = []
    for node in ast.walk(func):
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                out.append(node.func.id)
            elif isinstance(node.func, ast.Attribute):
                out.append(node.func.attr)
    return out
