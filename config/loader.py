"""Two-level typed config loader — global (~/.agentic/) + project (./.agentic/).

Mirrors Vodale's ``~/.claude/config.json`` / ``./.claude/config.json`` split,
but typed with Pydantic so anything that touches config goes through a
schema instead of a loose dict.

- **Global** — user-wide defaults (log dir, default model, MCP servers).
- **Project** — per-repo state (allowed_tools, cumulative USD cost).

Writes are atomic (tempfile + os.replace) so a crashed process cannot leave
a half-written config on disk.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

GLOBAL_PATH = Path("~/.agentic/config.json").expanduser()
DEFAULT_LOG_DIR = Path("~/.agentic/logs").expanduser()
PROJECT_DIR_NAME = ".agentic"
PROJECT_FILE_NAME = "config.json"


class MCPServerConfig(BaseModel):
    command: str
    args: list[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)
    transport: Literal["stdio", "sse"] = "stdio"


class GlobalConfig(BaseModel):
    theme: Literal["dark", "light"] = "dark"
    log_dir: Path = Field(default_factory=lambda: DEFAULT_LOG_DIR)
    default_model: str = "claude-sonnet-4-6"
    mcp_servers: dict[str, MCPServerConfig] = Field(default_factory=dict)
    verbose: bool = False

    def resolved_log_dir(self) -> Path:
        return Path(self.log_dir).expanduser()


class ProjectConfig(BaseModel):
    allowed_tools: list[str] = Field(default_factory=list)
    context: dict[str, str] = Field(default_factory=dict)
    mcp_servers: dict[str, MCPServerConfig] = Field(default_factory=dict)
    total_cost_usd: float = 0.0
    history: list[str] = Field(default_factory=list)  # task_ids, newest first


# ------------------------------------------------------------------ IO helpers


def _atomic_write(path: Path, data: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".cfg_", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(data)
        os.replace(tmp_path, path)
    except Exception:
        Path(tmp_path).unlink(missing_ok=True)
        raise


def _read_json(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


# ------------------------------------------------------------------ global


def load_global(path: Path = GLOBAL_PATH) -> GlobalConfig:
    return GlobalConfig.model_validate(_read_json(path))


def save_global(cfg: GlobalConfig, path: Path = GLOBAL_PATH) -> None:
    _atomic_write(path, cfg.model_dump_json(indent=2))


# ------------------------------------------------------------------ project


def project_config_path(project_root: Path | str) -> Path:
    return Path(project_root).expanduser() / PROJECT_DIR_NAME / PROJECT_FILE_NAME


def load_project(project_root: Path | str) -> ProjectConfig:
    return ProjectConfig.model_validate(_read_json(project_config_path(project_root)))


def save_project(cfg: ProjectConfig, project_root: Path | str) -> None:
    _atomic_write(project_config_path(project_root), cfg.model_dump_json(indent=2))
