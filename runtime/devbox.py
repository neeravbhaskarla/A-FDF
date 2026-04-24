"""Devbox ABC (CLAUDE.md §3.5).

A Devbox is the unit of isolated execution for a single task. v1 ships
``LocalDevbox`` only; ``DockerDevbox`` can drop in behind this ABC.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from event_stream.actions import (
    Action,
    BashAction,
    CreatePRAction,
    IPythonAction,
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
    NotImplementedObservation,
    Observation,
)
from event_stream.observations_java import (
    GitlabCiLintObservation,
    MavenObservation,
    OwaspDepCheckObservation,
    PomBumpObservation,
    TerraformObservation,
    TrivyObservation,
)


class Devbox(ABC):
    """Ephemeral isolated workspace."""

    workspace_path: str
    #: Tool fingerprints a human has already approved for this devbox session.
    #: Populated from ProjectConfig.allowed_tools at task launch time and
    #: consulted by ``runtime.permissions.check`` before each action runs.
    allowed_tools: frozenset[str] = frozenset()

    @abstractmethod
    def read_file(self, action: ReadFileAction) -> FileReadObservation:
        ...

    @abstractmethod
    def write_file(self, action: WriteFileAction) -> FileWriteObservation:
        ...

    @abstractmethod
    def run_bash(self, action: BashAction) -> BashObservation:
        ...

    @abstractmethod
    def create_pr(self, action: CreatePRAction) -> CreatePRObservation:
        ...

    @abstractmethod
    def deliver_local(self, action: LocalDeliveryAction) -> LocalDeliveryObservation:
        ...

    @abstractmethod
    def teardown(self) -> None:
        ...

    def pause(self) -> None:  # noqa: B027 - intentional default; subclasses override
        """Called on tier-3 escalation. Default: no-op (LocalDevbox is synchronous)."""

    def run_ipython(self, action: IPythonAction) -> NotImplementedObservation:
        return NotImplementedObservation(
            reason="IPython runtime is a v2 feature.",
            hint="Use BashAction('python -c ...') in v1.",
        )

    # ------------------------------------------------------------------ Java / target toolchain
    #
    # Subclasses override these with native implementations. The base returns
    # NotImplementedObservation so a blueprint running on a bare Devbox still
    # short-circuits cleanly to escalation instead of crashing.

    def run_maven(self, action: MavenAction) -> MavenObservation | NotImplementedObservation:
        return NotImplementedObservation(
            reason=f"{type(self).__name__} does not implement run_maven.",
            hint="Extend Devbox or use LocalDevbox.",
        )

    def run_trivy(self, action: TrivyScanAction) -> TrivyObservation | NotImplementedObservation:
        return NotImplementedObservation(
            reason=f"{type(self).__name__} does not implement run_trivy.",
            hint="Extend Devbox or use LocalDevbox.",
        )

    def run_owasp_depcheck(
        self, action: OwaspDepCheckAction
    ) -> OwaspDepCheckObservation | NotImplementedObservation:
        return NotImplementedObservation(
            reason=f"{type(self).__name__} does not implement run_owasp_depcheck.",
            hint="Extend Devbox or use LocalDevbox.",
        )

    def run_terraform(
        self, action: TerraformAction
    ) -> TerraformObservation | NotImplementedObservation | ErrorObservation:
        return NotImplementedObservation(
            reason=f"{type(self).__name__} does not implement run_terraform.",
            hint="Extend Devbox or use LocalDevbox.",
        )

    def run_gitlab_ci_lint(
        self, action: GitlabCiLintAction
    ) -> GitlabCiLintObservation | NotImplementedObservation:
        return NotImplementedObservation(
            reason=f"{type(self).__name__} does not implement run_gitlab_ci_lint.",
            hint="Extend Devbox or use LocalDevbox.",
        )

    def run_pom_bump(
        self, action: PomBumpAction
    ) -> PomBumpObservation | NotImplementedObservation | ErrorObservation:
        return NotImplementedObservation(
            reason=f"{type(self).__name__} does not implement run_pom_bump.",
            hint="Extend Devbox or use LocalDevbox.",
        )

    # ------------------------------------------------------------------ generic

    def execute(self, action: Action) -> Observation:
        """Dispatch an Action to the right handler and return its Observation.

        Every action passes through ``runtime.permissions.check`` first. A
        DENY short-circuits to an ``ErrorObservation`` (hard-deny patterns,
        e.g. ``rm -rf /``). An ESCALATE returns an ``ErrorObservation`` with
        ``retryable=True`` so the blueprint's escalation path surfaces it as
        a ``HumanInterventionAction`` rather than silently running.
        """
        from runtime.permissions import Decision  # local to avoid cycle
        from runtime.permissions import check as _check

        result = _check(action, allowed_tools=self.allowed_tools)
        if result.decision is Decision.DENY:
            return ErrorObservation(
                message=f"permission denied: {result.reason} [{result.fingerprint}]",
                error_type="PermissionDenied",
                retryable=False,
            )
        if result.decision is Decision.ESCALATE:
            return ErrorObservation(
                message=(
                    f"permission required for {result.fingerprint}: "
                    f"{result.reason}. Add this fingerprint to "
                    f"ProjectConfig.allowed_tools and resume the task."
                ),
                error_type="PermissionRequired",
                retryable=True,
            )

        try:
            if isinstance(action, ReadFileAction):
                return self.read_file(action)
            if isinstance(action, WriteFileAction):
                return self.write_file(action)
            if isinstance(action, BashAction):
                return self.run_bash(action)
            if isinstance(action, IPythonAction):
                return self.run_ipython(action)
            if isinstance(action, CreatePRAction):
                return self.create_pr(action)
            if isinstance(action, LocalDeliveryAction):
                return self.deliver_local(action)
            if isinstance(action, MavenAction):
                return self.run_maven(action)
            if isinstance(action, TrivyScanAction):
                return self.run_trivy(action)
            if isinstance(action, OwaspDepCheckAction):
                return self.run_owasp_depcheck(action)
            if isinstance(action, TerraformAction):
                return self.run_terraform(action)
            if isinstance(action, GitlabCiLintAction):
                return self.run_gitlab_ci_lint(action)
            if isinstance(action, PomBumpAction):
                return self.run_pom_bump(action)
            return NotImplementedObservation(
                reason=f"Devbox does not handle {action.type_name}.",
                hint="Extend Devbox.execute() if this action should be runtime-backed.",
            )
        except Exception as e:  # noqa: BLE001
            return ErrorObservation(message=str(e), error_type=type(e).__name__)
