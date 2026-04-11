"""Typed config loader (CLAUDE.md §3.7, Vodale two-level config)."""

from config.loader import (
    GlobalConfig,
    MCPServerConfig,
    ProjectConfig,
    load_global,
    load_project,
    save_global,
    save_project,
)

__all__ = [
    "GlobalConfig",
    "MCPServerConfig",
    "ProjectConfig",
    "load_global",
    "load_project",
    "save_global",
    "save_project",
]
