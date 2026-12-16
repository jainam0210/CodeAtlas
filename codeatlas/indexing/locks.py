"""Cross-process coordination of indexing jobs (one CodeAtlas home, many processes).

``codeatlas serve`` and every ``codeatlas import|index|refresh`` share one home. Two
advisory ``flock`` locks keep them apart; the kernel releases both when a process dies,
however it dies, so there is nothing stale to clean up:

* ``index.lock``: held while a job runs, so only one job runs per home at a time and memory
  use does not double. Other jobs wait and stay ``queued``.
* ``jobs/<run id>.lock``: held from the moment a job is created until it ends, by the
  process that will run it. A starting process can therefore tell a job that was really
  interrupted from one that is queued or running elsewhere.
"""

from __future__ import annotations

import fcntl
import logging
import os
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

log = logging.getLogger(__name__)
POLL_S = 0.2

_claims: dict[tuple[str, int], int] = {}
_claims_lock = threading.Lock()


def _open(path: Path) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    return os.open(path, os.O_RDWR | os.O_CREAT, 0o600)


def _try_lock(fd: int) -> bool:
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return False
    return True


@contextmanager
def index_slot(home: Path, on_wait: Callable[[], None] | None = None) -> Iterator[None]:
    """Hold the home's only indexing slot; ``on_wait`` is called once if it is taken."""
    fd = _open(home / "index.lock")
    try:
        waited = False
        while not _try_lock(fd):
            if not waited and on_wait is not None:
                on_wait()
            waited = True
            time.sleep(POLL_S)
        yield
    finally:
        os.close(fd)  # closing the descriptor releases the lock


def _claim_path(home: Path, run_id: int) -> Path:
    return home / "jobs" / f"{run_id}.lock"


def claim_run(home: Path, run_id: int) -> None:
    """Mark ``run_id`` as owned by this process until :func:`release_run`."""
    fd = _open(_claim_path(home, run_id))
    if not _try_lock(fd):  # pragma: no cover - run ids are never reused
        os.close(fd)
        raise RuntimeError(f"job {run_id} is already owned by another process")
    with _claims_lock:
        _claims[(str(home), run_id)] = fd


def release_run(home: Path, run_id: int) -> None:
    with _claims_lock:
        fd = _claims.pop((str(home), run_id), None)
    if fd is None:
        return
    try:
        _claim_path(home, run_id).unlink(missing_ok=True)
    except OSError as exc:  # the file alone claims nothing; the next check removes it
        log.warning("could not remove the lock file of job %s: %s", run_id, exc.strerror)
    finally:
        os.close(fd)


def run_is_claimed(home: Path, run_id: int) -> bool:
    """True while a live process (this one or another) owns ``run_id``."""
    path = _claim_path(home, run_id)
    try:
        fd = os.open(path, os.O_RDWR)
    except FileNotFoundError:
        return False
    try:
        if not _try_lock(fd):
            return True
        path.unlink(missing_ok=True)  # left by a process that died
        return False
    finally:
        os.close(fd)
