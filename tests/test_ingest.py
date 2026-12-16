"""SPEC §5.1-§5.3: sources, path safety, discovery, language detection, classification."""

from __future__ import annotations

import os
import shutil
import signal
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from codeatlas.ingest import classify, discovery, safety
from codeatlas.ingest.discovery import Limits, discover
from codeatlas.ingest.languages import detect_language, tier_of
from codeatlas.ingest.safety import (
    UnsafePathError,
    resolve_under_root,
    safe_open_bytes,
    validate_relpath,
)
from codeatlas.ingest.sources import (
    SourceRejectedError,
    is_codespace_url,
    make_repo_id,
    parse_url,
    redact_credentials,
    resolve_local_path,
    strip_userinfo,
)

ALLOW = ("github.com", "gitlab.com")
LIMITS = Limits(max_file_size_bytes=1024 * 1024, max_files=20_000, max_total_text_bytes=10**9)


# -- URLs and sources ------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("url", "normalized", "name", "branch"),
    [
        ("https://github.com/pallets/flask", "https://github.com/pallets/flask", "flask", None),
        ("https://github.com/pallets/flask.git", "https://github.com/pallets/flask", "flask", None),
        ("https://GitHub.com/pallets/flask/", "https://github.com/pallets/flask", "flask", None),
        (
            "https://github.com/pallets/flask/tree/stable",
            "https://github.com/pallets/flask",
            "flask",
            "stable",
        ),
        ("https://gitlab.com/group/sub/proj", "https://gitlab.com/group/sub/proj", "proj", None),
        ("https://gitlab.com/a/b/-/tree/main", "https://gitlab.com/a/b", "b", "main"),
        (
            "https://gitlab.com/group/sub/proj/-/tree/feature/x/-/y",
            "https://gitlab.com/group/sub/proj",
            "proj",
            "feature/x/-/y",
        ),
        ("https://gitlab.com/a/b/-/blob/main/x.py", "https://gitlab.com/a/b", "b", None),
        ("https://github.com/a/b/tree/fix/-/tree", "https://github.com/a/b", "b", "fix/-/tree"),
    ],
)
def test_parse_url_normalizes(url: str, normalized: str, name: str, branch: str | None) -> None:
    src = parse_url(url, ALLOW)
    assert (src.url, src.name, src.branch) == (normalized, name, branch)


@pytest.mark.parametrize(
    ("url", "slug"),
    [
        ("http://github.com/a/b", "unsupported-scheme"),
        ("git@github.com:a/b.git", "unsupported-scheme"),
        ("ssh://git@github.com/a/b", "unsupported-scheme"),
        ("file:///etc", "unsupported-scheme"),
        ("ext::sh -c touch% /tmp/pwned", "unsupported-scheme"),
        ("https://evil.example/a/b", "host-not-allowed"),
        ("https://user:s3cr3t@github.com/a/b", "credentials-in-url"),
        ("https://github.com/a/../b", "invalid-url"),
        ("https://github.com:abc/org/repo", "invalid-url"),
        ("https://github.com:99999/org/repo", "invalid-url"),
    ],
)
def test_parse_url_rejects(url: str, slug: str) -> None:
    with pytest.raises(SourceRejectedError) as exc:
        parse_url(url, ALLOW)
    assert exc.value.slug == slug
    assert "s3cr3t" not in exc.value.detail


@pytest.mark.parametrize(
    "url",
    [
        "https://github.dev/pallets/flask",
        "https://fuzzy-space-abc123.github.dev/",
        "https://fuzzy-space-abc123-8000.app.github.dev/",
        "https://github.com/codespaces/new?repo=1",
    ],
)
def test_codespace_urls_detected_with_routes(url: str) -> None:
    assert is_codespace_url(url)
    with pytest.raises(SourceRejectedError) as exc:
        parse_url(url, ALLOW)
    assert exc.value.slug == "codespace-url"
    titles = [r.title for r in exc.value.routes]
    assert len(titles) == 2  # SPEC D6: underlying repo URL, or run inside the Codespace


