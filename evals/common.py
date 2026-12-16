"""Shared runner plumbing for the public CodeAtlas CLI and HTTP contract."""

import contextlib
import importlib.metadata
import json
import os
import platform
import queue
import re
import shutil
import socket
import subprocess
import tarfile
import tempfile
import threading
import time
from datetime import UTC, datetime
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import (
    HTTPCookieProcessor,
    ProxyHandler,
    Request,
    build_opener,
    url2pathname,
    urlopen,
)

PROJECT = Path(__file__).resolve().parents[1]
RESULTS = PROJECT / "benchmarks" / "results"
FIXTURES = PROJECT / "evals" / "fixtures"
RETRIEVAL = PROJECT / "evals" / "retrieval"
GIT_FLAGS = (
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
REPO_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,79}")
TOKEN_URL = re.compile(r"http://127\.0\.0\.1:(\d+)/\?token=([A-Za-z0-9_-]+)")


class RunnerError(RuntimeError):
    """A missing prerequisite or failed CodeAtlas operation."""


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def fixture_labels():
    paths = sorted(FIXTURES.glob("*/expected.json"))
    if not paths:
        raise RunnerError(f"No fixture labels under {FIXTURES}")
    return [read_json(path) for path in paths]


def fixture_source(label, workdir):
    source = FIXTURES / label["language"]
    return shutil.copytree(
        source,
        workdir / source.name,
        ignore=shutil.ignore_patterns("expected.json", "__pycache__"),
    )


def runtime(workdir):
    executable = shutil.which("codeatlas")
    if not executable:
        raise RunnerError(
            "CodeAtlas is unavailable on PATH. Run from the project's uv environment."
        )
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in {"GEMINI_API_KEY", "GROQ_API_KEY", "FORCE_COLOR"}
        and not k.startswith("CODEATLAS_")
    }
    env.update(
        CODEATLAS_HOME=str(workdir / "codeatlas-home"),
        PYTHONUNBUFFERED="1",
        NO_COLOR="1",
    )
    return executable, env


def cli(executable, env, *args, timeout=60):
    command = [executable, *args]
    completed = subprocess.run(  # noqa: S603 - resolved CodeAtlas executable and fixed arguments
        command,
        env=env,
        text=True,
        capture_output=True,
        timeout=timeout,
        check=False,
    )
    if completed.returncode:
        message = (completed.stderr + completed.stdout).strip()
        raise RunnerError(f"CodeAtlas {args[0]} exited {completed.returncode}\n{message}")
    return completed.stdout


def normalized(executable, env, repo_id):
    data = json.loads(
        cli(executable, env, "export", repo_id, "--kind", "normalized", "--format", "json")
    )
    if data["kind"] != "normalized" or data["schema_version"] != 1 or data["repo_id"] != repo_id:
        raise RunnerError("CodeAtlas returned an unexpected normalized export envelope.")
    return data["payload"]


def environment(executable, env):
    dist = importlib.metadata.distribution("codeatlas")
    direct_url = json.loads(dist.read_text("direct_url.json") or "{}")
    commit = direct_url.get("vcs_info", {}).get("commit_id")
    if not commit:
        location = urlsplit(direct_url.get("url", ""))
        if location.scheme != "file" or location.netloc not in {"", "localhost"}:
            raise RunnerError(
                "CodeAtlas commit is unknown. Install CodeAtlas from its Git checkout."
            )
        checkout = Path(url2pathname(location.path))
        git = shutil.which("git")
        if not git:
            raise RunnerError("Git is required to record the CodeAtlas checkout commit.")
        commit = subprocess.check_output(  # noqa: S603 - read-only Git in the installed checkout
            [git, *GIT_FLAGS, "-C", str(checkout), "rev-parse", "--verify", "HEAD"],
            text=True,
            timeout=10,
        ).strip()
    if not re.fullmatch(r"[0-9a-f]{40,64}", commit):
        raise RunnerError("Could not identify the CodeAtlas Git commit.")

    cpu = platform.processor() or platform.machine()
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.is_file():
        match = re.search(r"^model name\s*:\s*(.+)$", cpuinfo.read_text(), re.MULTILINE)
        if match:
            cpu = match[1]
    try:
        ram_bytes = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
    except (AttributeError, ValueError, OSError):
        # Portable fallback when the platform does not expose memory via sysconf.
        try:
            import psutil
        except ImportError as exc:
            raise RunnerError("Install psutil to report RAM on this platform.") from exc
        ram_bytes = psutil.virtual_memory().total
    return {
        "recorded_at": datetime.now(UTC).isoformat(),
        "cpu": cpu,
        "logical_cpus": os.cpu_count(),
        "ram_bytes": ram_bytes,
        "os": platform.platform(),
        "python": platform.python_version(),
        "codeatlas_commit": commit,
        "codeatlas_version": cli(executable, env, "--version").strip(),
    }


