"""Shared pytest fixtures for the enterprise-agentic tests.

Provides:
- tmp_fixture_repo        — a temporary workspace seeded with a known off-by-one bug
- stub_llm                — a StubLLMClient pre-registered with canned agent responses
- local_devbox            — a LocalDevbox operating directly on tmp_fixture_repo
- agent_state             — an AgentState wrapping an empty EventStream
- build_agents            — factory producing {planning, coding, review, codeact, browser}
"""

from __future__ import annotations

from pathlib import Path

import pytest

from agent_hub.browser_agent import BrowserAgent
from agent_hub.codeact_agent import CodeActAgent
from agent_hub.coding_agent import CodingAgent
from agent_hub.planning_agent import PlanningAgent
from agent_hub.review_agent import ReviewAgent
from agent_hub.state import AgentState, TaskMetadata
from event_stream.stream import EventStream
from llm.client import StubLLMClient
from runtime.local_devbox import LocalDevbox

# The correct implementation — this is what the coding agent is "supposed" to write.
CORRECT_PAGINATION = '''"""Offset calculation for paginated queries."""


def calculate_offset(page: int, per_page: int) -> int:
    """Return the zero-based offset for a 1-indexed page number."""
    if page < 1:
        raise ValueError("page must be >= 1")
    if per_page < 1:
        raise ValueError("per_page must be >= 1")
    return (page - 1) * per_page
'''

BUGGY_PAGINATION = '''"""Offset calculation for paginated queries."""


def calculate_offset(page, per_page):
    # BUG: off-by-one — uses page instead of page - 1.
    return page * per_page
'''

PAGINATION_TEST = '''from pagination import calculate_offset


def test_first_page_is_zero():
    assert calculate_offset(1, 20) == 0


def test_second_page_offset():
    assert calculate_offset(2, 20) == 20


def test_tenth_page_offset():
    assert calculate_offset(10, 50) == 450
'''

CONFTEST_CONTENT = '''import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
'''


@pytest.fixture()
def tmp_fixture_repo(tmp_path: Path) -> Path:
    """A minimal target repo with a known off-by-one bug in pagination.py."""
    (tmp_path / "pagination.py").write_text(BUGGY_PAGINATION, encoding="utf-8")
    (tmp_path / "test_pagination.py").write_text(PAGINATION_TEST, encoding="utf-8")
    (tmp_path / "conftest.py").write_text(CONFTEST_CONTENT, encoding="utf-8")
    return tmp_path


@pytest.fixture()
def stub_llm() -> StubLLMClient:
    """Stub LLM client keyed on distinctive substrings of each agent's prompt.

    Ordering matters — StubLLMClient returns the first matching key. Put the
    more specific keys first so the "after a write" branch wins over "any
    coding call".
    """
    write_file_json = (
        '{"write_file": {"path": "pagination.py", "content": '
        + _json_escape(CORRECT_PAGINATION)
        + "}}"
    )
    responses = {
        # Review agent — only prompt that contains "Validation summary".
        "Validation summary": (
            '{"title": "Fix off-by-one in calculate_offset", '
            '"body": "## Summary\\n\\nFixed the off-by-one in pagination.calculate_offset.\\n"}'
        ),
        # Planning agent — only prompt that contains "Repo path (devbox)".
        "Repo path (devbox)": (
            '{"read_files": [], "delegate": '
            '{"agent": "coding_agent", "subtask": "Fix off-by-one in pagination.py"}}'
        ),
        # Coding agent AFTER a write has already appeared in the history.
        "FileWriteObservation": '{"done": true}',
        # Coding agent — first call, no writes yet.
        "Workspace:": write_file_json,
    }
    return StubLLMClient(responses)


def _json_escape(text: str) -> str:
    """Produce a valid JSON string literal for embedding in a raw JSON response."""
    import json as _json

    return _json.dumps(text)


@pytest.fixture()
def local_devbox(tmp_fixture_repo: Path) -> LocalDevbox:
    """A LocalDevbox that operates directly on the fixture repo (no clone)."""
    return LocalDevbox(tmp_fixture_repo, clone=False)


@pytest.fixture()
def agent_state(tmp_fixture_repo: Path) -> AgentState:
    metadata = TaskMetadata(
        task_id="task_test0000",
        description="Fix off-by-one in pagination.calculate_offset",
        blueprint="bug_fix",
        repo_path=str(tmp_fixture_repo),
        branch="main",
        workspace_path=str(tmp_fixture_repo),
    )
    return AgentState(
        task="Fix off-by-one in pagination.calculate_offset",
        metadata=metadata,
        events=EventStream(task_id="task_test0000"),
    )


@pytest.fixture()
def build_agents(stub_llm: StubLLMClient) -> dict:
    return {
        "planning_agent": PlanningAgent(llm_client=stub_llm),
        "coding_agent": CodingAgent(llm_client=stub_llm),
        "review_agent": ReviewAgent(llm_client=stub_llm),
        "codeact_agent": CodeActAgent(llm_client=stub_llm),
        "browser_agent": BrowserAgent(llm_client=stub_llm),
    }
