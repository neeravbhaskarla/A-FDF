"""File operations — return Action subclasses, never execute I/O."""

from __future__ import annotations

from event_stream.actions import ReadFileAction, WriteFileAction


def read_file(path: str, start_line: int | None = None, end_line: int | None = None) -> ReadFileAction:
    return ReadFileAction(path=path, start_line=start_line, end_line=end_line)


def write_file(path: str, content: str, create_dirs: bool = True) -> WriteFileAction:
    return WriteFileAction(path=path, content=content, create_dirs=create_dirs)
