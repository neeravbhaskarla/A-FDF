"""SandboxManager — devbox lifecycle context manager (CLAUDE.md §3.5)."""

from __future__ import annotations

import contextlib
from collections.abc import Iterator
from pathlib import Path

from runtime.devbox import Devbox
from runtime.local_devbox import LocalDevbox


class SandboxManager:
    """Factory for Devboxes. v1 only knows about LocalDevbox."""

    def __init__(self, runtime: str = "local") -> None:
        if runtime != "local":
            raise ValueError(
                f"Unknown runtime {runtime!r}. v1 only supports 'local'. "
                "DockerDevbox is a v2 drop-in behind the same Devbox ABC."
            )
        self.runtime = runtime

    @contextlib.contextmanager
    def create_devbox(
        self,
        repo_path: str | Path,
        branch: str = "main",
        *,
        clone: bool = True,
    ) -> Iterator[Devbox]:
        box = LocalDevbox(repo_path, branch=branch, clone=clone)
        try:
            yield box
        finally:
            box.teardown()


# Module-level default used by the gateway.
default_manager = SandboxManager()
