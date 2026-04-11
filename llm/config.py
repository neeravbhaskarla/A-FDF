"""Loader for config/llm.yaml (CLAUDE.md §7)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Union

import yaml  # type: ignore[import-untyped]


@dataclass
class LLMConfig:
    default_model: str = "claude-sonnet-4-6"
    planning_model: str = "claude-opus-4-6"
    fast_model: str = "claude-haiku-4-5-20251001"
    embedding_model: str = "text-embedding-3-large"
    agents: dict[str, str] = field(default_factory=dict)
    temperature: float = 0.2
    max_tokens: int = 4096
    summarization_trigger: float = 0.8

    def model_for(self, agent_name: str) -> str:
        return self.agents.get(agent_name, self.default_model)


def load_llm_config(path: Union[str, Path, None] = None) -> LLMConfig:
    path = Path(path or os.environ.get("LLM_CONFIG_PATH") or _default_config_path())
    if not path.exists():
        return LLMConfig()
    with path.open("r", encoding="utf-8") as f:
        data: dict[str, Any] = yaml.safe_load(f) or {}
    return LLMConfig(
        default_model=data.get("default_model", LLMConfig.default_model),
        planning_model=data.get("planning_model", LLMConfig.planning_model),
        fast_model=data.get("fast_model", LLMConfig.fast_model),
        embedding_model=data.get("embedding_model", LLMConfig.embedding_model),
        agents=dict(data.get("agents", {})),
        temperature=float(data.get("temperature", LLMConfig.temperature)),
        max_tokens=int(data.get("max_tokens", LLMConfig.max_tokens)),
        summarization_trigger=float(data.get("summarization_trigger", LLMConfig.summarization_trigger)),
    )


def _default_config_path() -> Path:
    return Path(__file__).resolve().parents[1] / "config" / "llm.yaml"
