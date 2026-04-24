"""Unit tests for the project-type detection dispatcher (validation/project_type.py)."""

from __future__ import annotations

from pathlib import Path

from validation.project_type import ProjectKind, detect_project_type


def test_empty_workspace_returns_no_kinds(tmp_path: Path) -> None:
    assert detect_project_type(tmp_path) == []


def test_detects_maven_via_pom_xml(tmp_path: Path) -> None:
    (tmp_path / "pom.xml").write_text("<project/>", encoding="utf-8")
    assert detect_project_type(tmp_path) == [ProjectKind.MAVEN]


def test_detects_nested_maven_module(tmp_path: Path) -> None:
    nested = tmp_path / "service-a"
    nested.mkdir()
    (nested / "pom.xml").write_text("<project/>", encoding="utf-8")
    assert ProjectKind.MAVEN in detect_project_type(tmp_path)


def test_detects_terraform_via_tf_suffix(tmp_path: Path) -> None:
    (tmp_path / "main.tf").write_text('resource "null_resource" "noop" {}\n', encoding="utf-8")
    assert detect_project_type(tmp_path) == [ProjectKind.TERRAFORM]


def test_detects_gitlab_ci_only_at_root(tmp_path: Path) -> None:
    """A .gitlab-ci.yml in a subdir shouldn't trigger the GITLAB_CI kind —
    GitLab only honors the root file."""
    nested = tmp_path / "sub"
    nested.mkdir()
    (nested / ".gitlab-ci.yml").write_text("stages: []\n", encoding="utf-8")
    assert ProjectKind.GITLAB_CI not in detect_project_type(tmp_path)

    (tmp_path / ".gitlab-ci.yml").write_text("stages: []\n", encoding="utf-8")
    assert ProjectKind.GITLAB_CI in detect_project_type(tmp_path)


def test_detects_dockerfile_and_suffix_variants(tmp_path: Path) -> None:
    (tmp_path / "Dockerfile").write_text("FROM scratch\n", encoding="utf-8")
    assert detect_project_type(tmp_path) == [ProjectKind.DOCKER]

    (tmp_path / "Dockerfile.dev").write_text("FROM scratch\n", encoding="utf-8")
    assert detect_project_type(tmp_path) == [ProjectKind.DOCKER]


def test_detects_multiple_kinds_in_stable_order(tmp_path: Path) -> None:
    (tmp_path / "pom.xml").write_text("<project/>", encoding="utf-8")
    (tmp_path / "infra.tf").write_text("", encoding="utf-8")
    (tmp_path / ".gitlab-ci.yml").write_text("stages: []\n", encoding="utf-8")
    (tmp_path / "Dockerfile").write_text("FROM scratch\n", encoding="utf-8")
    kinds = detect_project_type(tmp_path)
    assert kinds == [
        ProjectKind.MAVEN,
        ProjectKind.TERRAFORM,
        ProjectKind.GITLAB_CI,
        ProjectKind.DOCKER,
    ]


def test_detection_is_bounded_on_huge_trees(tmp_path: Path) -> None:
    """The walker must stop after ``_MAX_WALK_DIRS`` entries so a huge
    monorepo doesn't stall the dispatcher."""
    for i in range(600):
        (tmp_path / f"f{i}.py").write_text("", encoding="utf-8")
    # No pom.xml / .tf / Dockerfile / .gitlab-ci.yml → still fast.
    import time
    start = time.perf_counter()
    kinds = detect_project_type(tmp_path)
    elapsed = time.perf_counter() - start
    assert kinds == []
    assert elapsed < 1.0, f"detection took {elapsed:.3f}s, should be well under 1s"


def test_handles_nonexistent_path_gracefully(tmp_path: Path) -> None:
    """A nonexistent workspace produces zero kinds (rglob yields nothing)
    — the dispatcher handles it vacuously rather than raising."""
    assert detect_project_type(tmp_path / "does-not-exist") == []