class API:
    def __init__(self, port):
        self.base = f"http://127.0.0.1:{port}"
        self.cookies = CookieJar()
        self.opener = build_opener(ProxyHandler({}), HTTPCookieProcessor(self.cookies))

    def authenticate(self, token, timeout):
        # Connecting can race with the server printing the URL before it starts listening.
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                with self.opener.open(f"{self.base}/?{urlencode({'token': token})}", timeout=2):
                    pass
            except (URLError, TimeoutError):
                if not self.cookies:
                    time.sleep(0.1)
                    continue
            if any(cookie.name == "codeatlas_session" for cookie in self.cookies):
                self.request("/repos")
                return
            raise RunnerError("CodeAtlas did not issue its session cookie.")
        raise RunnerError("CodeAtlas did not accept loopback connections before the timeout.")

    def request(self, route, *, method="GET", params=None, body=None):
        url = self.base + "/api" + route
        if params:
            url += "?" + urlencode(params, doseq=True)
        data = None if body is None else json.dumps(body).encode("utf-8")
        req = Request(  # noqa: S310 - base is always the runner's own loopback server
            url,
            data=data,
            method=method,
            headers={"Accept": "application/json", "Content-Type": "application/json"},
        )
        try:
            with self.opener.open(req, timeout=60) as response:
                return json.load(response)
        except HTTPError as exc:
            if exc.code == 501:
                raise RunnerError(
                    f"CodeAtlas {method} {route} returned HTTP 501 (not implemented)."
                ) from None
            raise RunnerError(f"CodeAtlas {method} {route} returned HTTP {exc.code}.") from None
        except (URLError, TimeoutError) as exc:
            reason = exc.reason if isinstance(exc, URLError) else exc
            raise RunnerError(
                f"CodeAtlas {method} {route} could not be reached: {reason}"
            ) from None

    def wait(self, job, *, timeout=1800, interval=0.1):
        deadline = time.monotonic() + timeout
        while job["status"] in {"queued", "running"}:
            if time.monotonic() >= deadline:
                raise RunnerError(f"CodeAtlas job {job['id']} timed out after {timeout} seconds.")
            time.sleep(interval)
            job = self.request(f"/jobs/{int(job['id'])}")
        if job["status"] != "succeeded":
            raise RunnerError(f"CodeAtlas {job['kind']} job {job['id']} ended as {job['status']}.")
        return job

    def import_path(self, source):
        accepted = self.request("/repos", method="POST", body={"path": str(source)})
        repo_id = accepted["repo"]["id"]
        if not REPO_ID.fullmatch(repo_id):
            raise RunnerError("CodeAtlas returned an invalid repository id.")
        return repo_id, self.wait(accepted["job"])


