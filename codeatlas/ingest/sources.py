"""Import sources (SPEC §5.1, D5, D6): https URL validation and normalization, Codespace
URL detection, local path resolution, and repository ids."""

from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote, urlsplit, urlunsplit

from codeatlas.config import REPO_ID_PATTERN

_REPO_ID_RE = re.compile(REPO_ID_PATTERN)
_SAFE_SEGMENT = re.compile(r"^[A-Za-z0-9._~-]+$")
_BRANCH_RE = re.compile(r"^(?!-)(?!.*\.\.)(?!.*//)[A-Za-z0-9._/-]{1,255}(?<!/)(?<!\.lock)$")
_CODESPACE_HOST_SUFFIXES = (".github.dev", ".app.github.dev")
_CODESPACE_HOSTS = frozenset({"github.dev"})


@dataclass(frozen=True, slots=True)
class Route:
    """A supported alternative to an unsupported source (mirrors ``CodespaceRoute``)."""

    title: str
    description: str
    example: str | None = None


@dataclass
class SourceRejectedError(Exception):
    """The source cannot be imported; ``detail`` is safe to show to the user."""

    detail: str
    slug: str = "invalid-source"
    routes: list[Route] = field(default_factory=list)

    def __str__(self) -> str:
        return self.detail


CODESPACE_ROUTES = [
    Route(
        title="Import the underlying repository",
        description=(
            "A Codespace URL points at a running cloud editor, not at a Git repository. "
            "Import the repository the Codespace was created from, and pick the same branch."
        ),
        example="https://github.com/<owner>/<repo>/tree/<branch>",
    ),
    Route(
        title="Run CodeAtlas inside the Codespace",
        description=(
            "Install and run CodeAtlas in the Codespace terminal, then import the workspace "
            "as a local path. Forward the CodeAtlas port to open the UI."
        ),
        example="codeatlas import /workspaces/<repo>",
    ),
]


@dataclass(frozen=True, slots=True)
class UrlSource:
    url: str  # normalized https URL without userinfo, query, fragment or .git suffix
    host: str
    name: str  # repository name (last path segment)
    branch: str | None


