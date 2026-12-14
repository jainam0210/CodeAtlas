"""The one function every git call goes through (SPEC §5.2).

``subprocess.run`` with ``shell=False`` and a timeout, a minimal environment, and these
configuration overrides on every invocation, so a repository's own ``.git/config`` can
never run hooks, an fsmonitor, an ssh command or an external diff:

    git -c core.hooksPath=/dev/null -c core.fsmonitor=false -c core.symlinks=false \\
        -c protocol.file.allow=never -c protocol.ext.allow=never \\
        -c submodule.recurse=false -c core.sshCommand=false -c diff.external= ...

``GIT_TERMINAL_PROMPT=0`` and ``GIT_LFS_SKIP_SMUDGE=1`` are always set;
``GIT_CONFIG_NOSYSTEM=1`` only for clones (and fetches into CodeAtlas's own clones).
``GIT_OPTIONAL_LOCKS=0`` stops read commands from opportunistically rewriting the index
of a local repository, which CodeAtlas must never write into.
"""

from __future__ import annotations

import logging
import os
import subprocess
from collections.abc import Sequence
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
)

#: Environment variables passed through to git; everything else is dropped.
_PASSTHROUGH_ENV = ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "SYSTEMROOT", "USERPROFILE")


class GitError(RuntimeError):
    """A git command failed or timed out. The message never contains credentials."""

    def __init__(self, message: str, *, returncode: int | None = None) -> None:
        super().__init__(message)
        self.returncode = returncode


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
    return env


def build_argv(args: Sequence[str]) -> list[str]:
    return ["git", *SANDBOX_FLAGS, *args]


def run_git(
    args: Sequence[str],
    *,
    cwd: Path | None,
    timeout: float,
    clone: bool = False,
    check: bool = True,
) -> subprocess.CompletedProcess[bytes]:
    """Run ``git <sandbox flags> <args>`` and return the completed process (bytes output).

    Raises :class:`GitError` on timeout, on a missing git binary, or (with ``check``) on a
    non-zero exit. Messages have URL userinfo redacted.
    """
    argv = build_argv(args)
    safe_cmd = redact_credentials(" ".join(args[:3]))
    try:
        proc = subprocess.run(  # noqa: S603 - fixed argv, shell=False, sandboxed config
            argv,
            cwd=cwd,
            env=git_env(clone=clone),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=timeout,
            shell=False,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        log.warning("git %s timed out after %ss", safe_cmd, timeout)
        raise GitError(f"git {args[0]} timed out after {int(timeout)} s") from exc
    except FileNotFoundError as exc:
        raise GitError("git is not installed or not on PATH") from exc
    if check and proc.returncode != 0:
        stderr = proc.stderr.decode("utf-8", "replace").strip().splitlines()
        message = redact_credentials(stderr[-1]) if stderr else f"exit status {proc.returncode}"
        log.info("git %s failed: %s", safe_cmd, message)
        raise GitError(f"git {args[0]} failed: {message}", returncode=proc.returncode)
    return proc
