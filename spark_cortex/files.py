"""Careful file handling, shared by the vault and the sessions."""
import contextlib
import os
import secrets
import shutil
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

try:
    import fcntl
except ImportError:                                         # Windows
    fcntl = None


def now(at=None):
    return datetime.fromtimestamp(time.time() if at is None else at, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def private_folder(path):
    path = Path(path)
    if not path.exists():
        path.mkdir(parents=True, mode=0o700)
    return path


def flush(fh):
    fh.flush()
    os.fsync(fh.fileno())


def create(path, data):
    """A new file. FileExistsError when there is one already, so nothing is ever written over."""
    with open(path, "xb") as fh:
        fh.write(data)
        flush(fh)


def replace(path, data):
    """All or nothing: a crash leaves the old file or the new one, never half of one."""
    path = Path(path)
    new = path.with_name(".%s.tmp" % secrets.token_hex(6))
    try:
        create(new, data)
        if path.exists():
            shutil.copymode(path, new)
        os.replace(new, path)
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(new)


class Alone:
    """`with alone:` one writer at a time, also between programs: the page and an agent's MCP server share these files."""

    def __init__(self, path):
        self.path, self.turn, self.depth = path, threading.RLock(), 0

    def __enter__(self):
        self.turn.acquire()
        self.depth += 1
        if self.depth == 1:
            try:
                self.fh = open(self.path, "a+b")
                if fcntl:
                    fcntl.flock(self.fh, fcntl.LOCK_EX)
                else:
                    import msvcrt
                    while True:
                        try:
                            self.fh.seek(0)
                            msvcrt.locking(self.fh.fileno(), msvcrt.LK_LOCK, 1)
                            break
                        except OSError:
                            continue
            except BaseException:
                self.depth -= 1
                self.turn.release()
                raise

    def __exit__(self, *a):
        self.depth -= 1
        if not self.depth:
            if not fcntl:
                import msvcrt
                self.fh.seek(0)
                msvcrt.locking(self.fh.fileno(), msvcrt.LK_UNLCK, 1)
            self.fh.close()
        self.turn.release()
