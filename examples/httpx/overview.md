# Repository overview: httpx

- Commit: `26d48e0634e6ee9cdc0533996db289ce4b430177`
- Generated: 2026-12-16T17:56:30.751525Z by CodeAtlas 0.1.0
- Static analysis shows structure, not runtime behaviour.

## Extracted from the repository

> HTTPX is a fully featured HTTP client library for Python 3. It includes an integrated command line client, has support for both HTTP/1.1 and HTTP/2, and provides both sync and async APIs. (`README.md:16@26d48e0634e6ee9cdc0533996db289ce4b430177`)

### Languages

| Language | Tier | Files | LOC | Share |
|---|---|---|---|---|
| python | deep | 60 | 14374 | 50.8% |
| json | basic | 1 | 9746 | 34.5% |
| markdown | basic | 29 | 3704 | 13.1% |
| yaml | basic | 6 | 137 | 0.5% |
| shell | basic | 10 | 114 | 0.4% |
| toml | basic | 1 | 113 | 0.4% |
| html | basic | 1 | 47 | 0.2% |
| text | basic | 1 | 26 | 0.1% |
| gitignore | basic | 1 | 12 | 0.0% |
| css | basic | 1 | 9 | 0.0% |

### Frameworks

- Click (cli, `==8.*`) (`pyproject.toml:44@26d48e0634e6ee9cdc0533996db289ce4b430177`)
- pytest (testing, `==8.3.4`) (`requirements.txt:24@26d48e0634e6ee9cdc0533996db289ce4b430177`)

### Major modules

- `httpx`: 18 files, layer hint other, PageRank 0.6920
- `tests`: 19 files, layer hint tests, PageRank 0.0541
- `docs`: 16 files, layer hint other, PageRank 0.0436
- `httpx/_transports`: 6 files, layer hint other, PageRank 0.0333
- `tests/client`: 11 files, layer hint tests, PageRank 0.0300
- `docs/advanced`: 10 files, layer hint other, PageRank 0.0272
- `docs/img`: 10 files, layer hint other, PageRank 0.0272
- `scripts`: 10 files, layer hint other, PageRank 0.0272
- `tests/models`: 9 files, layer hint tests, PageRank 0.0245
- `.github`: 8 files, layer hint other, PageRank 0.0218

### Important files

