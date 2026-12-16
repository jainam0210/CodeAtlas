# Dependency data: httpx

- Commit: `26d48e0634e6ee9cdc0533996db289ce4b430177`
- Generated: 2026-12-16T17:56:34.280088Z by CodeAtlas 0.1.0
- Static analysis shows structure, not runtime behaviour.

## File dependency graph (top 30 files by PageRank)

Solid arrows are confirmed imports, dotted arrows inferred ones.

```mermaid
graph LR
  n0["httpx/_models.py"]
  n1["httpx/_types.py"]
  n2["httpx/_urls.py"]
  n3["httpx/_exceptions.py"]
  n4["httpx/__init__.py"]
  n5["httpx/_utils.py"]
  n6["httpx/_config.py"]
  n7["httpx/_auth.py"]
  n8["httpx/_urlparse.py"]
  n9["httpx/_status_codes.py"]
  n10["httpx/_content.py"]
  n11["httpx/_multipart.py"]
  n12["httpx/_decoders.py"]
  n13["httpx/_client.py"]
  n14["httpx/_transports/base.py"]
  n15["httpx/__version__.py"]
  n16["httpx/_api.py"]
  n17["httpx/_main.py"]
  n18["httpx/_transports/__init__.py"]
  n19["httpx/_transports/default.py"]
  n20["httpx/_transports/asgi.py"]
  n21["httpx/_transports/mock.py"]
  n22["httpx/_transports/wsgi.py"]
  n23["tests/common.py"]
  n24["tests/concurrency.py"]
  n25[".github/CONTRIBUTING.md"]
  n26[".github/FUNDING.yml"]
  n27[".github/ISSUE_TEMPLATE/1-issue.md"]
  n28[".github/ISSUE_TEMPLATE/config.yml"]
  n29[".github/PULL_REQUEST_TEMPLATE.md"]
  n4 --> n15
  n4 --> n16
  n4 --> n7
  n4 --> n13
  n4 --> n6
  n4 --> n10
  n4 --> n3
  n4 --> n17
  n4 --> n0
  n4 --> n9
  n4 --> n18
  n4 --> n1
  n4 --> n2
  n16 --> n13
  n16 --> n6
  n16 --> n0
  n16 --> n1
  n16 --> n2
  n7 --> n3
  n7 --> n0
  n7 --> n5
  n13 --> n15
  n13 --> n7
  n13 --> n6
  n13 --> n12
  n13 --> n3
  n13 --> n0
  n13 --> n9
  n13 --> n14
  n13 --> n19
  n13 --> n1
  n13 --> n2
  n13 --> n5
  n6 --> n0
  n6 --> n1
  n6 --> n2
  n10 --> n3
  n10 --> n11
  n10 --> n1
  n10 --> n5
  n12 --> n3
  n3 --> n0
  n17 --> n13
  n17 --> n3
  n17 --> n0
  n17 --> n9
  n0 --> n10
  n0 --> n12
  n0 --> n3
  n0 --> n11
  n0 --> n9
  n0 --> n1
  n0 --> n2
  n0 --> n5
  n11 --> n1
  n11 --> n5
  n18 --> n20
  n18 --> n14
  n18 --> n19
  n18 --> n21
  n18 --> n22
  n20 --> n0
  n20 --> n14
  n20 --> n1
  n14 --> n0
  n19 --> n4
  n19 --> n6
  n19 --> n3
  n19 --> n0
  n19 --> n14
  n19 --> n1
  n19 --> n2
  n21 --> n0
  n21 --> n14
  n22 --> n0
  n22 --> n14
  n22 --> n1
  n1 --> n7
  n1 --> n6
  n1 --> n0
  n1 --> n2
  n8 --> n3
  n2 --> n1
  n2 --> n8
  n2 --> n5
  n5 --> n1
  n5 --> n2
```

## All files

