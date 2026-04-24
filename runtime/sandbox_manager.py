"""SandboxManager — devbox lifecycle context manager (CLAUDE.md §3.5).

Two runtimes are plumbed:

- ``local``: shells commands via subprocess in the host OS. Default for v1
  because every dev box can run it without Docker. This is what the tests
  and the gateway use unless explicitly overridden.
- ``devbox_docker``: launches an ephemeral container from
  ``infra/devbox/Dockerfile`` with ``--network=none`` and the workspace
  bind-mounted at ``/opt/workspace``. Parallel path, not the default — it
  exists so production deployments can swap isolation modes without
  touching blueprint code.

Both paths return a ``Devbox`` — the blueprint layer is runtime-agnostic.
"""

from __future__ import annotations

import contextlib
from collections.abc import Iterator
from pathlib import Path
from typing import Literal

from runtime.devbox import Devbox
from runtime.local_devbox import LocalDevbox

Runtime = Literal["local", "devbox_docker"]

#: Default image tag for the docker runtime. The config loader in
#: ``config/devbox.yaml`` can override this at startup, but unit tests and
#: quick-start scripts don't need the yaml round-trip.
DEFAULT_DEVBOX_IMAGE = "agentic/devbox:latest"


class SandboxManager:
    """Factory for Devboxes. Knows about local + docker runtimes."""

    def __init__(
        self,
        runtime: Runtime = "local",
        *,
        image_tag: str = DEFAULT_DEVBOX_IMAGE,
    ) -> None:
        if runtime not in ("local", "devbox_docker"):
            raise ValueError(
                f"Unknown runtime {runtime!r}. Supported: 'local', 'devbox_docker'."
            )
        self.runtime: Runtime = runtime
        self.image_tag = image_tag

    @contextlib.contextmanager
    def create_devbox(
        self,
        repo_path: str | Path,
        branch: str = "main",
        *,
        clone: bool = True,
    ) -> Iterator[Devbox]:
        if self.runtime == "local":
            box: Devbox = LocalDevbox(repo_path, branch=branch, clone=clone)
        else:
            box = self._create_docker_devbox(repo_path, branch=branch, clone=clone)
        try:
            yield box
        finally:
            box.teardown()

    def _create_docker_devbox(
        self, repo_path: str | Path, *, branch: str, clone: bool
    ) -> Devbox:
        """Lazy-import the DockerDevbox so the local path has no docker dep.

        The DockerDevbox module is optional in v1 — if it isn't installed
        we fail loudly with a helpful message rather than a cryptic
        ``ImportError`` from three frames deep.
        """
        try:
            from runtime.docker_devbox import DockerDevbox  # type: ignore[import-not-found]
        except ImportError as exc:  # pragma: no cover — docker path is parallel
            raise RuntimeError(
                "runtime='devbox_docker' requires runtime/docker_devbox.py — "
                "this module is part of the v2 drop-in and is not yet "
                "implemented. Build the image from infra/devbox/Dockerfile "
                "and land DockerDevbox before flipping the runtime flag."
            ) from exc
        return DockerDevbox(
            repo_path,
            branch=branch,
            clone=clone,
            image_tag=self.image_tag,
        )


# Module-level default used by the gateway.
default_manager = SandboxManager()
