"""Tests for runtime/permissions.py — Vodale 4-step flow."""

from __future__ import annotations

from event_stream.actions import (
    BashAction,
    CreatePRAction,
    ReadFileAction,
    WriteFileAction,
)
from runtime.permissions import Decision, check


def test_read_file_is_always_allowed():
    r = check(ReadFileAction(path="src/x.py"))
    assert r.decision is Decision.ALLOW


def test_safe_bash_prefix_auto_allowed():
    r = check(BashAction(command="git status"))
    assert r.decision is Decision.ALLOW
    assert "safe-command" in r.reason


def test_unknown_bash_escalates():
    r = check(BashAction(command="curl https://example.com"))
    assert r.decision is Decision.ESCALATE


def test_injection_escalates_even_with_safe_prefix():
    r = check(BashAction(command="git status && rm -rf /tmp/foo"))
    assert r.decision is Decision.ESCALATE
    assert "metacharacters" in r.reason


def test_hard_deny_fires_before_allowed_tools():
    action = BashAction(command="rm -rf /")
    r = check(action, allowed_tools=["bash(deadbeef00)"])  # irrelevant fp
    assert r.decision is Decision.DENY


def test_allowed_tools_allows_previously_approved():
    action = BashAction(command="curl https://example.com")
    first = check(action)
    assert first.decision is Decision.ESCALATE
    # A human approves it by adding the fingerprint.
    second = check(action, allowed_tools=[first.fingerprint])
    assert second.decision is Decision.ALLOW


def test_write_file_allowed_inside_devbox():
    r = check(WriteFileAction(path="src/x.py", content="hello"))
    assert r.decision is Decision.ALLOW


def test_create_pr_allowed_inside_devbox():
    r = check(CreatePRAction(title="t", body="b", branch="feature/x"))
    assert r.decision is Decision.ALLOW