def test_plain_github_is_not_codespace() -> None:
    assert not is_codespace_url("https://github.com/pallets/flask")


def test_credentials_are_redacted() -> None:
    assert strip_userinfo("https://u:p@github.com/a/b") == "https://github.com/a/b"
    text = "fatal: unable to access 'https://x:ghp_secret@github.com/a/b/'"
    assert "ghp_secret" not in redact_credentials(text)


def test_local_path_rules(tmp_path: Path) -> None:
    (tmp_path / "file.txt").write_text("x")
    assert resolve_local_path(str(tmp_path)) == Path(os.path.realpath(tmp_path))
    for bad, slug in [
        ("relative/dir", "invalid-path"),
        (str(tmp_path / "missing"), "path-not-found"),
        (str(tmp_path / "file.txt"), "not-a-directory"),
        ("/tmp/\x00evil", "invalid-path"),
        ("~no-such-account-here/repo", "invalid-path"),
    ]:
        with pytest.raises(SourceRejectedError) as exc:
            resolve_local_path(bad)
        assert exc.value.slug == slug


def test_repo_id_is_slug_plus_hash() -> None:
    a = make_repo_id("My Repo!", "https://github.com/a/b", None)
    assert a.startswith("my-repo-")
    assert len(a.rsplit("-", 1)[1]) == 8
    assert a == make_repo_id("My Repo!", "https://github.com/a/b", None)
    assert a != make_repo_id("My Repo!", "https://github.com/a/b", "dev")


# -- path safety -----------------------------------------------------------------------------
@pytest.mark.parametrize(
    "bad", ["", "/etc/passwd", "../x", "a/../../x", "a\\b", "C:/x", "a\x00b", "./..", "a\udcff.py"]
)
def test_validate_relpath_rejects(bad: str) -> None:
    with pytest.raises(UnsafePathError):
        validate_relpath(bad)


def test_validate_relpath_normalizes() -> None:
    assert validate_relpath("./a//b/./c.py") == "a/b/c.py"


def test_symlinks_never_followed_on_read(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("top secret")
    root = tmp_path / "repo"
    root.mkdir()
    (root / "ok.txt").write_text("fine")
    (root / "link.txt").symlink_to(outside / "secret.txt")
    (root / "linkdir").symlink_to(outside, target_is_directory=True)
    real_root = Path(os.path.realpath(root))
    assert safe_open_bytes(real_root, "ok.txt") == b"fine"
    for rel in ("link.txt", "linkdir/secret.txt", "../outside/secret.txt"):
        with pytest.raises(UnsafePathError):
            safe_open_bytes(real_root, rel)
    with pytest.raises(UnsafePathError):
        resolve_under_root(real_root, "linkdir/secret.txt")


# -- discovery -------------------------------------------------------------------------------
def _write(root: Path, rel: str, data: bytes | str) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, str):
        p.write_text(data, "utf-8")
    else:
        p.write_bytes(data)


@pytest.fixture
def messy_repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    files: dict[str, bytes | str] = {
        "app/main.py": "def main():\n    return 1\n",
        "app/big.py": "x = 1\n" * 300_000,
        "app/blob.dat": b"\x00\x01\x02binary",
        "app/gen.py": "# @generated by protoc. DO NOT EDIT.\nx = 1\n",
        "web/app.min.js": "var a=1;" * 10,
        "web/long.js": "x" * 5000 + "\n",
        "package-lock.json": '{"lockfileVersion": 3}\n',
        ".gitignore": "*.log\nignored_dir/\n",
        "debug.log": "noise\n",
        "ignored_dir/x.py": "x = 1\n",
        "node_modules/pkg/index.js": "x\n",
        "vendor/lib.go": "package lib\n",
        ".venv/lib/site.py": "x = 1\n",
        "__pycache__/m.cpython-312.pyc": b"\x00pyc",
        "dist/out.js": "x\n",
        "target/debug/build.rs": "fn main(){}\n",
        "scripts/run": "#!/usr/bin/env python3\nprint('never run')\n",
        "Dockerfile": "FROM scratch\n",
        "Makefile": "all:\n\techo hi\n",
        ".env": "KEY=1\n",
        ".env.example": "KEY=\n",
        "certs/server.pem": "-----BEGIN-----\n",
        "tests/test_main.py": "def test_x():\n    pass\n",
        "src/widget.spec.ts": "it('x', () => {})\n",
        "pyproject.toml": "[project]\nname='x'\n",
        ".github/workflows/ci.yml": "on: push\n",
    }
    for rel, data in files.items():
        _write(root, rel, data)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "passwd").write_text("root:x:0:0\n")
    (root / "evil_link").symlink_to(outside / "passwd")
    (root / "evil_dir").symlink_to(outside, target_is_directory=True)
    (root / "abs_link").symlink_to("/etc/passwd")
    return Path(os.path.realpath(root))


