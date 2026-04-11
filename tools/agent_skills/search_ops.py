"""Search operations — return Action subclasses.

Code intelligence search is resolved in-process (not a runtime Action) because
the index lives on the host, not in the devbox. Callers that want a semantic
search should call ``CodeIndexer.search()`` directly.

Grep-style searches inside the devbox workspace are expressed as BashActions
so the runtime mediates access.
"""

from __future__ import annotations

from event_stream.actions import BashAction


def grep_workspace(pattern: str, glob: str = "**/*") -> BashAction:
    # Uses POSIX grep for maximum portability.
    # -R recursive, -n line numbers, --include for glob filter, -I skip binaries
    glob_arg = f"--include='{glob}'" if glob else ""
    cmd = f"grep -RIn {glob_arg} -- {_quote(pattern)} ."
    return BashAction(command=cmd, timeout=15.0)


def find_files(name_pattern: str) -> BashAction:
    return BashAction(command=f"find . -type f -name {_quote(name_pattern)}", timeout=15.0)


# Convenience alias exposed in __init__.
def search_code(pattern: str, glob: str = "**/*") -> BashAction:
    return grep_workspace(pattern, glob)


def _quote(s: str) -> str:
    return "'" + s.replace("'", "'\\''") + "'"