| File | Imports | Imported by | PageRank |
|---|---|---|---|
| `.github/CONTRIBUTING.md` | 0 | 0 | 0.0027 |
| `.github/FUNDING.yml` | 0 | 0 | 0.0027 |
| `.github/ISSUE_TEMPLATE/1-issue.md` | 0 | 0 | 0.0027 |
| `.github/ISSUE_TEMPLATE/config.yml` | 0 | 0 | 0.0027 |
| `.github/PULL_REQUEST_TEMPLATE.md` | 0 | 0 | 0.0027 |
| `.github/dependabot.yml` | 0 | 0 | 0.0027 |
| `.github/workflows/publish.yml` | 0 | 0 | 0.0027 |
| `.github/workflows/test-suite.yml` | 0 | 0 | 0.0027 |
| `.gitignore` | 0 | 0 | 0.0027 |
| `CHANGELOG.md` | 0 | 0 | 0.0027 |
| `LICENSE.md` | 0 | 0 | 0.0027 |
| `README.md` | 0 | 0 | 0.0027 |
| `docs/CNAME` | 0 | 0 | 0.0027 |
| `docs/advanced/authentication.md` | 0 | 0 | 0.0027 |
| `docs/advanced/clients.md` | 0 | 0 | 0.0027 |
| `docs/advanced/event-hooks.md` | 0 | 0 | 0.0027 |
| `docs/advanced/extensions.md` | 0 | 0 | 0.0027 |
| `docs/advanced/proxies.md` | 0 | 0 | 0.0027 |
| `docs/advanced/resource-limits.md` | 0 | 0 | 0.0027 |
| `docs/advanced/ssl.md` | 0 | 0 | 0.0027 |
| `docs/advanced/text-encodings.md` | 0 | 0 | 0.0027 |
| `docs/advanced/timeouts.md` | 0 | 0 | 0.0027 |
| `docs/advanced/transports.md` | 0 | 0 | 0.0027 |
| `docs/api.md` | 0 | 0 | 0.0027 |
| `docs/async.md` | 0 | 0 | 0.0027 |
| `docs/code_of_conduct.md` | 0 | 0 | 0.0027 |
| `docs/compatibility.md` | 0 | 0 | 0.0027 |
| `docs/contributing.md` | 0 | 0 | 0.0027 |
| `docs/css/custom.css` | 0 | 0 | 0.0027 |
| `docs/environment_variables.md` | 0 | 0 | 0.0027 |
| `docs/exceptions.md` | 0 | 0 | 0.0027 |
| `docs/http2.md` | 0 | 0 | 0.0027 |
| `docs/img/butterfly.png` | 0 | 0 | 0.0027 |
| `docs/img/gh-actions-fail-check.png` | 0 | 0 | 0.0027 |
| `docs/img/gh-actions-fail-test.png` | 0 | 0 | 0.0027 |
| `docs/img/gh-actions-fail.png` | 0 | 0 | 0.0027 |
| `docs/img/httpx-help.png` | 0 | 0 | 0.0027 |
| `docs/img/httpx-request.png` | 0 | 0 | 0.0027 |
| `docs/img/logo.jpg` | 0 | 0 | 0.0027 |
| `docs/img/rich-progress.gif` | 0 | 0 | 0.0027 |
| `docs/img/speakeasy.png` | 0 | 0 | 0.0027 |
| `docs/img/tqdm-progress.gif` | 0 | 0 | 0.0027 |
| `docs/index.md` | 0 | 0 | 0.0027 |
| `docs/logging.md` | 0 | 0 | 0.0027 |
| `docs/overrides/partials/nav.html` | 0 | 0 | 0.0027 |
| `docs/quickstart.md` | 0 | 0 | 0.0027 |
| `docs/third_party_packages.md` | 0 | 0 | 0.0027 |
| `docs/troubleshooting.md` | 0 | 0 | 0.0027 |
| `httpx/__init__.py` | 13 | 32 | 0.0714 |
| `httpx/__version__.py` | 0 | 2 | 0.0081 |
| `httpx/_api.py` | 9 | 1 | 0.0074 |
| `httpx/_auth.py` | 11 | 3 | 0.0278 |
| `httpx/_client.py` | 22 | 3 | 0.0102 |
| `httpx/_config.py` | 7 | 5 | 0.0297 |
| `httpx/_content.py` | 10 | 2 | 0.0201 |
| `httpx/_decoders.py` | 9 | 2 | 0.0162 |
| `httpx/_exceptions.py` | 4 | 9 | 0.0716 |
| `httpx/_main.py` | 13 | 1 | 0.0074 |
| `httpx/_models.py` | 18 | 13 | 0.1201 |
| `httpx/_multipart.py` | 9 | 2 | 0.0198 |
| `httpx/_status_codes.py` | 2 | 4 | 0.0224 |
| `httpx/_transports/__init__.py` | 5 | 1 | 0.0074 |
| `httpx/_transports/asgi.py` | 7 | 1 | 0.0040 |
| `httpx/_transports/base.py` | 4 | 6 | 0.0092 |
| `httpx/_transports/default.py` | 12 | 2 | 0.0047 |
| `httpx/_transports/mock.py` | 4 | 1 | 0.0040 |
| `httpx/_transports/wsgi.py` | 9 | 1 | 0.0040 |
| `httpx/_types.py` | 6 | 12 | 0.0929 |
| `httpx/_urlparse.py` | 6 | 2 | 0.0266 |
| `httpx/_urls.py` | 7 | 8 | 0.0761 |
| `httpx/_utils.py` | 8 | 7 | 0.0595 |
| `httpx/py.typed` | 0 | 0 | 0.0027 |
| `mkdocs.yml` | 0 | 0 | 0.0027 |
| `pyproject.toml` | 0 | 0 | 0.0027 |
| `requirements.txt` | 0 | 0 | 0.0027 |
| `scripts/build` | 0 | 0 | 0.0027 |
| `scripts/check` | 0 | 0 | 0.0027 |
| `scripts/clean` | 0 | 0 | 0.0027 |
| `scripts/coverage` | 0 | 0 | 0.0027 |
| `scripts/docs` | 0 | 0 | 0.0027 |
| `scripts/install` | 0 | 0 | 0.0027 |
| `scripts/lint` | 0 | 0 | 0.0027 |
| `scripts/publish` | 0 | 0 | 0.0027 |
| `scripts/sync-version` | 0 | 0 | 0.0027 |
| `scripts/test` | 0 | 0 | 0.0027 |
| `tests/__init__.py` | 0 | 0 | 0.0027 |
| `tests/client/__init__.py` | 0 | 0 | 0.0027 |
| `tests/client/test_async_client.py` | 5 | 0 | 0.0027 |
| `tests/client/test_auth.py` | 11 | 0 | 0.0027 |
| `tests/client/test_client.py` | 6 | 0 | 0.0027 |
| `tests/client/test_cookies.py` | 3 | 0 | 0.0027 |
| `tests/client/test_event_hooks.py` | 2 | 0 | 0.0027 |
| `tests/client/test_headers.py` | 2 | 0 | 0.0027 |
| `tests/client/test_properties.py` | 1 | 0 | 0.0027 |
| `tests/client/test_proxies.py` | 3 | 0 | 0.0027 |
| `tests/client/test_queryparams.py` | 1 | 0 | 0.0027 |
| `tests/client/test_redirects.py` | 3 | 0 | 0.0027 |
| `tests/common.py` | 1 | 1 | 0.0039 |
| `tests/concurrency.py` | 3 | 1 | 0.0039 |
| `tests/conftest.py` | 12 | 0 | 0.0027 |
| `tests/fixtures/.netrc` | 0 | 0 | 0.0027 |
| `tests/fixtures/.netrc-nopassword` | 0 | 0 | 0.0027 |
| `tests/models/__init__.py` | 0 | 0 | 0.0027 |
| `tests/models/test_cookies.py` | 3 | 0 | 0.0027 |
| `tests/models/test_headers.py` | 2 | 0 | 0.0027 |
| `tests/models/test_queryparams.py` | 2 | 0 | 0.0027 |
| `tests/models/test_requests.py` | 4 | 0 | 0.0027 |
| `tests/models/test_responses.py` | 6 | 0 | 0.0027 |
| `tests/models/test_url.py` | 2 | 0 | 0.0027 |
| `tests/models/test_whatwg.py` | 3 | 0 | 0.0027 |
| `tests/models/whatwg.json` | 0 | 0 | 0.0027 |
| `tests/test_api.py` | 3 | 0 | 0.0027 |
| `tests/test_asgi.py` | 3 | 0 | 0.0027 |
| `tests/test_auth.py` | 3 | 0 | 0.0027 |
| `tests/test_config.py` | 6 | 0 | 0.0027 |
| `tests/test_content.py` | 4 | 0 | 0.0027 |
| `tests/test_decoders.py` | 8 | 0 | 0.0027 |
| `tests/test_exceptions.py` | 6 | 0 | 0.0027 |
| `tests/test_exported_members.py` | 1 | 0 | 0.0027 |
| `tests/test_main.py` | 4 | 0 | 0.0027 |
| `tests/test_multipart.py` | 6 | 0 | 0.0027 |
| `tests/test_status_codes.py` | 1 | 0 | 0.0027 |
| `tests/test_timeouts.py` | 2 | 0 | 0.0027 |
| `tests/test_utils.py` | 7 | 0 | 0.0027 |
| `tests/test_wsgi.py` | 9 | 0 | 0.0027 |

## External packages

- `__future__`
- `_typeshed`
- `anyio`
- `asyncio`
- `base64`
- `brotli`
- `brotlicffi`
- `build`
- `certifi`
- `chardet`
- `click`
- `codecs`
- `collections`
- `conftest`
- `contextlib`
- `coverage`
- `cryptography`
- `datetime`
- `email`
- `enum`
- `functools`
- `h2`
- `hashlib`
- `http`
- `httpcore`
- `idna`
- `inspect`
- `io`
- `ipaddress`
- `itertools`
- `json`
- `logging`
- `mimetypes`
- `mkautodoc`
- `mkdocs`
- `mkdocs-material`
- `mypy`
- `netrc`
- `os`
- `pathlib`
- `pickle`
- `pygments`
- `pytest`
- `random`
- `re`
- `rich`
- `ruff`
- `sniffio`
- `socksio`
- `ssl`
- `sys`
- `tempfile`
- `threading`
- `time`
- `trio`
- `trio-typing`
- `trustme`
- `twine`
- `types`
- `typing`
- `urllib`
- `uvicorn`
- `warnings`
- `wsgiref`
- `zlib`
- `zstandard`
