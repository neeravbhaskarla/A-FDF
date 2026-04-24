"""Azure MCP client (CLAUDE.md §6).

v1 is mostly a schema-validating stub, with one exception:
:meth:`AzureMCPClient.acr_list_tags` is actually wired up. It shells
``az acr repository show-tags`` through a devbox (read-only — no manifest
mutation) so the ``pom_vuln_fix`` follow-up blueprint that bumps to the
newest patched image tag has something real to call.

Mutating operations (``acr_delete_tag``) stay stubbed and will land with
the v2 MCP cutover — the schema validation is still enforced in v1 so
callers that misuse the API fail loudly instead of silently.
"""

from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError

from event_stream.actions import BashAction
from event_stream.observations import (
    BashObservation,
    ErrorObservation,
    NotImplementedObservation,
    Observation,
)
from event_stream.observations_java import AcrTagLookupObservation
from runtime.devbox import Devbox
from tools.mcp_servers.base import MCPClient


class AcrListTagsParams(BaseModel):
    model_config = ConfigDict(extra="forbid")
    registry: str
    repository: str
    top: int = 100


class AcrGetManifestParams(BaseModel):
    model_config = ConfigDict(extra="forbid")
    registry: str
    repository: str
    tag: str


class AcrDeleteTagParams(BaseModel):
    model_config = ConfigDict(extra="forbid")
    registry: str
    repository: str
    tag: str


_METHODS: dict[str, type[BaseModel]] = {
    "acr_list_tags": AcrListTagsParams,
    "acr_get_manifest": AcrGetManifestParams,
    "acr_delete_tag": AcrDeleteTagParams,
}


class AzureMCPClient(MCPClient):
    """Schema-validating Azure MCP surface.

    ``acr_list_tags`` requires a bound devbox — pass it at construction
    time. Unbound clients still work for schema validation and the stub
    methods, but ``acr_list_tags`` will error.
    """

    name = "azure_mcp"

    def __init__(self, devbox: Devbox | None = None) -> None:
        self.devbox = devbox

    def call(self, method: str, params: dict[str, Any] | None = None) -> Observation:
        schema = _METHODS.get(method)
        if schema is None:
            return ErrorObservation(
                message=(
                    f"Unknown azure_mcp method {method!r}. Supported: {sorted(_METHODS)}"
                ),
                error_type="UnknownMCPMethod",
                retryable=False,
                source="mcp:azure_mcp",
            )
        try:
            validated = schema.model_validate(params or {})
        except ValidationError as exc:
            return ErrorObservation(
                message=f"azure_mcp.{method} param validation failed: {exc.errors()}",
                error_type="MCPParamValidation",
                retryable=False,
                source="mcp:azure_mcp",
            )

        if method == "acr_list_tags":
            assert isinstance(validated, AcrListTagsParams)
            return self._acr_list_tags(validated)

        return NotImplementedObservation(
            reason=f"azure_mcp.{method} is stubbed in v1 — mutating ACR calls land in v2.",
            hint="Read-only acr_list_tags is real; everything else is deferred.",
            source="mcp:azure_mcp",
        )

    # --- Real (read-only) implementation --------------------------------- #

    def _acr_list_tags(self, p: AcrListTagsParams) -> Observation:
        if self.devbox is None:
            return ErrorObservation(
                message="azure_mcp.acr_list_tags requires a bound devbox.",
                error_type="MCPUnbound",
                retryable=False,
                source="mcp:azure_mcp",
            )
        cmd = (
            f"az acr repository show-tags --name {p.registry} "
            f"--repository {p.repository} --top {p.top} --orderby time_desc "
            f"--output json"
        )
        obs = self.devbox.run_bash(BashAction(command=cmd, timeout=30.0, source="azure_mcp"))
        if not isinstance(obs, BashObservation) or obs.exit_code != 0:
            return ErrorObservation(
                message=f"az acr show-tags failed: {getattr(obs, 'stderr', '')[:400]}",
                error_type="AzureCliError",
                retryable=True,
                source="mcp:azure_mcp",
            )
        try:
            tags = json.loads(obs.stdout or "[]")
            if not isinstance(tags, list):
                raise ValueError("expected a JSON array of tag strings")
        except (ValueError, json.JSONDecodeError) as exc:
            return ErrorObservation(
                message=f"az acr show-tags output was not valid JSON: {exc}",
                error_type="AzureCliError",
                retryable=False,
                source="mcp:azure_mcp",
            )
        return AcrTagLookupObservation(
            registry=p.registry,
            repository=p.repository,
            tags=[str(t) for t in tags],
            recommended_tag=_recommend_tag([str(t) for t in tags]),
            source="mcp:azure_mcp",
        )


def _recommend_tag(tags: list[str]) -> str | None:
    """Pick the highest semver-looking tag, preferring non-prerelease.

    ACR's ``--orderby time_desc`` already puts the newest push first, but
    "newest push" isn't the same as "highest patched version" — a
    hotfix for an older major often lands after the newest minor. So we
    re-sort by a coarse semver tuple and drop obvious pre-release tags.
    """
    import re

    sem_re = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:[-+].*)?$")
    ranked: list[tuple[tuple[int, int, int], str]] = []
    for tag in tags:
        m = sem_re.match(tag)
        if not m:
            continue
        if any(marker in tag.lower() for marker in ("rc", "alpha", "beta", "snapshot")):
            continue
        ranked.append(((int(m.group(1)), int(m.group(2)), int(m.group(3))), tag))
    if not ranked:
        return tags[0] if tags else None
    ranked.sort(reverse=True)
    return ranked[0][1]
