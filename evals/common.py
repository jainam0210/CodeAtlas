"""Shared runner plumbing for the public CodeAtlas CLI and HTTP contract."""

# Every report carries its command, inputs, environment and raw file (see ``write_reports``).

import contextlib
import hashlib
import importlib.metadata
import json
import os
import platform
import queue
import re
import shlex
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import (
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
EDGE_TYPES = ("imports", "calls", "inherits", "implements")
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
#: Downloads that do not change between runs: pinned source archives and embedding models.
CACHE = Path(
    os.environ.get("CODEATLAS_EVAL_CACHE") or Path.home() / ".cache" / "codeatlas-evals"
).expanduser()
EMBEDDING_MODEL = "jinaai/jina-embeddings-v2-base-code"
API_KEYS = ("GEMINI_API_KEY", "GROQ_API_KEY")
MEASURED_PACKAGES = (
    "fastembed",
    "networkx",
    "numpy",
    "onnxruntime",
    "psutil",
    "tree-sitter",
    "tree-sitter-language-pack",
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


def runtime(workdir, *, embeddings=False, keys=()):
    """The CodeAtlas command of this Python environment and an isolated process environment.

    The command next to the running interpreter is used, not the first one on PATH: an
    activated virtual environment of another checkout must not be measured by mistake.
    ``keys`` names the API keys to pass on; all others are withheld.
    """
    executable = shutil.which("codeatlas", path=str(Path(sys.executable).parent))
    if not executable:
        raise RunnerError(
            "CodeAtlas is not installed beside this Python. Run from the project's uv environment."
        )
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in {*API_KEYS, "FORCE_COLOR"} - set(keys) and not k.startswith("CODEATLAS_")
    }
    home = workdir / "codeatlas-home"
    env.update(
        CODEATLAS_HOME=str(home),
        PYTHONUNBUFFERED="1",
        NO_COLOR="1",
        HF_HUB_DISABLE_IMPLICIT_TOKEN="1",  # noqa: S106 - a switch, not a secret
        HF_HUB_DISABLE_TELEMETRY="1",
    )
    if not embeddings:
        env["CODEATLAS_EMBEDDINGS"] = "off"
        return executable, env
    models = CACHE / "models"
    models.mkdir(parents=True, exist_ok=True)
    home.mkdir(parents=True, exist_ok=True)
    if not (home / "models").exists():
        (home / "models").symlink_to(models, target_is_directory=True)
    if model_revision(EMBEDDING_MODEL):
        # Downloaded before: no request to the model host, so the revision cannot change.
        env["HF_HUB_OFFLINE"] = "1"
    return executable, env


def model_revision(model):
    """The commit of a cached embedding model, or None if it is not downloaded yet."""
    directory = CACHE / "models" / f"models--{model.replace('/', '--')}"
    ref = directory / "refs" / "main"
    if not ref.is_file():
        return None
    revision = ref.read_text(encoding="utf-8").strip()
    return revision if any((directory / "snapshots" / revision).rglob("*.onnx")) else None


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


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_digest(root):
    """One hash over the product source, so a result names its code even when uncommitted."""
    digest = hashlib.sha256()
    for path in sorted((root / "codeatlas").rglob("*")):
        relative = path.relative_to(root)
        if path.is_file() and path.suffix in {".py", ".scm", ".sql"}:
            digest.update(f"{relative.as_posix()}\0{sha256(path)}\n".encode())
    return digest.hexdigest()


def checkout_state():
    git = shutil.which("git")
    if not git:
        raise RunnerError("Git is required to record the CodeAtlas checkout commit.")

    def read(*args):
        return subprocess.check_output(  # noqa: S603 - read-only Git in this checkout
            [git, "--no-optional-locks", *GIT_FLAGS, "-C", str(PROJECT), *args],
            text=True,
            timeout=30,
        )

    commit = read("rev-parse", "--verify", "HEAD").strip()
    if not re.fullmatch(r"[0-9a-f]{40,64}", commit):
        raise RunnerError("Could not identify the CodeAtlas Git commit.")
    changed = [
        line[3:] for line in read("status", "--porcelain", "--", "codeatlas").splitlines() if line
    ]
    return commit, changed


def installed_from_checkout():
    dist = importlib.metadata.distribution("codeatlas")
    location = urlsplit(json.loads(dist.read_text("direct_url.json") or "{}").get("url", ""))
    return location.scheme == "file" and Path(url2pathname(location.path)).resolve() == PROJECT


def available_ram():
    meminfo = Path("/proc/meminfo")
    if not meminfo.is_file():
        return None
    match = re.search(r"^MemAvailable:\s+(\d+) kB$", meminfo.read_text(), re.MULTILINE)
    return int(match[1]) * 1024 if match else None


def environment(executable, env):
    """Machine and code under test. Call it before the measurements: it records the load."""
    if not installed_from_checkout():
        raise RunnerError("The installed CodeAtlas is not this checkout. Run `uv sync` in it.")
    commit, changed = checkout_state()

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
        "sqlite": sqlite3.sqlite_version,
        "packages": {name: importlib.metadata.version(name) for name in MEASURED_PACKAGES},
        "load_average_at_start": list(os.getloadavg()),
        "available_ram_bytes_at_start": available_ram(),
        "codeatlas_version": cli(executable, env, "--version").strip(),
        "codeatlas_commit": commit,
        "codeatlas_uncommitted_files": changed,
        "codeatlas_source_sha256": source_digest(PROJECT),
    }


