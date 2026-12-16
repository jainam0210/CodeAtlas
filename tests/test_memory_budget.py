"""Indexing memory stays within a budget (DESIGN_DECISIONS "Indexing memory").

A generated repository of about 2,000 files is imported and fully indexed with the real
local embedding model, in a subprocess, as the server's job thread would. A psutil sampler
records the peak RSS of that process and of its parse workers. ``slow``: it downloads the
model on first use (cached in ``~/.cache/codeatlas-test-models``) and embeds every chunk.

Budgets: ``CODEATLAS_TEST_RSS_BUDGET_MB`` (indexing process, default 1536) and
``CODEATLAS_TEST_RSS_TOTAL_BUDGET_MB`` (process plus parse workers, default 2048).
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import textwrap
import threading
import time
from contextlib import suppress
from pathlib import Path

import psutil
import pytest

MIB = 1024 * 1024
MODELS = Path.home() / ".cache" / "codeatlas-test-models"

DRIVER = textwrap.dedent(
    """
    import json, sys
    from pathlib import Path
    from codeatlas.config import AppConfig
    from codeatlas.indexing.jobs import register_repo, run_job
    from codeatlas.store import app_store

    home, root = Path(sys.argv[1]), sys.argv[2]
    config = AppConfig(home=home)
    conn = app_store.open_app(config.app_db)
    repo = register_repo(conn, config, path=root)
    run = app_store.create_run(conn, repo.id, "full")
    report = run_job(config, run.id)
    finished = app_store.get_run(conn, run.id)
    print(json.dumps({
        "status": finished.status,
        "error": finished.error,
        "peak_rss_mb": finished.peak_rss_mb,
        "files": report.files_total if report else 0,
        "embedded": report.embedded if report else 0,
        "embedding_model": report.embedding_model if report else None,
    }))
    """
)


def generate_repo(root: Path) -> int:
    """About 2,000 files: Python packages with re-export cycles, TS barrels, long chunks
    and Markdown. Returns the number of files written."""
    count = 0

    def write(path: str, text: str) -> None:
        nonlocal count
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, "utf-8")
        count += 1

    long_line = "    total = " + " + ".join(f"value_{i} * factor_{i}" for i in range(12)) + "\n"
    for p in range(40):
        pkg = f"app/pkg{p}"
        exports = [f"from .mod{m} import func{m}_0" for m in range(30)]
        write(f"{pkg}/__init__.py", "\n".join(exports) + "\nfrom .mod0 import *\n")
        for m in range(30):
            body = [
                f"from . import func{(m + 1) % 30}_0",
                f"from app.pkg{(p + 1) % 40} import func{m}_0 as other",
                "",
                "",
                f"class Model{m}:",
                "    def save(self, value):",
                "        return other(value)",
                "",
                "    def load(self):",
                "        return self.save(1)",
                "",
            ]
            body += [
                "",
                f"def func{m}_0(value):",
                f'    """Function of module {m} in package {p}."""',
                f"    return func{(m + 1) % 30}_0(value) + Model{m}().load()",
                "",
            ]
            if m % 10 == 0:  # a long function: one chunk far above the token cap
                body += ["", "def long_function(value):"] + [long_line] * 110 + ["    return total"]
            write(f"{pkg}/mod{m}.py", "\n".join(body) + "\n")
    for d in range(30):
        base = f"web/feature{d}"
        write(f"{base}/index.ts", "\n".join(f"export * from './part{i}';" for i in range(20)))
        for i in range(20):
            write(
                f"{base}/part{i}.ts",
                f"import {{ helper{(i + 1) % 20} }} from './index';\n"
                f"export function helper{i}(x: number): number {{\n"
                f"  return x > 0 ? helper{(i + 1) % 20}(x - 1) : {i};\n}}\n"
                f"export class Widget{i} {{\n  render(): number {{ return helper{i}(3); }}\n}}\n",
            )
    for n in range(2000 - count):
        write(f"docs/page{n}.md", f"# Page {n}\n\n" + "Some prose about the system. " * 40)
    return count


class TreeSampler:
    """Peak RSS of a process and of its children, sampled every 50 ms until it ends.

    ``samples`` counts the readings, ``with_children`` those that saw a child process. Any
    failure but the normal end of the process is kept in ``error``: a sampler that stopped
    early has measured nothing that a budget could be compared with.
    """

    def __init__(self, proc: subprocess.Popen[str]) -> None:
        self.proc = psutil.Process(proc.pid)
        self.main = 0
        self.total = 0
        self.samples = 0
        self.with_children = 0
        self.error: BaseException | None = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _sample(self) -> None:
        main = self.proc.memory_info().rss
        if main == 0:  # a zombie: it has ended and waits to be reaped
            raise psutil.NoSuchProcess(self.proc.pid)
        children = [0]
        for child in self.proc.children(recursive=True):
            with suppress(psutil.NoSuchProcess):  # it ended since it was listed
                children.append(child.memory_info().rss)
        self.main = max(self.main, main)
        self.total = max(self.total, main + sum(children))
        self.samples += 1
        self.with_children += len(children) > 1

    def _loop(self) -> None:
        try:
            while not self._stop.wait(0.05):
                self._sample()
        except psutil.NoSuchProcess:
            return  # the end of the job; check() notices if it came too early
        except BaseException as exc:
            self.error = exc

    def stop(self) -> None:
        self._stop.set()
        self._thread.join()

    def check(self) -> None:
        """Fail unless the peaks come from a working sampler."""
        if self.error is not None:
            raise AssertionError("memory could not be sampled") from self.error
        assert self.samples > 0, "no memory sample was taken"
        assert self.with_children > 0, "the parse workers were never sampled"
        assert 0 < self.main <= self.total


def run_sampled(args: list[str], env: dict[str, str], timeout: float) -> tuple[str, TreeSampler]:
    """Run ``args`` to the end and return its output and memory peaks. The process and all it
    started are gone afterwards, whatever happens."""
    proc = subprocess.Popen(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
        start_new_session=True,  # its own process group, which is killed below
    )
    sampler: TreeSampler | None = None
    try:
        sampler = TreeSampler(proc)
        out, err = proc.communicate(timeout=timeout)
    finally:
        if sampler is not None:
            sampler.stop()
        with suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGKILL)
        proc.communicate()
    assert proc.returncode == 0, err[-2000:]
    sampler.check()
    return out, sampler


PARENT = textwrap.dedent(
    """
    import subprocess, sys
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    print(child.pid, flush=True)
    import time
    time.sleep(float(sys.argv[1]))
    child.kill()
    """
)


def _ended(pid: int) -> bool:
    try:
        return psutil.Process(pid).status() == psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return True


def test_the_sampler_measures_the_whole_tree() -> None:
    out, sampler = run_sampled([sys.executable, "-c", PARENT, "0.8"], dict(os.environ), 30)
    assert sampler.samples >= 3
    assert sampler.total > sampler.main > 0
    assert _ended(int(out))


def test_a_sampler_that_fails_fails_the_test(monkeypatch: pytest.MonkeyPatch) -> None:
    """docs/REVIEW.md T05: the peaks stay zero then, which every upper bound accepts."""

    def denied(self: psutil.Process) -> None:
        raise psutil.AccessDenied(self.pid)

    monkeypatch.setattr(psutil.Process, "memory_info", denied)
    with pytest.raises(AssertionError, match="could not be sampled"):
        run_sampled([sys.executable, "-c", PARENT, "0.3"], dict(os.environ), 30)


def test_a_job_that_takes_too_long_is_stopped_with_its_children(tmp_path: Path) -> None:
    script = PARENT.replace(
        "print(child.pid, flush=True)", "open(sys.argv[2], 'w').write(str(child.pid))"
    )
    pid_file = tmp_path / "pid"
    with pytest.raises(subprocess.TimeoutExpired):
        run_sampled([sys.executable, "-c", script, "60", str(pid_file)], dict(os.environ), 2)
    child = int(pid_file.read_text())
    for _ in range(100):
        if _ended(child):
            break
        time.sleep(0.02)
    assert _ended(child)


@pytest.mark.slow
def test_indexing_a_2000_file_repo_stays_within_the_rss_budget(tmp_path: Path) -> None:
    budget_mb = float(os.environ.get("CODEATLAS_TEST_RSS_BUDGET_MB", "1536"))
    total_budget_mb = float(os.environ.get("CODEATLAS_TEST_RSS_TOTAL_BUDGET_MB", "2048"))
    root = tmp_path / "repo"
    assert generate_repo(root) == 2000
    home = tmp_path / "home"
    home.mkdir()
    MODELS.mkdir(parents=True, exist_ok=True)
    (home / "models").symlink_to(MODELS, target_is_directory=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith("CODEATLAS_")}
    out, sampler = run_sampled([sys.executable, "-c", DRIVER, str(home), str(root)], env, 1800)
    result = json.loads(out.strip().splitlines()[-1])
    main_mb, total_mb = sampler.main / MIB, sampler.total / MIB
    print(
        f"files={result['files']} embedded={result['embedded']} model={result['embedding_model']}"
        f" peak_rss_mb={result['peak_rss_mb']} sampled_main_mb={main_mb:.0f}"
        f" sampled_total_mb={total_mb:.0f} samples={sampler.samples}"
    )
    assert result["status"] == "succeeded", result["error"]
    assert result["files"] == 2000
    assert result["embedded"] > 2000  # the embed phase really ran
    assert result["peak_rss_mb"] <= budget_mb
    assert main_mb <= budget_mb
    assert total_mb <= total_budget_mb