def test_discovery_excludes_and_limits(messy_repo: Path) -> None:
    result = discover(messy_repo, LIMITS)
    found = result.by_path()
    for excluded in (
        "debug.log",
        "ignored_dir/x.py",
        "node_modules/pkg/index.js",
        "vendor/lib.go",
        ".venv/lib/site.py",
        "__pycache__/m.cpython-312.pyc",
        "dist/out.js",
        "target/debug/build.rs",
    ):
        assert excluded not in found, excluded
    assert found["app/main.py"].skip_reason is None
    assert "size limit" in (found["app/big.py"].skip_reason or "")
    assert found["app/blob.dat"].skip_reason == "binary file"
    assert found["app/gen.py"].is_generated
    assert "generated" in (found["app/gen.py"].skip_reason or "")
    assert found["web/app.min.js"].skip_reason == "minified file"
    assert found["web/long.js"].skip_reason == "minified file"  # average line > 300 chars
    lock = found["package-lock.json"]
    assert lock.metadata_only
    assert lock.is_config


def test_discovery_records_symlinks_without_following(messy_repo: Path) -> None:
    result = discover(messy_repo, LIMITS)
    links = {s.path: s.target for s in result.symlinks}
    assert set(links) == {"evil_link", "evil_dir", "abs_link"}
    assert links["abs_link"] == "/etc/passwd"
    paths = set(result.by_path())
    assert not any(p.startswith("evil_dir/") for p in paths)
    assert "passwd" not in {Path(p).name for p in paths}


def test_discovery_classification(messy_repo: Path) -> None:
    found = discover(messy_repo, LIMITS).by_path()
    assert found["scripts/run"].language == "python"  # shebang
    assert found["Dockerfile"].language == "dockerfile"
    assert found["Makefile"].language == "makefile"
    assert found[".env"].is_secret_like
    assert not found[".env.example"].is_secret_like
    assert found[".env.example"].is_config
    assert found["certs/server.pem"].is_secret_like
    assert found["tests/test_main.py"].is_test
    assert found["src/widget.spec.ts"].is_test
    assert found["pyproject.toml"].is_config
    assert found[".github/workflows/ci.yml"].is_config


def test_discovery_file_count_and_total_limits(tmp_path: Path) -> None:
    for i in range(5):
        _write(tmp_path, f"m{i}.py", f"x = {i}\n" * 20)
    found = discover(tmp_path.resolve(), Limits(1024 * 1024, 3, 10**9)).by_path()
    skipped = [f for f in found.values() if f.skip_reason]
    assert len(skipped) == 2
    assert all("count limit" in (f.skip_reason or "") for f in skipped)
    found = discover(tmp_path.resolve(), Limits(1024 * 1024, 100, 250)).by_path()
    assert any("total text limit" in (f.skip_reason or "") for f in found.values())


def test_discovery_rejects_traversal_from_git_listing(tmp_path: Path) -> None:
    _write(tmp_path, "ok.py", "x = 1\n")
    result = discover(tmp_path.resolve(), LIMITS, git_files=["ok.py", "../escape.py", "/etc/x"])
    assert set(result.by_path()) == {"ok.py"}
    assert set(result.rejected) == {"../escape.py", "/etc/x"}