class API:
    def __init__(self, port):
        self.base = f"http://127.0.0.1:{port}"
        self._token = None
        self.opener = build_opener(ProxyHandler({}))

    def authenticate(self, token, timeout):
        self._token = token
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                self.request("/repos", timeout=2)
                return
            except RunnerError:
                time.sleep(0.1)
        raise RunnerError("CodeAtlas did not accept an authenticated loopback request.")

    def request(self, route, *, method="GET", params=None, body=None, timeout=60):
        url = self.base + "/api" + route
        if params:
            url += "?" + urlencode(params, doseq=True)
        data = None if body is None else json.dumps(body).encode("utf-8")
        req = Request(  # noqa: S310 - base is always the runner's own loopback server
            url,
            data=data,
            method=method,
            headers={
                "Accept": "application/json",
                "Content-Type": "application/json",
            },
        )
        if self._token:
            req.add_unredirected_header("Cookie", f"codeatlas_session={self._token}")
        try:
            with self.opener.open(req, timeout=timeout) as response:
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

    def events(self, route, body, *, timeout=600):
        """Yield the JSON events of a POST that answers with a server-sent event stream."""
        req = Request(  # noqa: S310 - base is always the runner's own loopback server
            self.base + "/api" + route,
            data=json.dumps(body).encode("utf-8"),
            method="POST",
            headers={"Accept": "text/event-stream", "Content-Type": "application/json"},
        )
        if self._token:
            req.add_unredirected_header("Cookie", f"codeatlas_session={self._token}")
        try:
            with self.opener.open(req, timeout=timeout) as response:
                for line in response:
                    if line.startswith(b"data:"):
                        yield json.loads(line[5:])
        except HTTPError as exc:
            detail = json.load(exc).get("detail", "")
            raise RunnerError(
                f"CodeAtlas POST {route} returned HTTP {exc.code}: {detail}"
            ) from None
        except (URLError, TimeoutError) as exc:
            raise RunnerError(f"CodeAtlas POST {route} failed: {exc}") from None

    def wait(self, job, *, timeout=1800, interval=0.1, observe=None):
        deadline = time.monotonic() + timeout
        while job["status"] in {"queued", "running"}:
            if time.monotonic() >= deadline:
                raise RunnerError(f"CodeAtlas job {job['id']} timed out after {timeout} seconds.")
            time.sleep(interval)
            job = self.request(f"/jobs/{int(job['id'])}")
            if observe:
                observe(job)
        if job["status"] != "succeeded":
            raise RunnerError(f"CodeAtlas {job['kind']} job {job['id']} ended as {job['status']}.")
        return job

    def import_path(self, source, *, timeout=1800, observe=None):
        accepted = self.request("/repos", method="POST", body={"path": str(source)})
        repo_id = accepted["repo"]["id"]
        if not REPO_ID.fullmatch(repo_id):
            raise RunnerError("CodeAtlas returned an invalid repository id.")
        return repo_id, self.wait(accepted["job"], timeout=timeout, observe=observe)

    def require_embeddings(self, repo_id, job):
        """Fail unless every chunk of the repository has a vector. Returns the chunk count."""
        problems = [e["message"] for e in job["errors"] if e["phase"] == "embed"]
        repo = self.request(f"/repos/{repo_id}")
        capabilities = repo["capabilities"]
        if problems or not capabilities["semantic_search"] or capabilities["semantic_reason"]:
            reason = capabilities["semantic_reason"] or "; ".join(problems)
            raise RunnerError(f"Embeddings of {repo['name']} are missing or incomplete: {reason}")
        return repo["stats"]["embedded_chunks"]