- `httpx/_models.py`: high PageRank (\#1); imported by 13 files
- `httpx/_types.py`: high PageRank (\#2); imported by 12 files
- `httpx/_urls.py`: high PageRank (\#3); imported by 8 files
- `httpx/_exceptions.py`: high PageRank (\#4); imported by 9 files
- `httpx/__init__.py`: high PageRank (\#5); imported by 32 files
- `httpx/_utils.py`: high PageRank (\#6); imported by 7 files
- `httpx/_config.py`: high PageRank (\#7); imported by 5 files
- `httpx/_auth.py`: high PageRank (\#8); imported by 3 files
- `httpx/_urlparse.py`: high PageRank (\#9); imported by 2 files
- `httpx/_status_codes.py`: high PageRank (\#10); imported by 4 files

### Entry points

- project\_script: `httpx` (`pyproject.toml:59@26d48e0634e6ee9cdc0533996db289ce4b430177`) · declared value `httpx:main`

### External dependencies

- `pytest` (pypi, `==8.3.4`): imported by 27 file(s) (`requirements.txt@26d48e0634e6ee9cdc0533996db289ce4b430177`, `tests/client/test_async_client.py:6@26d48e0634e6ee9cdc0533996db289ce4b430177`, `tests/client/test_auth.py:16@26d48e0634e6ee9cdc0533996db289ce4b430177`)
- `httpcore` (pypi, `==1.*`): imported by 4 file(s) (`httpx/_main.py:23@26d48e0634e6ee9cdc0533996db289ce4b430177`, `httpx/_transports/default.py:75@26d48e0634e6ee9cdc0533996db289ce4b430177`, `httpx/_transports/default.py:150@26d48e0634e6ee9cdc0533996db289ce4b430177`)
- `chardet` (pypi, `==5.2.0`): imported by 3 file(s) (`requirements.txt@26d48e0634e6ee9cdc0533996db289ce4b430177`, `tests/client/test_client.py:6@26d48e0634e6ee9cdc0533996db289ce4b430177`, `tests/models/test_responses.py:5@26d48e0634e6ee9cdc0533996db289ce4b430177`)
- `_typeshed` (pypi): imported by 2 file(s) (`httpx/_transports/wsgi.py:13@26d48e0634e6ee9cdc0533996db289ce4b430177`, `httpx/_transports/wsgi.py:14@26d48e0634e6ee9cdc0533996db289ce4b430177`, `tests/test_wsgi.py:14@26d48e0634e6ee9cdc0533996db289ce4b430177`)
- `certifi` (pypi): imported by 2 file(s) (`httpx/_config.py:31@26d48e0634e6ee9cdc0533996db289ce4b430177`, `pyproject.toml@26d48e0634e6ee9cdc0533996db289ce4b430177`, `tests/test_config.py:5@26d48e0634e6ee9cdc0533996db289ce4b430177`)
- `click` (pypi, `==8.*`): imported by 2 file(s) (`httpx/_main.py:8@26d48e0634e6ee9cdc0533996db289ce4b430177`, `pyproject.toml@26d48e0634e6ee9cdc0533996db289ce4b430177`, `tests/test_main.py:4@26d48e0634e6ee9cdc0533996db289ce4b430177`)
- `idna` (pypi): imported by 2 file(s) (`httpx/_urlparse.py:25@26d48e0634e6ee9cdc0533996db289ce4b430177`, `httpx/_urls.py:6@26d48e0634e6ee9cdc0533996db289ce4b430177`, `pyproject.toml@26d48e0634e6ee9cdc0533996db289ce4b430177`)
- `sniffio` (pypi): imported by 2 file(s) (`httpx/_transports/asgi.py:34@26d48e0634e6ee9cdc0533996db289ce4b430177`, `tests/concurrency.py:7@26d48e0634e6ee9cdc0533996db289ce4b430177`)
- `trio` (pypi, `==0.27.0`): imported by 2 file(s) (`httpx/_transports/asgi.py:12@26d48e0634e6ee9cdc0533996db289ce4b430177`, `httpx/_transports/asgi.py:46@26d48e0634e6ee9cdc0533996db289ce4b430177`, `requirements.txt@26d48e0634e6ee9cdc0533996db289ce4b430177`)
- `zstandard` (pypi, `>=0.18.0`): imported by 2 file(s) (`httpx/_decoders.py:31@26d48e0634e6ee9cdc0533996db289ce4b430177`, `pyproject.toml@26d48e0634e6ee9cdc0533996db289ce4b430177`, `tests/test_decoders.py:9@26d48e0634e6ee9cdc0533996db289ce4b430177`)
- `anyio` (pypi): imported by 1 file(s) (`pyproject.toml@26d48e0634e6ee9cdc0533996db289ce4b430177`, `tests/client/test_auth.py:15@26d48e0634e6ee9cdc0533996db289ce4b430177`)
- `brotli` (pypi): imported by 1 file(s) (`httpx/_decoders.py:19@26d48e0634e6ee9cdc0533996db289ce4b430177`, `pyproject.toml@26d48e0634e6ee9cdc0533996db289ce4b430177`)
- `brotlicffi` (pypi): imported by 1 file(s) (`httpx/_decoders.py:24@26d48e0634e6ee9cdc0533996db289ce4b430177`, `pyproject.toml@26d48e0634e6ee9cdc0533996db289ce4b430177`)
- `conftest` (pypi): imported by 1 file(s) (`tests/test_exceptions.py:11@26d48e0634e6ee9cdc0533996db289ce4b430177`)
- `cryptography` (pypi, `==44.0.0`): imported by 1 file(s) (`requirements.txt@26d48e0634e6ee9cdc0533996db289ce4b430177`, `tests/conftest.py:10@26d48e0634e6ee9cdc0533996db289ce4b430177`, `tests/conftest.py:11@26d48e0634e6ee9cdc0533996db289ce4b430177`)
- `h2` (pypi, `>=3,<5`): imported by 1 file(s) (`httpx/_client.py:678@26d48e0634e6ee9cdc0533996db289ce4b430177`, `httpx/_client.py:1392@26d48e0634e6ee9cdc0533996db289ce4b430177`, `pyproject.toml@26d48e0634e6ee9cdc0533996db289ce4b430177`)
- `pygments` (pypi, `==2.*`): imported by 1 file(s) (`httpx/_main.py:9@26d48e0634e6ee9cdc0533996db289ce4b430177`, `httpx/_main.py:10@26d48e0634e6ee9cdc0533996db289ce4b430177`, `pyproject.toml@26d48e0634e6ee9cdc0533996db289ce4b430177`)
- `rich` (pypi, `>=10,<14`): imported by 1 file(s) (`httpx/_main.py:11@26d48e0634e6ee9cdc0533996db289ce4b430177`, `httpx/_main.py:12@26d48e0634e6ee9cdc0533996db289ce4b430177`, `httpx/_main.py:13@26d48e0634e6ee9cdc0533996db289ce4b430177`)
- `socksio` (pypi, `==1.*`): imported by 1 file(s) (`httpx/_transports/default.py:189@26d48e0634e6ee9cdc0533996db289ce4b430177`, `httpx/_transports/default.py:333@26d48e0634e6ee9cdc0533996db289ce4b430177`, `pyproject.toml@26d48e0634e6ee9cdc0533996db289ce4b430177`)
- `trustme` (pypi, `==1.2.0`): imported by 1 file(s) (`requirements.txt@26d48e0634e6ee9cdc0533996db289ce4b430177`, `tests/conftest.py:9@26d48e0634e6ee9cdc0533996db289ce4b430177`)
- `uvicorn` (pypi, `==0.32.1`): imported by 1 file(s) (`requirements.txt@26d48e0634e6ee9cdc0533996db289ce4b430177`, `tests/conftest.py:17@26d48e0634e6ee9cdc0533996db289ce4b430177`, `tests/conftest.py:18@26d48e0634e6ee9cdc0533996db289ce4b430177`)
- `build` (pypi, `==1.2.2.post1`): imported by 0 file(s) (`requirements.txt@26d48e0634e6ee9cdc0533996db289ce4b430177`)
- `coverage` (pypi, `==7.6.1`): imported by 0 file(s) (`requirements.txt@26d48e0634e6ee9cdc0533996db289ce4b430177`)
- `mkautodoc` (pypi, `==0.2.0`): imported by 0 file(s) (`requirements.txt@26d48e0634e6ee9cdc0533996db289ce4b430177`)
- `mkdocs` (pypi, `==1.6.1`): imported by 0 file(s) (`requirements.txt@26d48e0634e6ee9cdc0533996db289ce4b430177`)
- `mkdocs-material` (pypi, `==9.5.47`): imported by 0 file(s) (`requirements.txt@26d48e0634e6ee9cdc0533996db289ce4b430177`)
- `mypy` (pypi, `==1.13.0`): imported by 0 file(s) (`requirements.txt@26d48e0634e6ee9cdc0533996db289ce4b430177`)
- `ruff` (pypi, `==0.8.1`): imported by 0 file(s) (`requirements.txt@26d48e0634e6ee9cdc0533996db289ce4b430177`)
- `trio-typing` (pypi, `==0.10.0`): imported by 0 file(s) (`requirements.txt@26d48e0634e6ee9cdc0533996db289ce4b430177`)
- `twine` (pypi, `==6.0.1`): imported by 0 file(s) (`requirements.txt@26d48e0634e6ee9cdc0533996db289ce4b430177`)

### Tests and configuration

- Test directories: `tests`
- Config files: `.github/workflows/publish.yml`, `.github/workflows/test-suite.yml`, `mkdocs.yml`, `pyproject.toml`, `requirements.txt`

### Build and run instructions (as written; never executed)

- **Installation** (readme) (`README.md:90@26d48e0634e6ee9cdc0533996db289ce4b430177`)

  ~~~text
  $ pip install httpx
  ~~~


### Import cycles

- 11 files: `httpx/_auth.py`, `httpx/_config.py`, `httpx/_content.py`, `httpx/_decoders.py`, `httpx/_exceptions.py`, `httpx/_models.py`, `httpx/_multipart.py`, `httpx/_types.py`
- 6 files: `httpx/__init__.py`, `httpx/_api.py`, `httpx/_client.py`, `httpx/_main.py`, `httpx/_transports/__init__.py`, `httpx/_transports/default.py`

### Where to start reading

1. `httpx/_models.py`: Imported by 13 indexed file(s)
1. `httpx/_types.py`: Imported by 12 indexed file(s)
1. `httpx/_urls.py`: Imported by 8 indexed file(s)
1. `httpx/_exceptions.py`: Imported by 9 indexed file(s)
1. `httpx/__init__.py`: Imported by 32 indexed file(s)

## AI interpretation (inferred, not extracted)

_AI interpretation not generated yet (exports include AI content only when it is already cached)._