# -- languages -------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("path", "head", "language", "tier"),
    [
        ("a.py", b"", "python", "deep"),
        ("a.pyi", b"", "python", "deep"),
        ("a.ts", b"", "typescript", "deep"),
        ("a.tsx", b"", "typescript", "deep"),
        ("a.js", b"", "javascript", "deep"),
        ("a.mjs", b"", "javascript", "deep"),
        ("a.jsx", b"", "javascript", "deep"),
        ("a.go", b"", "go", "standard"),
        ("A.java", b"", "java", "standard"),
        ("a.kt", b"", "kotlin", "standard"),
        ("a.rs", b"", "rust", "standard"),
        ("a.c", b"", "c", "standard"),
        ("a.h", b"", "c", "standard"),
        ("a.cpp", b"", "cpp", "standard"),
        ("a.hpp", b"", "cpp", "standard"),
        ("a.sql", b"", "sql", "basic"),
        ("README.md", b"", "markdown", "basic"),
        ("bin/tool", b"#!/usr/bin/env node\n", "javascript", "deep"),
        ("bin/tool", b"#!/bin/sh\n", "shell", "basic"),
    ],
)
def test_language_detection(path: str, head: bytes, language: str, tier: str) -> None:
    spec = detect_language(path, head)
    assert spec is not None
    assert (spec.name, spec.tier) == (language, tier)
    assert tier_of(language) == tier


def test_secret_like_patterns() -> None:
    for p in ("id_rsa", "id_rsa.pub", "aws_credentials.json", "secrets.yaml", ".npmrc", "a.p12"):
        assert classify.is_secret_like(p), p
    assert not classify.is_secret_like("secretary.py")


# -- Step 8: reads that cannot be redirected, and bounded discovery ---------------------------
def _swap_at(
    monkeypatch: pytest.MonkeyPatch, nth: int, swap: Callable[[], None]
) -> Callable[[], bool]:
    """Run ``swap`` just before the ``nth`` file or directory is opened."""
    real, count = os.open, 0

    def opened(*args: Any, **kwargs: Any) -> int:
        nonlocal count
        count += 1
        if count == nth:
            swap()
        return real(*args, **kwargs)

    monkeypatch.setattr(safety.os, "open", opened)
    return lambda: count >= nth


