"""AgentSkills — functions that return Action subclasses. They never execute.

Agents call these to build Actions; the runtime executes the Actions and
produces Observations that are appended to the event stream.
"""

from tools.agent_skills.file_ops import read_file, write_file
from tools.agent_skills.git_ops import create_pr, git_diff, git_status
from tools.agent_skills.search_ops import search_code
from tools.agent_skills.shell_ops import run_bash

__all__ = [
    "create_pr",
    "git_diff",
    "git_status",
    "read_file",
    "run_bash",
    "search_code",
    "write_file",
]
