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
from event_stream.actions_java import (
    GitlabCiLintAction,
    MavenAction,
    OwaspDepCheckAction,
    PomBumpAction,
    TerraformAction,
    TrivyScanAction,
)
from event_stream.observations import (
    BashObservation,
    CreatePRObservation,
    ErrorObservation,
    FileReadObservation,
    FileWriteObservation,
    LocalDeliveryObservation,
)
from event_stream.observations_java import (
    GitlabCiLintObservation,
    MavenObservation,
    OwaspDepCheckObservation,
    PomBumpObservation,
    TerraformObservation,
    TrivyObservation,
)
from runtime.devbox import Devbox
from runtime.handlers_java import (
    parse_gitlab_ci_lint,
    parse_maven_output,
    parse_owasp_report,
    parse_terraform_output,
    parse_trivy_report,
)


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

    # ------------------------------------------------------------------ Java / target toolchain

    def _bash(self, command: str, timeout: float, cwd: str | None = None) -> BashObservation:
        """Shell helper shared by the Java/Maven/Trivy/etc. handlers."""
        return self.run_bash(BashAction(command=command, timeout=timeout, cwd=cwd))

    def run_maven(self, action: MavenAction) -> MavenObservation:
        parts = ["mvn", "-B", "-q"]
        for k, v in action.properties.items():
            parts.append(f"-D{k}={v}")
        if action.profiles:
            parts.append("-P" + ",".join(action.profiles))
        if action.modules:
            parts.extend(["-pl", ",".join(action.modules), "-am"])
        parts.extend(action.goals)
        obs = self._bash(" ".join(parts), timeout=action.timeout)
        return parse_maven_output(
            goals=action.goals,
            exit_code=obs.exit_code,
            stdout=obs.stdout + "\n" + obs.stderr,
            duration_sec=obs.duration_sec,
        )

    def run_owasp_depcheck(self, action: OwaspDepCheckAction) -> OwaspDepCheckObservation:
        report_rel = "target/dependency-check-report.json"
        cmd = (
            "mvn -B -q org.owasp:dependency-check-maven:check "
            f"-DfailBuildOnCVSS={action.fail_on_cvss} "
            "-Dformat=JSON "
            f"-DjsonOutput={report_rel} "
            "-DautoUpdate=false"
        )
        pom_dir = str(self._resolve(action.pom_path).parent)
        obs = self._bash(cmd, timeout=180.0, cwd=pom_dir)
        report_abs = Path(pom_dir) / report_rel
        result = parse_owasp_report(action.pom_path, report_abs)
        # Surface stdout when the report is missing (plugin not installed, etc.)
        if not result.findings and obs.exit_code != 0:
            result.metadata["mvn_stderr_tail"] = "\n".join(
                obs.stderr.splitlines()[-10:]
            ) or "(empty)"
        return result

    def run_trivy(self, action: TrivyScanAction) -> TrivyObservation:
        report_rel = f".agentic/trivy-{action.target_kind}.json"
        full = Path(self.workspace_path) / report_rel
        full.parent.mkdir(parents=True, exist_ok=True)
        sev = ",".join(action.severities) or "HIGH,CRITICAL"
        if action.target_kind == "image":
            cmd = f"trivy image --format json --severity {sev} --output {report_rel} {action.target}"
        elif action.target_kind == "fs":
            cmd = f"trivy fs --format json --severity {sev} --output {report_rel} {action.target}"
        else:  # config
            cmd = f"trivy config --format json --severity {sev} --output {report_rel} {action.target}"
        self._bash(cmd, timeout=180.0)
        return parse_trivy_report(action.target, full)

    def run_terraform(self, action: TerraformAction) -> TerraformObservation | ErrorObservation:
        if action.command == "apply":
            return ErrorObservation(
                message="terraform apply is tier-3 escalated in v1; emit HumanInterventionAction instead.",
                error_type="TerraformApplyForbidden",
                retryable=False,
            )
        var_flags = " ".join(f'-var="{k}={v}"' for k, v in action.vars.items())
        if action.command == "fmt":
            cmd = "terraform fmt -check -diff"
        elif action.command == "init":
            cmd = "terraform init -no-color -input=false"
        elif action.command == "validate":
            cmd = "terraform validate -no-color"
        else:  # plan
            cmd = f"terraform plan -no-color -input=false -out=tfplan.bin {var_flags}".strip()
        cwd = str(self._resolve(action.cwd))
        obs = self._bash(cmd, timeout=180.0, cwd=cwd)
        return parse_terraform_output(
            command=action.command,
            exit_code=obs.exit_code,
            stdout=obs.stdout + "\n" + obs.stderr,
        )

    def run_pom_bump(self, action: PomBumpAction) -> PomBumpObservation | ErrorObservation:
        from tools.agent_skills import pom_parser

        full = self._resolve(action.pom_path)
        if not full.exists():
            return ErrorObservation(
                message=f"pom.xml not found: {action.pom_path}",
                error_type="FileNotFoundError",
                retryable=False,
            )
        original = full.read_text(encoding="utf-8")
        try:
            doc = pom_parser.load_pom(full)
            old_version = pom_parser.set_version(
                doc, action.group_id, action.artifact_id, action.new_version
            )
            pom_parser.save(doc)
        except (LookupError, ValueError) as e:
            return ErrorObservation(
                message=str(e),
                error_type=type(e).__name__,
                retryable=False,
            )
        updated = full.read_text(encoding="utf-8")
        return PomBumpObservation(
            pom_path=action.pom_path,
            group_id=action.group_id,
            artifact_id=action.artifact_id,
            old_version=old_version,
            new_version=action.new_version,
            diff=pom_parser.diff(original, updated, action.pom_path),
        )

    def run_gitlab_ci_lint(self, action: GitlabCiLintAction) -> GitlabCiLintObservation:
        # v1: prefer `glab ci lint` if available, otherwise fall back to a
        # bare YAML syntax check so the blueprint can still flag broken files.
        glab_check = self._bash("command -v glab", timeout=5.0)
        if glab_check.exit_code == 0:
            obs = self._bash(f"glab ci lint --path {action.ci_file}", timeout=30.0)
        else:
            obs = self._bash(
                f"python3 -c 'import yaml,sys; yaml.safe_load(open(\"{action.ci_file}\"))'",
                timeout=10.0,
            )
        return parse_gitlab_ci_lint(
            ci_file=action.ci_file,
            exit_code=obs.exit_code,
            stdout=obs.stdout,
            stderr=obs.stderr,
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

    _DELIVERY_SKIP_DIRS = frozenset(
        {
            ".git",
            ".agentic_pr",
            "__pycache__",
            "node_modules",
            ".venv",
            ".pytest_cache",
            ".ruff_cache",
            ".mypy_cache",
            ".cache",
            ".tox",
            ".nox",
            ".eggs",
            "dist",
            "build",
            ".ipynb_checkpoints",
            ".next",
            ".vscode",
            ".idea",
        }
    )

    _DELIVERY_SKIP_FILE_NAMES = frozenset({".DS_Store"})

    def deliver_local(self, action: LocalDeliveryAction) -> LocalDeliveryObservation:
        """Copy the workspace tree to ``action.destination`` on the host.

        Skips common VCS/build/cache directories and obvious editor temp files.
        Refuses to overwrite a non-empty destination unless ``action.overwrite=True``.
        Writes a comprehensive ``MANIFEST.md`` with the review agent's title/body
        and instructions for how to use the delivered folder.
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

        def should_skip(rel: Path, src: Path) -> bool:
            # Skip obvious directory names.
            for part in rel.parts:
                if part in self._DELIVERY_SKIP_DIRS:
                    return True
                # Skip directories that end with _cache or -cache
                if part.endswith("_cache") or part.endswith("-cache"):
                    return True
            # Skip common unwanted files
            if src.is_file():
                if src.name in self._DELIVERY_SKIP_FILE_NAMES:
                    return True
                if src.suffix in {".pyc", ".pyo", ".swp", ".tmp"}:
                    return True
            return False

        for src in workspace.rglob("*"):
            rel = src.relative_to(workspace)
            if should_skip(rel, src):
                continue
            target = dest / rel
            if src.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, target)
            files_copied.append(str(rel))
            try:
                bytes_copied += target.stat().st_size
            except OSError:
                # Non-critical: continue if stat fails for some reason.
                pass

        manifest = dest / "MANIFEST.md"
        manifest_contents = [f"# {action.title}", "", action.body or "", ""]
        manifest_contents.extend([
            "## How to use this delivery",
            "",
            "1. Inspect the delivered files to understand the change.",
            "2. For Python projects: create a virtualenv and install deps:\n   ``python -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt``",
            "3. Run tests (if present): ``pytest -q``",
            "4. Run the main script if applicable, e.g. ``python random_number_generator.py``",
            "5. If integrating into a repository, review the files and commit as needed.",
            "",
            "## Excluded files and directories",
            "",
            "The delivery intentionally excludes common cache/build directories and editor temp files to keep the export clean:",
            "",
            "- .pytest_cache, .mypy_cache, .ruff_cache, .cache, __pycache__, .ipynb_checkpoints",
            "- dist, build, .eggs, .tox, .nox, node_modules",
            "- .DS_Store and common temp file suffixes (.pyc, .pyo, .swp, .tmp)",
            "",
            "## Files included",
            "",
        ])

        # Add a concise listing (full list appended). Keep listing reasonably sized.
        max_list = 1000
        for i, f in enumerate(files_copied):
            if i >= max_list:
                manifest_contents.append(f"- (and {len(files_copied)-max_list} more files)")
                break
            manifest_contents.append(f"- {f}")

        manifest_contents.extend(["", f"Total files: {len(files_copied)}", f"Total bytes: {bytes_copied}"])
        manifest.write_text("\n".join(manifest_contents), encoding="utf-8")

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
