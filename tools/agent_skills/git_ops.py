"""Git operations — return Action subclasses."""

from __future__ import annotations

from event_stream.actions import BashAction, CreatePRAction


def git_status() -> BashAction:
    return BashAction(command="git status --porcelain=v1", timeout=10.0)


def git_diff(staged: bool = False) -> BashAction:
    cmd = "git diff --cached" if staged else "git diff"
    return BashAction(command=cmd, timeout=10.0)


def git_add(paths: list[str] | None = None) -> BashAction:
    target = " ".join(paths) if paths else "-A"
    return BashAction(command=f"git add {target}", timeout=10.0)


def git_commit(message: str) -> BashAction:
    # escape single quotes for shell safety
    safe = message.replace("'", "'\\''")
    return BashAction(command=f"git commit -m '{safe}'", timeout=15.0)


def git_checkout_branch(branch: str) -> BashAction:
    return BashAction(command=f"git checkout -B {branch}", timeout=10.0)


def create_pr(title: str, body: str, branch: str, base: str = "main", draft: bool = False) -> CreatePRAction:
    return CreatePRAction(title=title, body=body, branch=branch, base=base, draft=draft)
