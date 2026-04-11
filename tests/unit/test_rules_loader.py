"""Unit tests for the directory-scoped rules loader (CLAUDE.md §3.7)."""

from __future__ import annotations

from pathlib import Path

from code_intelligence.rules_loader import RulesLoader


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def test_loads_nearest_rules_file(tmp_path: Path) -> None:
    _write(tmp_path / ".agent-rules", "root-rule")
    _write(tmp_path / "src" / "payments" / ".agent-rules", "never log raw card data")
    _write(tmp_path / "src" / "payments" / "processor.py", "pass\n")

    loader = RulesLoader(tmp_path)
    rules = loader.load_for("src/payments/processor.py")

    # Innermost first, then the root rule.
    assert len(rules.sources) == 2
    assert rules.sources[0] == (tmp_path / "src" / "payments" / ".agent-rules")
    assert rules.sources[1] == (tmp_path / ".agent-rules")
    assert "never log raw card data" in rules.content
    assert "root-rule" in rules.content


def test_returns_empty_when_no_rules_file(tmp_path: Path) -> None:
    _write(tmp_path / "src" / "plain.py", "pass\n")
    loader = RulesLoader(tmp_path)
    rules = loader.load_for("src/plain.py")
    assert rules.sources == []
    assert rules.content == ""


def test_refuses_paths_outside_workspace(tmp_path: Path) -> None:
    _write(tmp_path / ".agent-rules", "root-rule")
    loader = RulesLoader(tmp_path)
    # Path outside the workspace: falls back to workspace root's rules.
    rules = loader.load_for("/etc/passwd")
    assert len(rules.sources) == 1
    assert rules.sources[0] == tmp_path / ".agent-rules"


def test_accepts_directory_paths(tmp_path: Path) -> None:
    _write(tmp_path / "src" / "api" / ".agent-rules", "use idempotency keys")
    loader = RulesLoader(tmp_path)
    rules = loader.load_for(tmp_path / "src" / "api")
    assert any("use idempotency keys" in s.read_text() for s in rules.sources)
