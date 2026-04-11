"""Permission gate for Actions — Vodale 4-step flow, non-interactive variant.

Vodale / Claude Code checks every tool invocation against:

    1. Safe-command list (auto-approve)
    2. Injection detection (flag and require explicit approval)
    3. Persistent allowed-tools list (user already said yes)
    4. Interactive TUI dialog

This framework is non-interactive, so step 4 becomes a `HumanInterventionAction`
that the blueprint's escalation path already knows how to handle. A human
approves by adding the tool fingerprint to `ProjectConfig.allowed_tools` via
the resume/escalation flow and re-launching the task.

The gate only says "this action may proceed" — it does not execute anything.
`Devbox.execute()` calls `check()` before dispatching, and on DENY returns
an `ErrorObservation` instead of running the action. This is the one place
`BashAction` and `WriteFileAction` are vetted before touching the workspace.
"""

from __future__ import annotations

import hashlib
import re
import shlex
from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum

try:
    # Python 3.11+ provides StrEnum in the stdlib.
    from enum import StrEnum
except Exception:
    # Fallback for older Python versions (3.9/3.10): implement a simple
    # StrEnum mixin so code can use the same API without requiring Python 3.11.
    class StrEnum(str, Enum):
        """Backport of StrEnum for Python < 3.11.

        This behaves like an enum whose values are strings. It's intentionally
        minimal — only the inheritance is required by consumers in this repo.
        """
        pass

from event_stream.actions import (
    Action,
    BashAction,
    CreatePRAction,
    LocalDeliveryAction,
    WriteFileAction,
)
from tools.registry import spec_for


class Decision(StrEnum):
    ALLOW = "allow"
    DENY = "deny"  # hard refusal — never runs
    ESCALATE = "escalate"  # needs human approval via allowed_tools


@dataclass(frozen=True)
class PermissionResult:
    decision: Decision
    reason: str
    fingerprint: str  # stable key for allowed_tools persistence


# ---------------------------------------------------------------- safe commands
#
# Exact first-token matches, with optional argument shapes that are always safe.
# Intentionally conservative — false-safe is expensive (blows up the audit
# trail), false-unsafe just bounces through the escalation path.
_SAFE_BASH_PREFIXES: tuple[tuple[str, ...], ...] = (
    ("git", "status"),
    ("git", "diff"),
    ("git", "log"),
    ("git", "branch"),
    ("git", "show"),
    ("ls",),
    ("pwd",),
    ("cat",),
    ("head",),
    ("tail",),
    ("wc",),
    ("which",),
    ("whoami",),
    ("python", "-V"),
    ("python3", "-V"),
    ("node", "-v"),
    ("pytest", "--collect-only"),
    ("pytest", "--version"),
    ("ruff", "--version"),
    ("mypy", "--version"),
)

# Shell meta-characters that indicate command composition / substitution.
# We treat their presence as "not trivially safe" — not an automatic deny.
_INJECTION_RE = re.compile(r"(\|\||&&|[|`;]|\$\(|>\(|<\()")

# Hard-deny list: patterns that should never run under any circumstance in
# the devbox. These bypass even an allowed_tools entry, because they're
# indicative of a compromised agent, not a legitimate operation.
_HARD_DENY_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\brm\s+-rf\s+/(?!tmp|var/folders)"),  # rm -rf / — system wipe
    re.compile(r":\(\)\s*\{\s*:\|:&\s*\}"),  # fork bomb
    re.compile(r"\bdd\s+if=/dev/(zero|random)\s+of=/dev/"),  # device overwrite
    re.compile(r"\bmkfs\."),
    re.compile(r"\bshutdown\b|\breboot\b|\bhalt\b"),
)


def _tokenize_bash(command: str) -> list[str]:
    try:
        return shlex.split(command, posix=True)
    except ValueError:
        # Unbalanced quotes, etc. — treat as "not parseable, needs review".
        return []


def _matches_safe_prefix(tokens: Iterable[str]) -> bool:
    tok = list(tokens)
    for prefix in _SAFE_BASH_PREFIXES:
        if len(tok) >= len(prefix) and tuple(tok[: len(prefix)]) == prefix:
            return True
    return False


def _fingerprint(action: Action) -> str:
    spec = spec_for(action)
    name = spec.name if spec else action.type_name
    if isinstance(action, BashAction):
        key = action.command.strip()
    elif isinstance(action, WriteFileAction):
        key = action.path
    elif isinstance(action, CreatePRAction):
        key = action.branch
    elif isinstance(action, LocalDeliveryAction):
        key = action.destination
    else:
        key = ""
    digest = hashlib.sha1(key.encode("utf-8"), usedforsecurity=False).hexdigest()[:10]
    return f"{name}({digest})"


# ---------------------------------------------------------------- entry point


def check(action: Action, *, allowed_tools: Iterable[str] = ()) -> PermissionResult:
    """Run the 4-step flow against an Action.

    Actions whose ``ToolSpec.needs_permissions`` is False short-circuit to
    ALLOW immediately — reads, delegation, lifecycle markers, etc.
    """
    spec = spec_for(action)
    fp = _fingerprint(action)
    allowed_set = set(allowed_tools)

    if spec is None or not spec.needs_permissions:
        return PermissionResult(Decision.ALLOW, "action is read-only / exempt", fp)

    # BashAction needs the deepest scrutiny — start there.
    if isinstance(action, BashAction):
        cmd = action.command.strip()

        for pattern in _HARD_DENY_PATTERNS:
            if pattern.search(cmd):
                return PermissionResult(
                    Decision.DENY,
                    f"bash command matches hard-deny pattern: {pattern.pattern}",
                    fp,
                )

        tokens = _tokenize_bash(cmd)
        safe_prefix = bool(tokens) and _matches_safe_prefix(tokens)
        has_injection = bool(_INJECTION_RE.search(cmd))

        if fp in allowed_set:
            return PermissionResult(Decision.ALLOW, "present in allowed_tools", fp)

        if safe_prefix and not has_injection:
            return PermissionResult(Decision.ALLOW, "matched safe-command list", fp)

        reason = (
            "bash command contains shell metacharacters — needs explicit approval"
            if has_injection
            else "bash command is not on the safe-command list"
        )
        return PermissionResult(Decision.ESCALATE, reason, fp)

    # WriteFileAction, CreatePRAction, LocalDeliveryAction — write-family.
    if fp in allowed_set:
        return PermissionResult(Decision.ALLOW, "present in allowed_tools", fp)

    # Write-family is allowed by default inside the devbox; the devbox's own
    # workspace-boundary check (`LocalDevbox._resolve`) is what actually
    # confines it. We only deny on hard-deny conditions, and those don't
    # apply here.
    return PermissionResult(Decision.ALLOW, "write-family action inside devbox", fp)
