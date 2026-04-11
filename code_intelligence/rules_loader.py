"""Directory-scoped rules loader (CLAUDE.md §3.7).

Walks up from a file path to find the nearest ``.agent-rules`` file and
returns its contents. Rules are concatenated innermost-first so that a
deeper directory can add constraints to its ancestors.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Union


@dataclass
class AgentRules:
    sources: list[Path]       # every .agent-rules file found, innermost first
    content: str              # concatenated content ready for the prompt


class RulesLoader:
    FILE_NAME = ".agent-rules"

    def __init__(self, workspace_root: Union[str, Path]) -> None:
        self.workspace_root = Path(workspace_root).resolve()

    def load_for(self, file_path: Union[str, Path]) -> AgentRules:
        """Find .agent-rules files walking from file_path up to workspace_root."""
        target = Path(file_path)
        if not target.is_absolute():
            target = (self.workspace_root / target).resolve()

        # Ensure we stay inside the workspace. If not, fall back to root only.
        try:
            target.relative_to(self.workspace_root)
        except ValueError:
            target = self.workspace_root

        sources: list[Path] = []
        current = target if target.is_dir() else target.parent
        while True:
            rules_file = current / self.FILE_NAME
            if rules_file.is_file():
                sources.append(rules_file)
            if current == self.workspace_root or current.parent == current:
                break
            current = current.parent

        if not sources:
            return AgentRules(sources=[], content="")

        parts: list[str] = []
        for src in sources:
            try:
                text = src.read_text(encoding="utf-8").strip()
            except OSError:
                continue
            if text:
                parts.append(f"# from {src}\n{text}")
        return AgentRules(sources=sources, content="\n\n".join(parts))