@contextlib.contextmanager
def serve(executable, env, *, timeout=30):
    try:
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
    except OSError as exc:
        raise RunnerError(f"Could not allocate a loopback port for CodeAtlas: {exc}") from exc
    command = [executable, "serve", "--host", "127.0.0.1", "--port", str(port), "--no-browser"]
    urls = queue.Queue()
    stubbed = threading.Event()

    def collect_url(output):
        for line in output:
            if "codeatlas serve is not implemented yet" in line:
                stubbed.set()
            match = TOKEN_URL.search(line)
            if match and int(match[1]) == port:
                urls.put(match[2])
        urls.put(None)

    with subprocess.Popen(  # noqa: S603 - resolved CodeAtlas executable and fixed arguments
        command,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    ) as process:
        reader = threading.Thread(target=collect_url, args=(process.stdout,), daemon=True)
        reader.start()
        try:
            try:
                token = urls.get(timeout=timeout)
            except queue.Empty:
                raise RunnerError(
                    "CodeAtlas serve did not print a session URL before the timeout."
                ) from None
            if token is None:
                if stubbed.is_set():
                    raise RunnerError("CodeAtlas serve is not implemented in this checkout.")
                raise RunnerError(
                    f"CodeAtlas serve exited before startup (exit {process.wait(timeout=2)})."
                )
            api = API(port)
            api.authenticate(token, timeout)
            yield api, process.pid
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
            reader.join(timeout=2)


def extract_snapshot(archive, destination, prefix):
    """Extract regular files from a commit archive without following any links."""
    count = 0
    with tarfile.open(fileobj=archive, mode="r:gz") as source:
        for member in source:
            # The top-level directory encodes the repository name and full commit.
            top, _, path = member.name.partition("/")
            if top != prefix:
                raise RunnerError(f"Source archive does not match the expected root {prefix}.")
            if not member.isfile():
                continue
            parts = path.split("/")
            if any(part in {"", ".", ".."} or "\\" in part for part in parts):
                raise RunnerError("Invalid path in pinned source archive.")
            if any(part.casefold() == ".git" for part in parts):
                raise RunnerError("Unexpected Git metadata in pinned source archive.")
            target = destination.joinpath(*parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with source.extractfile(member) as contents, target.open("xb") as output:
                shutil.copyfileobj(contents, output)
            count += 1
    if not count:
        raise RunnerError("The pinned source archive contains no regular files.")


def snapshot(pin, workdir):
    repo = pin["repo"]
    commit = pin["commit"]
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo) or not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise RunnerError("Invalid repository or commit in repos.lock.json.")
    name = repo.split("/")[1]
    destination = workdir / name
    destination.mkdir()
    with tempfile.TemporaryFile() as archive:
        with urlopen(f"https://codeload.github.com/{repo}/tar.gz/{commit}", timeout=90) as response:
            shutil.copyfileobj(response, archive)
        archive.seek(0)
        extract_snapshot(archive, destination, f"{name}-{commit}")
    return destination


def prf(tp, fp, fn):
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    f1 = 2 * tp / (2 * tp + fp + fn) if tp + fp + fn else None
    return {"tp": tp, "fp": fp, "fn": fn, "precision": precision, "recall": recall, "f1": f1}


def diff_sets(expected, actual):
    extra = sorted(actual - expected)
    missing = sorted(expected - actual)
    metrics = prf(len(actual & expected), len(extra), len(missing))
    return {**metrics, "false_positives": extra, "false_negatives": missing}


def stat(value):
    return "—" if value is None else f"{value:.3f}"


def write_reports(name, data, lines):
    RESULTS.mkdir(parents=True, exist_ok=True)
    raw = RESULTS / f"{name}.json"
    summary = RESULTS / f"{name}.md"
    env = data["environment"]
    lines.extend(["", "## Environment", ""])
    lines.extend(f"- {key.replace('_', ' ')} — {value}" for key, value in env.items())
    lines.extend(["", f"Raw observations and metrics are in [{raw.name}]({raw.name})."])
    payload = json.dumps(data, indent=2, allow_nan=False) + "\n"
    with tempfile.TemporaryDirectory(prefix=f".{name}-", dir=RESULTS) as staging:
        pending_json = Path(staging) / raw.name
        pending_md = Path(staging) / summary.name
        pending_json.write_text(payload, encoding="utf-8")
        pending_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
        pending_json.replace(raw)
        pending_md.replace(summary)
    print(f"Wrote {raw} and {summary}")


def entrypoint(main):
    try:
        main()
    except (
        RunnerError,
        ValueError,
        OSError,
        KeyError,
        TypeError,
        subprocess.SubprocessError,
    ) as exc:
        raise SystemExit(f"Evaluation failed: {exc}") from None