@contextlib.contextmanager
def serve(executable, env, *, timeout=30):
    command = [executable, "serve", "--host", "127.0.0.1", "--port", "0", "--no-browser"]
    urls = queue.Queue()
    stubbed = threading.Event()

    def collect_url(output):
        for line in output:
            if "codeatlas serve is not implemented yet" in line:
                stubbed.set()
            match = TOKEN_URL.search(line)
            if match:
                urls.put((int(match[1]), match[2]))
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
                address = urls.get(timeout=timeout)
            except queue.Empty:
                raise RunnerError(
                    "CodeAtlas serve did not print a session URL before the timeout."
                ) from None
            if address is None:
                if stubbed.is_set():
                    raise RunnerError("CodeAtlas serve is not implemented in this checkout.")
                raise RunnerError(
                    f"CodeAtlas serve exited before startup (exit {process.wait(timeout=2)})."
                )
            port, token = address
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
    archives = CACHE / "archives"
    archives.mkdir(parents=True, exist_ok=True)
    cached = archives / f"{repo.replace('/', '--')}-{commit}.tar.gz"
    if not cached.exists():
        partial = cached.with_suffix(".part")
        url = f"https://codeload.github.com/{repo}/tar.gz/{commit}"
        with urlopen(url, timeout=90) as response, partial.open("wb") as download:
            shutil.copyfileobj(response, download)
        partial.replace(cached)
    with cached.open("rb") as archive:
        extract_snapshot(archive, destination, f"{name}-{commit}")
    return destination


def canonical_name(name, files):
    """One spelling per qualified name: ``::`` and ``.`` separate components alike (SPEC §6.3).

    C and C++ names start with a file path (``include/a.hpp::ns::f``), which stays exact."""
    file, separator, rest = name.partition("::")
    if separator and file in files:
        return f"{file}::{rest.replace('::', '.')}"
    return name.replace("::", ".")


def canonical_edges(edges, files):
    """Edges with canonical symbol names. ``imports`` join files, whose paths stay exact."""
    return [
        edge
        if edge["type"] == "imports"
        else {
            **edge,
            "src": canonical_name(edge["src"], files),
            "dst": canonical_name(edge["dst"], files),
        }
        for edge in edges
    ]


def canonical_label(label):
    files = {s["file"] for s in label["symbols"]}

    def node(identifier):
        kind, _, name = identifier.partition(":")
        return f"{kind}:{canonical_name(name, files)}" if kind == "symbol" else identifier

    relations = {
        kind: [
            {k: v for k, v in edge.items() if k != "type"}
            for edge in canonical_edges([{"type": kind, **e} for e in label[kind]], files)
        ]
        for kind in EDGE_TYPES
        if kind in label
    }
    symbols = [
        {**s, "qualified_name": canonical_name(s["qualified_name"], files)}
        for s in label["symbols"]
    ]
    impact = [
        {
            **case,
            "target": node(case["target"]),
            "direct": [node(n) for n in case["direct"]],
            "transitive": [node(n) for n in case["transitive"]],
        }
        for case in label.get("impact", [])
    ]
    return {**label, **relations, "symbols": symbols, "impact": impact}


def canonical_payload(payload):
    files = {s["path"] for s in payload["symbols"]}
    return {
        **payload,
        "symbols": [
            {**s, "qualified_name": canonical_name(s["qualified_name"], files)}
            for s in payload["symbols"]
        ],
        "edges": canonical_edges(payload["edges"], files),
    }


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


def command(module, *args):
    """The command that reproduces a report, as typed in the repository root."""
    return shlex.join(["uv", "run", "--frozen", "python", "-m", module, *map(str, args)])


def file_inputs(*paths):
    """Input files by repository path, with the hash of their content."""
    return {p.relative_to(PROJECT).as_posix(): sha256(p) for p in paths}


def flatten(values, prefix=""):
    for key, value in values.items():
        label = f"{prefix}{key.replace('_', ' ')}"
        if isinstance(value, dict):
            yield from flatten(value, f"{label} / ")
        else:
            yield label, value


def write_reports(name, data, lines, out=RESULTS):
    """Write ``<name>.json`` and ``<name>.md``. A report without its command, inputs and
    environment is refused: such numbers cannot be traced (REVIEW T07)."""
    missing = [key for key in ("command", "inputs", "environment") if not data.get(key)]
    if missing:
        raise RunnerError(f"The {name} report does not state its {', '.join(missing)}.")
    out.mkdir(parents=True, exist_ok=True)
    raw = out / f"{name}.json"
    summary = out / f"{name}.md"
    data = {"report": name, "raw_output": raw.name, **data}
    lines = [
        *lines,
        "",
        "## Reproduction",
        "",
        "```sh",
        data["command"],
        "```",
        "",
        f"Raw observations and metrics are in [{raw.name}]({raw.name}).",
        "",
        "### Inputs",
        "",
        *(f"- {key}: {value}" for key, value in flatten(data["inputs"])),
        "",
        "### Environment",
        "",
        *(f"- {key}: {value}" for key, value in flatten(data["environment"])),
    ]
    payload = json.dumps(data, indent=2, allow_nan=False) + "\n"
    with tempfile.TemporaryDirectory(prefix=f".{name}-", dir=out) as staging:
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