def strip_userinfo(url: str) -> str:
    """Remove ``user:password@`` from a URL so it can be logged or stored (SPEC §5.2)."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return "<invalid url>"
    if parts.username is None and parts.password is None:
        return url
    netloc = parts.hostname or ""
    if parts.port:
        netloc = f"{netloc}:{parts.port}"
    return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))


_USERINFO_IN_TEXT = re.compile(r"([A-Za-z][A-Za-z0-9+.-]*://)[^/@\s]+@")


def redact_credentials(text: str) -> str:
    """Remove ``user:password@`` from every URL embedded in free text (logs, errors)."""
    return _USERINFO_IN_TEXT.sub(r"\1", text)


def is_codespace_url(url: str) -> bool:
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return False
    host = (parts.hostname or "").lower()
    if host in _CODESPACE_HOSTS or host.endswith(_CODESPACE_HOST_SUFFIXES):
        return True
    return host == "github.com" and parts.path.lower().startswith("/codespaces")


def validate_branch(branch: str) -> str:
    if not _BRANCH_RE.match(branch):
        raise SourceRejectedError("The branch name is not valid.", slug="invalid-branch")
    return branch


def parse_url(url: str, allowlist: tuple[str, ...] | list[str]) -> UrlSource:
    """Validate an import URL and normalize it.

    Only ``https://`` on an allowlisted host. ``.git`` is stripped; ``/tree/<branch>``
    selects the branch. Credentials embedded in the URL are refused rather than stored
    (D5: CodeAtlas never stores tokens; use a credential helper).
    """
    raw = url.strip()
    if is_codespace_url(raw):
        raise SourceRejectedError(
            "Codespace URLs cannot be imported: they point at a cloud editor, "
            "not a Git repository. Use one of the supported routes instead.",
            slug="codespace-url",
            routes=list(CODESPACE_ROUTES),
        )
    lowered = raw.lower()
    if lowered.startswith(("file:", "ssh:", "git:", "ext::", "git@")) or "::" in raw.split("/")[0]:
        raise SourceRejectedError(
            "Only https:// URLs can be imported. For a repository on this machine, "
            "import its local path instead.",
            slug="unsupported-scheme",
        )
    try:
        parts = urlsplit(raw)
    except ValueError as exc:
        raise SourceRejectedError("The URL could not be parsed.", slug="invalid-url") from exc
    if parts.scheme != "https":
        raise SourceRejectedError("Only https:// URLs can be imported.", slug="unsupported-scheme")
    if parts.username is not None or parts.password is not None:
        raise SourceRejectedError(
            "URLs with embedded credentials are refused. CodeAtlas never stores tokens; "
            "for private repositories configure a Git credential helper or import a local "
            "clone.",
            slug="credentials-in-url",
        )
    host = (parts.hostname or "").lower()
    allowed = {h.lower() for h in allowlist}
    if host not in allowed:
        raise SourceRejectedError(
            f"The host {host or '(none)'} is not on the import allowlist "
            f"({', '.join(sorted(allowed))}). An administrator can change the allowlist in "
            "settings.",
            slug="host-not-allowed",
        )
    try:
        port = parts.port
    except ValueError as exc:
        raise SourceRejectedError("The URL's port is not valid.", slug="invalid-url") from exc
    if port not in (None, 443):
        raise SourceRejectedError("Custom ports are not supported.", slug="invalid-url")
    segments = [unquote(s) for s in parts.path.split("/") if s]
    branch: str | None = None
    # GitLab: /<group>/<subgroups>/<repo>/-/tree/<branch>; elsewhere /<owner>/<repo>/tree/...
    # A "-" after "tree" belongs to the branch name.
    marker = next((i for i, s in enumerate(segments) if i >= 2 and s in ("-", "tree")), None)
    if marker is not None:
        rest = segments[marker:]
        segments = segments[:marker]
        if rest[0] == "-":
            rest = rest[1:]
        if len(rest) >= 2 and rest[0] == "tree":
            branch = "/".join(rest[1:])
    if len(segments) < 2:
        raise SourceRejectedError(
            "The URL must name a repository, e.g. https://github.com/<owner>/<repo>.",
            slug="invalid-url",
        )
    if host in ("github.com", "bitbucket.org"):
        segments = segments[:2]
    if segments[-1].endswith(".git"):
        segments[-1] = segments[-1][: -len(".git")]
    if not all(_SAFE_SEGMENT.match(s) and s not in (".", "..") for s in segments):
        raise SourceRejectedError("The repository path contains invalid characters.", "invalid-url")
    if branch is not None:
        validate_branch(branch)
    normalized = urlunsplit(("https", host, "/" + "/".join(segments), "", ""))
    return UrlSource(url=normalized, host=host, name=segments[-1], branch=branch)


def resolve_local_path(path: str) -> Path:
    """SPEC §5.1: the path must exist and be a directory; it is resolved with realpath."""
    if not path or "\x00" in path:
        raise SourceRejectedError("The path is empty or invalid.", slug="invalid-path")
    try:
        expanded = Path(path).expanduser()
    except RuntimeError as exc:
        raise SourceRejectedError(
            "The home directory in the path could not be found.", slug="invalid-path"
        ) from exc
    if not expanded.is_absolute():
        raise SourceRejectedError("Provide an absolute directory path.", slug="invalid-path")
    real = Path(os.path.realpath(expanded))
    if not real.exists():
        raise SourceRejectedError("The directory does not exist.", slug="path-not-found")
    if not real.is_dir():
        raise SourceRejectedError("The path is not a directory.", slug="not-a-directory")
    if not os.access(real, os.R_OK | os.X_OK):
        raise SourceRejectedError("The directory is not readable.", slug="path-not-readable")
    return real


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug[:70].strip("-") or "repo"


def make_repo_id(name: str, source: str, branch: str | None) -> str:
    """``<slug(name)>-<8 hex of sha256(normalized source + branch)>`` (Phase 0 decision)."""
    digest = hashlib.sha256(f"{source}\n{branch or ''}".encode()).hexdigest()[:8]
    repo_id = f"{slugify(name)}-{digest}"
    if not _REPO_ID_RE.fullmatch(repo_id):  # pragma: no cover - slugify guarantees it
        raise ValueError(f"generated an invalid repo id: {repo_id!r}")
    return repo_id