def test_a_directory_replaced_during_a_read_cannot_redirect_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F02: exchange the parent directory for a symlink before every single open."""
    base = Path(os.path.realpath(tmp_path))
    outside = base / "outside"
    outside.mkdir()
    (outside / "config.txt").write_text("outside secret")
    nth, reached = 0, True
    while reached:
        nth += 1
        root = base / f"repo{nth}"
        (root / "pkg").mkdir(parents=True)
        (root / "pkg" / "config.txt").write_text("inside")

        def swap(root: Path = root) -> None:
            (root / "pkg").rename(root / "old")
            (root / "pkg").symlink_to(outside, target_is_directory=True)

        with monkeypatch.context() as patch:
            swapped = _swap_at(patch, nth, swap)
            try:
                data = safe_open_bytes(root, "pkg/config.txt")
            except (UnsafePathError, OSError):
                data = None
            reached = swapped()
        assert data in (None, b"inside"), f"open number {nth} was redirected"
    assert nth > 1


def test_a_fifo_does_not_block_a_read(tmp_path: Path) -> None:
    """F02: the type is only known after opening, which must not wait for a writer."""
    root = Path(os.path.realpath(tmp_path))
    os.mkfifo(root / "pipe.py")

    def expired(*_: object) -> None:
        raise AssertionError("opening the FIFO blocked")

    previous = signal.signal(signal.SIGALRM, expired)
    signal.alarm(5)
    try:
        with pytest.raises(UnsafePathError, match="regular file"):
            safe_open_bytes(root, "pipe.py")
        assert discover(root, LIMITS, git_files=["pipe.py"]).files == []
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


def test_discovery_does_not_pass_through_links_inside_the_root(tmp_path: Path) -> None:
    root = Path(os.path.realpath(tmp_path))
    _write(root, "real/m.py", "x = 1\n")
    (root / "alias").symlink_to(root / "real", target_is_directory=True)
    result = discover(root, LIMITS, git_files=["real/m.py", "alias/m.py"])
    assert [f.path for f in result.files] == ["real/m.py"]
    assert result.rejected == ["alias/m.py"]


def test_a_replaced_root_is_noticed(tmp_path: Path) -> None:
    root = Path(os.path.realpath(tmp_path)) / "repo"
    _write(root, "m.py", "x = 1\n")
    with safety.RootReader(root) as reader:
        reader.verify()
        root.rename(root.with_name("moved"))
        shutil.copytree(root.with_name("moved"), root)
        assert reader.read("m.py") == b"x = 1\n"  # still the approved directory
        with pytest.raises(safety.RootChangedError):
            reader.verify()


def test_content_over_a_limit_is_not_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """I08: neither large files nor files after the count limit are read to the end."""
    root = Path(os.path.realpath(tmp_path))
    for name in ("a.py", "b.py", "c.py"):
        _write(root, name, "x = 1\n" * 100_000)  # 600 KB each
    with (root / "huge.py").open("wb") as fh:
        fh.write(b"x = 1\n" * 2000)
        fh.truncate(64 << 20)  # sparse
    read = 0
    real = os.fdopen

    class Counting:
        def __init__(self, fh: Any) -> None:
            self.fh = fh

        def __enter__(self) -> Counting:
            return self

        def __exit__(self, *_: object) -> None:
            self.fh.close()

        def fileno(self) -> int:
            return int(self.fh.fileno())

        def read(self, size: int = -1) -> bytes:
            nonlocal read
            data: bytes = self.fh.read(size)
            read += len(data)
            return data

    monkeypatch.setattr(discovery.os, "fdopen", lambda *a, **k: Counting(real(*a, **k)))
    found = discover(root, Limits(1024 * 1024, 1, 10**9)).by_path()
    assert found["a.py"].skip_reason is None
    assert "file count" in (found["b.py"].skip_reason or "")
    assert "size limit" in (found["huge.py"].skip_reason or "")
    assert (found["huge.py"].size, found["huge.py"].sha256) == (64 << 20, "")
    assert read <= 600_000 + 4 * discovery.HEAD_BYTES


def test_ignore_files_are_read_up_to_a_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = Path(os.path.realpath(tmp_path))
    _write(root, ".gitignore", "first.py\n" + "# padding\n" * 100 + "last.py\n")
    for name in ("first.py", "last.py", "other.py"):
        _write(root, name, "x = 1\n")
    assert {"first.py", "last.py"}.isdisjoint(discover(root, LIMITS).by_path())
    monkeypatch.setattr(discovery, "MAX_IGNORE_BYTES", 200)
    found = discover(root, LIMITS).by_path()
    assert "first.py" not in found
    assert {"last.py", "other.py"} <= set(found)


def test_nested_ignore_rules_override_their_parents(tmp_path: Path) -> None:
    """F10: the deepest rule decides, but nothing comes back from an ignored directory."""
    root = Path(os.path.realpath(tmp_path))
    _write(root, ".gitignore", "*.py\nbuild_out/\n!top.py\n")
    _write(root, "pkg/.gitignore", "!keep.py\nlocal.txt\n")
    _write(root, "pkg/deep/.gitignore", "keep.py\n")
    _write(root, "build_out/.gitignore", "!*\n")
    for rel in (
        "top.py", "other.py", "local.txt", "pkg/keep.py", "pkg/drop.py", "pkg/local.txt",
        "pkg/sub/keep.py", "pkg/deep/keep.py", "build_out/keep.py",
    ):  # fmt: skip
        _write(root, rel, "x = 1\n")
    found = {p for p in discover(root, LIMITS).by_path() if not p.endswith(".gitignore")}
    assert found == {"top.py", "local.txt", "pkg/keep.py", "pkg/sub/keep.py"}
    # git itself agrees.
    from helpers import init_git

    from codeatlas.gitinfo.repo import ls_files

    init_git(root)
    assert {p for p in ls_files(root) if not p.endswith(".gitignore")} == found
