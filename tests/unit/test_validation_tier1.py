"""Unit tests for the Tier 1 static gate (CLAUDE.md §4)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from runtime.local_devbox import LocalDevbox
from validation.tier1_static import Tier1StaticGate

RUFF_AVAILABLE = shutil.which("ruff") is not None
MYPY_AVAILABLE = shutil.which("mypy") is not None


@pytest.fixture()
def clean_python_repo(tmp_path: Path) -> Path:
    """A minimal repo that passes ruff and mypy."""
    (tmp_path / "main.py").write_text(
        '"""Module docstring."""\n\n\ndef add(a: int, b: int) -> int:\n    return a + b\n',
        encoding="utf-8",
    )
    return tmp_path


@pytest.fixture()
def lint_dirty_repo(tmp_path: Path) -> Path:
    """A repo with an unused import — ruff should flag it."""
    (tmp_path / "dirty.py").write_text(
        "import os\n\n\ndef noop():\n    return 1\n",
        encoding="utf-8",
    )
    return tmp_path


@pytest.mark.skipif(not RUFF_AVAILABLE, reason="ruff not installed")
def test_tier1_passes_on_clean_repo(clean_python_repo: Path) -> None:
    devbox = LocalDevbox(clean_python_repo, clone=False)
    gate = Tier1StaticGate(run_mypy=MYPY_AVAILABLE)
    result = gate.run(devbox, attempt=1)
    assert result.passed is True
    assert all(obs.tier == 1 for obs in result.observations)
    assert all(obs.attempt == 1 for obs in result.observations)
    # Always run ruff; mypy only if installed.
    tools = {obs.tool for obs in result.observations}
    assert "ruff" in tools
    if MYPY_AVAILABLE:
        assert "mypy" in tools


@pytest.mark.skipif(not RUFF_AVAILABLE, reason="ruff not installed")
def test_tier1_fails_on_unused_import(lint_dirty_repo: Path) -> None:
    devbox = LocalDevbox(lint_dirty_repo, clone=False)
    gate = Tier1StaticGate(run_mypy=False)
    result = gate.run(devbox, attempt=1)
    assert result.passed is False
    # At least one observation should report failure with ruff details.
    failing = [o for o in result.observations if not o.passed]
    assert failing, "expected at least one failing CIObservation"
    assert any("F401" in o.details or "unused" in o.details.lower() for o in failing)


def test_tier1_emits_ci_observation_shape(lint_dirty_repo: Path) -> None:
    """Regardless of whether ruff is installed, the gate should produce CIObservations."""
    if not RUFF_AVAILABLE:
        pytest.skip("ruff not installed")
    devbox = LocalDevbox(lint_dirty_repo, clone=False)
    gate = Tier1StaticGate(run_mypy=False)
    result = gate.run(devbox, attempt=3)
    for obs in result.observations:
        assert obs.kind == "ci"
        assert obs.source == "tier1_static"
        assert obs.attempt == 3
        assert isinstance(obs.passed, bool)
