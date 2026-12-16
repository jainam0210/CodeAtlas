"""The one function every git call goes through (SPEC §5.2).

``subprocess.run`` with ``shell=False`` and a timeout, a minimal environment, and these
configuration overrides on every invocation, so a repository's own ``.git/config`` can
never run hooks, an fsmonitor, an ssh command, an external diff or a signature checker:

    git -c core.hooksPath=/dev/null -c core.fsmonitor=false -c core.symlinks=false \\
        -c protocol.file.allow=never -c protocol.ext.allow=never \\
        -c submodule.recurse=false -c core.sshCommand=false -c diff.external= \\
        -c log.showSignature=false -c gpg.program=false (also ssh, x509) -c core.pager=cat ...

``GIT_TERMINAL_PROMPT=0`` and ``GIT_LFS_SKIP_SMUDGE=1`` are always set;
``GIT_CONFIG_NOSYSTEM=1`` only for clones (and fetches into CodeAtlas's own clones).
``GIT_OPTIONAL_LOCKS=0`` stops read commands from opportunistically rewriting the index
of a local repository, which CodeAtlas must never write into.

Only clones and fetches may use the network (https). Every other command runs with
``GIT_NO_LAZY_FETCH=1`` and an empty ``GIT_ALLOW_PROTOCOL``: reading a partial clone never
downloads missing objects, whatever remote the repository's own config names.

A timeout kills git's whole process group. git starts helpers (``git-remote-https``,
``index-pack``) that would otherwise outlive it and hold its output pipes open, so the
caller would keep waiting after the deadline.

Output is read as it arrives and never without a bound: a command's output is collected up
to a limit or handed piecewise to ``sink``, and only the end of its diagnostics is kept.
"""

from __future__ import annotations

import logging
import os
import selectors
import signal
import subprocess
import time
from collections.abc import Callable, Sequence
from pathlib import Path

from codeatlas.ingest.sources import redact_credentials

log = logging.getLogger(__name__)

SANDBOX_FLAGS: tuple[str, ...] = (
    "-c",
    "core.hooksPath=/dev/null",
    "-c",
    "core.fsmonitor=false",
    "-c",
    "core.symlinks=false",
    "-c",
    "protocol.file.allow=never",
    "-c",
    "protocol.ext.allow=never",
    "-c",
    "submodule.recurse=false",
    "-c",
    "core.sshCommand=false",
    "-c",
    "diff.external=",
    # Not in SPEC §5.2: with log.showSignature, `git log` runs the configured gpg program for
    # every signed commit, and a repository can set both itself.
    "-c",
    "log.showSignature=false",
    "-c",
    "gpg.program=false",
    "-c",
    "gpg.ssh.program=false",
    "-c",
    "gpg.x509.program=false",
    "-c",
    "core.pager=cat",
)

#: Environment variables passed through to git; everything else is dropped.
_PASSTHROUGH_ENV = ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "SYSTEMROOT", "USERPROFILE")


#: How often ``run_git`` calls its ``watch`` callback.
WATCH_INTERVAL_S = 0.5
READ_BYTES = 64 * 1024
#: Output kept in memory for one command. The largest legitimate one is the file list of a
#: repository (about a million paths fit); history is streamed instead.
MAX_OUTPUT_BYTES = 128 * 1024 * 1024
#: The end of stderr is kept for the error message.
MAX_STDERR_BYTES = 64 * 1024


class GitError(RuntimeError):
    """A git command failed or timed out. The message never contains credentials."""

    def __init__(self, message: str, *, returncode: int | None = None) -> None:
        super().__init__(message)
        self.returncode = returncode


class GitTimeoutError(GitError):
    """The command did not finish within its time limit and was killed."""


class GitSizeLimitError(GitError):
    """The repository is larger than the clone limit."""


class GitOutputLimitError(GitError):
    """The command printed more than CodeAtlas is prepared to hold in memory."""


def git_env(*, clone: bool = False) -> dict[str, str]:
    env = {k: os.environ[k] for k in _PASSTHROUGH_ENV if k in os.environ}
    env.update(
        GIT_TERMINAL_PROMPT="0",
        GIT_LFS_SKIP_SMUDGE="1",
        GIT_OPTIONAL_LOCKS="0",
        GIT_ASKPASS="",
        SSH_ASKPASS="",
        LC_ALL="C",
    )
    if clone:
        env["GIT_CONFIG_NOSYSTEM"] = "1"
        env["GIT_ALLOW_PROTOCOL"] = "https"
    else:
        env["GIT_NO_LAZY_FETCH"] = "1"
        env["GIT_ALLOW_PROTOCOL"] = ""
    return env


