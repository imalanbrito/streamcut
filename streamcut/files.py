"""Reading and writing streamcut's own files (JSON state, text) safely.

The MCP server runs tools and background jobs in threads, and the web page reads the same files from another
process. So every write goes to a temporary file of its own that then replaces the target (a reader never sees
half a file, and two writers never share a temporary file), and a read-modify-write is done under `lock(path)`.
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
from contextlib import contextmanager

_RAISE = object()
_UMASK = os.umask(0)              # read once, at import: changing it later would affect other threads
os.umask(_UMASK)
_locks: dict = {}
_locks_guard = threading.Lock()


def lock(path: str) -> threading.RLock:
    """The lock of `path`, shared by the threads of this process: hold it while reading, changing and writing
    the file back."""
    key = os.path.abspath(path)
    with _locks_guard:
        return _locks.setdefault(key, threading.RLock())


def read_json(path: str, default=_RAISE):
    """The JSON in `path`. With `default`, a missing or unreadable file gives that instead of an error: only for
    files that can be rebuilt, never before writing back something the user wrote."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        if default is _RAISE:
            raise
        return default


def read_user_json(path: str) -> dict:
    """A JSON file that a person may have edited by hand: {} if there is none, and an error that names the file
    if it is broken (treating it as empty would overwrite it on the next save)."""
    try:
        return read_json(path)
    except FileNotFoundError:
        return {}
    except ValueError as e:
        raise ValueError(f"{path} is not valid JSON ({e}): fix or remove it") from None


@contextmanager
def replacing(path: str):
    """Yields a temporary path next to `path` (same extension) to write to; it replaces `path` if the block ends
    well and is removed if not, so a failed render never leaves a broken file, nor destroys the previous one."""
    path = os.path.realpath(path)                    # a link (e.g. to a dotfiles folder) stays a link
    folder, name = os.path.split(path)
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".part-", suffix=os.path.splitext(name)[1], dir=folder)
    os.close(fd)
    try:
        yield tmp
        os.chmod(tmp, 0o666 & ~_UMASK)              # mkstemp makes it private
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def write_text(path: str, text: str) -> None:
    with replacing(path) as tmp, open(tmp, "w", encoding="utf-8") as f:
        f.write(text)


def write_json(path: str, data, indent: int | None = 1, default=None) -> None:
    write_text(path, json.dumps(data, ensure_ascii=False, indent=indent, default=default))
