"""LocalDevbox — subprocess-based runtime against a cloned temp workspace.

Trade-off: v1 writes to the host filesystem inside a temp dir. No network
isolation and no process sandbox — unsafe against malicious agent output.
Replace with DockerDevbox for production. Interface stays identical.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

from event_stream.actions import (
    BashAction,
    CreatePRAction,
    LocalDeliveryAction,
    ReadFileAction,
    WriteFileAction,
)
from event_stream.observations import (
    BashObservation,
    CreatePRObservation,
    FileReadObservation,
    FileWriteObservation,
    LocalDeliveryObservation,
)
from runtime.devbox import Devbox


class LocalDevbox(Devbox):
    """Workspace-scoped subprocess runner."""

    def __init__(self, source_repo: str | Path, branch: str = "main", *, clone: bool = True) -> None:
        self.source_repo = Path(source_repo).expanduser().resolve()
        self.branch = branch
        self._tempdir: Path | None = None
        self._paused = False

        if clone:
            self._tempdir = Path(tempfile.mkdtemp(prefix="devbox_"))
            self.workspace_path = str(self._tempdir)
            self._clone_source()
        else:
            # Dev convenience: operate directly on source_repo
            self.workspace_path = str(self.source_repo)

    # ------------------------------------------------------------------ setup

    def _clone_source(self) -> None:
        assert self._tempdir is not None
        if not self.source_repo.exists():
            # Fresh empty workspace — useful for tests with synthetic repos.
            return
        if (self.source_repo / ".git").exists():
            subprocess.run(
                ["git", "clone", "--quiet", str(self.source_repo), str(self._tempdir)],
                check=True,
                capture_output=True,
            )
            subprocess.run(
                ["git", "-C", str(self._tempdir), "checkout", "-B", f"agentic/{uuid.uuid4().hex[:8]}"],
                check=False,
                capture_output=True,
            )
        else:
            # Non-git directory: copy the tree.
            shutil.copytree(self.source_repo, self._tempdir, dirs_exist_ok=True)

    # ------------------------------------------------------------------ files

    def _resolve(self, rel_path: str) -> Path:
        """Refuse any path that escapes the workspace."""
        p = Path(rel_path)
        if p.is_absolute():
            # Agents may pass absolute workspace paths; strip if they're inside.
            try:
                p = p.relative_to(self.workspace_path)
            except ValueError as e:
                raise PermissionError(f"Refusing write outside devbox workspace: {rel_path}") from e
        full = (Path(self.workspace_path) / p).resolve()
        workspace = Path(self.workspace_path).resolve()
        if workspace not in full.parents and full != workspace:
            raise PermissionError(f"Refusing write outside devbox workspace: {full}")
        return full

    def read_file(self, action: ReadFileAction) -> FileReadObservation:
        full = self._resolve(action.path)
        if not full.exists():
            return FileReadObservation(path=action.path, content="", exists=False)
        content = full.read_text(encoding="utf-8", errors="replace")
        if action.start_line is not None or action.end_line is not None:
            lines = content.splitlines()
            s = (action.start_line or 1) - 1
            e = action.end_line or len(lines)
            content = "\n".join(lines[s:e])
        return FileReadObservation(path=action.path, content=content, exists=True)

    def write_file(self, action: WriteFileAction) -> FileWriteObservation:
        full = self._resolve(action.path)
        created = not full.exists()
        if action.create_dirs:
            full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text(action.content, encoding="utf-8")
        return FileWriteObservation(
            path=action.path, bytes_written=len(action.content.encode("utf-8")), created=created
        )

    # ------------------------------------------------------------------ bash

    def run_bash(self, action: BashAction) -> BashObservation:
        cwd = self.workspace_path
        if action.cwd:
            cwd = str(self._resolve(action.cwd))
        started = time.monotonic()
        try:
            proc = subprocess.run(
                action.command,
                shell=True,
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=action.timeout,
                env={**os.environ, "PATH": os.environ.get("PATH", "")},
            )
            return BashObservation(
                command=action.command,
                exit_code=proc.returncode,
                stdout=proc.stdout or "",
                stderr=proc.stderr or "",
                duration_sec=time.monotonic() - started,
            )
        except subprocess.TimeoutExpired as e:
            return BashObservation(
                command=action.command,
                exit_code=124,
                stdout=(e.stdout or b"").decode("utf-8", errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or ""),
                stderr=f"Timed out after {action.timeout}s",
                duration_sec=time.monotonic() - started,
            )

    # ------------------------------------------------------------------ PR (stub)

    def create_pr(self, action: CreatePRAction) -> CreatePRObservation:
        # v1 stub: write the PR body to a file and return a fake URL.
        # Real gitlab/github integration is v2 via tools/mcp_servers/gitlab_mcp.
        pr_dir = Path(self.workspace_path) / ".agentic_pr"
        pr_dir.mkdir(exist_ok=True)
        (pr_dir / "title.txt").write_text(action.title, encoding="utf-8")
        (pr_dir / "body.md").write_text(action.body, encoding="utf-8")
        fake_number = int(time.time()) % 10000
        fake_url = f"https://example.invalid/pull/{fake_number}"
        return CreatePRObservation(url=fake_url, number=fake_number, branch=action.branch, draft=action.draft)

    # ------------------------------------------------------------------ local delivery

    _DELIVERY_SKIP_DIRS = frozenset({".git", ".agentic_pr", "__pycache__", "node_modules", ".venv"})

    def deliver_local(self, action: LocalDeliveryAction) -> LocalDeliveryObservation:
        """Copy the workspace tree to ``action.destination`` on the host.

        Skips VCS/cache directories. Refuses to overwrite a non-empty
        destination unless ``action.overwrite=True``. Writes a ``MANIFEST.md``
        with the review agent's title/body so the delivered folder is
        self-describing.
        """
        dest = Path(action.destination).expanduser().resolve()
        if dest.exists() and any(dest.iterdir()) and not action.overwrite:
            raise FileExistsError(
                f"Destination {dest} is not empty; set overwrite=true to replace."
            )
        dest.mkdir(parents=True, exist_ok=True)

        workspace = Path(self.workspace_path).resolve()
        files_copied: list[str] = []
        bytes_copied = 0
        for src in workspace.rglob("*"):
            rel = src.relative_to(workspace)
            if any(part in self._DELIVERY_SKIP_DIRS for part in rel.parts):
                continue
            target = dest / rel
            if src.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, target)
            files_copied.append(str(rel))
            bytes_copied += target.stat().st_size

        manifest = dest / "MANIFEST.md"
        manifest.write_text(
            f"# {action.title}\n\n{action.body}\n", encoding="utf-8"
        )
        return LocalDeliveryObservation(
            destination=str(dest),
            files_copied=files_copied,
            bytes_copied=bytes_copied,
            manifest_path=str(manifest),
        )

    # ------------------------------------------------------------------ lifecycle

    def pause(self) -> None:
        self._paused = True
        # In v1 this is bookkeeping only. A Docker runtime would suspend the container.

    def teardown(self) -> None:
        if self._paused:
            # CLAUDE.md §4: escalated tasks keep the devbox for engineer inspection.
            return
        if self._tempdir and self._tempdir.exists():
            shutil.rmtree(self._tempdir, ignore_errors=True)
            self._tempdir = None