def build_argv(args: Sequence[str]) -> list[str]:
    return ["git", *SANDBOX_FLAGS, *args]


def _kill_group(proc: subprocess.Popen[bytes]) -> None:
    """Kill git and every helper it started, then reap it."""
    try:
        os.killpg(proc.pid, signal.SIGKILL)  # start_new_session makes pid the group id
    except (ProcessLookupError, PermissionError):
        proc.kill()
    proc.wait()


def _pump(
    proc: subprocess.Popen[bytes],
    timeout: float,
    watch: Callable[[], None] | None,
    sink: Callable[[bytes], None],
) -> bytes:
    """Pass stdout to ``sink`` as it arrives until git exits; return the end of stderr."""
    assert proc.stdout is not None  # noqa: S101 - both are PIPE
    assert proc.stderr is not None  # noqa: S101
    deadline = time.monotonic() + timeout
    next_watch = time.monotonic() + WATCH_INTERVAL_S
    errors = b""
    with selectors.DefaultSelector() as ready:
        ready.register(proc.stdout, selectors.EVENT_READ)
        ready.register(proc.stderr, selectors.EVENT_READ)
        while ready.get_map():
            now = time.monotonic()
            if now >= deadline:
                raise subprocess.TimeoutExpired(proc.args, timeout)
            if watch is not None and now >= next_watch:
                watch()
                next_watch = time.monotonic() + WATCH_INTERVAL_S
            until = deadline if watch is None else min(deadline, next_watch)
            for key, _ in ready.select(max(0.0, until - time.monotonic())):
                data = os.read(key.fd, READ_BYTES)
                if not data:
                    ready.unregister(key.fileobj)
                elif key.fileobj is proc.stdout:
                    sink(data)
                else:
                    errors = (errors + data)[-MAX_STDERR_BYTES:]
    proc.wait(timeout=max(0.0, deadline - time.monotonic()))
    return errors


class _Collector:
    def __init__(self, command: str, limit: int) -> None:
        self.command = command
        self.limit = limit
        self.data = bytearray()

    def __call__(self, data: bytes) -> None:
        if len(self.data) + len(data) > self.limit:
            raise GitOutputLimitError(
                f"git {self.command} printed more than {self.limit // (1024 * 1024)} MB"
            )
        self.data += data


def run_git(
    args: Sequence[str],
    *,
    cwd: Path | None,
    timeout: float,
    clone: bool = False,
    check: bool = True,
    watch: Callable[[], None] | None = None,
    sink: Callable[[bytes], None] | None = None,
    max_output: int | None = None,
) -> subprocess.CompletedProcess[bytes]:
    """Run ``git <sandbox flags> <args>`` and return the completed process (bytes output).

    Output over ``max_output`` (:data:`MAX_OUTPUT_BYTES`) raises
    :class:`GitOutputLimitError`. With ``sink``, output is not collected (``stdout`` of the
    result is empty) but passed on as it arrives; if ``sink`` raises, git is killed.

    ``watch`` is called about twice a second while git runs; if it raises, git is killed and
    the exception propagates (used to enforce the clone size limit during the download).

    Raises :class:`GitTimeoutError` on timeout and :class:`GitError` on a missing git binary
    or (with ``check``) on a non-zero exit. Messages have URL userinfo redacted.
    """
    argv = build_argv(args)
    safe_cmd = redact_credentials(" ".join(args[:3]))
    try:
        process = subprocess.Popen(  # noqa: S603 - fixed argv, shell=False, sandboxed config
            argv,
            cwd=cwd,
            env=git_env(clone=clone),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            shell=False,
            start_new_session=True,
        )
    except FileNotFoundError as exc:
        raise GitError("git is not installed or not on PATH") from exc
    collected = _Collector(args[0], MAX_OUTPUT_BYTES if max_output is None else max_output)
    try:
        stderr = _pump(process, timeout, watch, sink or collected)
    except subprocess.TimeoutExpired as exc:
        _kill_group(process)
        log.warning("git %s timed out after %ss", safe_cmd, timeout)
        raise GitTimeoutError(f"git {args[0]} timed out after {int(timeout)} s") from exc
    except BaseException:
        _kill_group(process)
        raise
    finally:
        for pipe in (process.stdout, process.stderr):
            if pipe is not None:
                pipe.close()
    proc = subprocess.CompletedProcess(argv, process.returncode, bytes(collected.data), stderr)
    if check and proc.returncode != 0:
        lines = stderr.decode("utf-8", "replace").strip().splitlines()
        message = redact_credentials(lines[-1]) if lines else f"exit status {proc.returncode}"
        log.info("git %s failed: %s", safe_cmd, message)
        raise GitError(f"git {args[0]} failed: {message}", returncode=proc.returncode)
    return proc
