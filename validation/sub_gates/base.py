"""Sub-gate ABCs + shared converters from typed observations to CIObservation.

A sub-gate is a pure Python callable (no LLM) that runs one toolchain's
checks and returns a list of CI observations. Tier 1 and Tier 2 dispatchers
aggregate those lists into a ``TierNResult``.

Why lists rather than a single observation? Most toolchains produce more
than one useful signal (Checkstyle + SpotBugs, ``fmt`` + ``validate``,
multi-module Maven reactor summaries), and collapsing them into a single
observation loses the per-tool PR-attach context humans want.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from event_stream.observations import CIObservation
from event_stream.observations_java import (
    GitlabCiLintObservation,
    MavenObservation,
    TerraformObservation,
    TrivyObservation,
)
from runtime.devbox import Devbox


class StaticSubGate(ABC):
    """Tier 1 sub-gate: fast static checks (<15s per sub-gate)."""

    tool_name: str = "subgate"

    @abstractmethod
    def run(self, devbox: Devbox, attempt: int) -> list[CIObservation]:
        ...


class TestSubGate(ABC):
    """Tier 2 sub-gate: selective test runner (<120s total)."""

    tool_name: str = "subgate"

    @abstractmethod
    def run(self, devbox: Devbox, attempt: int) -> list[CIObservation]:
        ...


# --------------------------------------------------------------- Converters

def maven_to_ci(
    tier: int, tool: str, attempt: int, obs: MavenObservation
) -> CIObservation:
    details = obs.stdout_tail or ""
    if obs.failed_modules:
        details = f"failed modules: {', '.join(obs.failed_modules)}\n{details}"
    return CIObservation(
        tier=tier,
        tool=tool,
        passed=obs.exit_code == 0,
        details=details,
        duration_sec=obs.duration_sec,
        attempt=attempt,
        source=f"tier{tier}_maven",
    )


def terraform_to_ci(
    tier: int, tool: str, attempt: int, obs: TerraformObservation
) -> CIObservation:
    details = obs.stdout_tail or ""
    if obs.plan_summary:
        details = (
            f"plan: +{obs.plan_summary.get('add', 0)} "
            f"~{obs.plan_summary.get('change', 0)} "
            f"-{obs.plan_summary.get('destroy', 0)}\n{details}"
        )
    return CIObservation(
        tier=tier,
        tool=tool,
        passed=obs.exit_code == 0,
        details=details,
        attempt=attempt,
        source=f"tier{tier}_terraform",
    )


def gitlab_ci_to_ci(
    tier: int, tool: str, attempt: int, obs: GitlabCiLintObservation
) -> CIObservation:
    return CIObservation(
        tier=tier,
        tool=tool,
        passed=obs.valid,
        details="\n".join(obs.errors) if obs.errors else "ok",
        attempt=attempt,
        source=f"tier{tier}_gitlab_ci",
    )


def trivy_to_ci(
    tier: int, tool: str, attempt: int, obs: TrivyObservation
) -> CIObservation:
    passed = obs.critical_count == 0 and obs.high_count == 0
    summary = f"CRITICAL={obs.critical_count} HIGH={obs.high_count}"
    if obs.vulnerabilities:
        top = ", ".join(
            f"{v.vuln_id}({v.severity})" for v in obs.vulnerabilities[:5]
        )
        summary = f"{summary} — top: {top}"
    return CIObservation(
        tier=tier,
        tool=tool,
        passed=passed,
        details=summary,
        attempt=attempt,
        source=f"tier{tier}_trivy",
    )
