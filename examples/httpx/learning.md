# Learning guide: httpx

- Commit: `26d48e0634e6ee9cdc0533996db289ce4b430177`
- Generated: 2026-12-16T17:56:36.099726Z by CodeAtlas 0.1.0
- Static analysis shows structure, not runtime behaviour.

Level: beginner. Progress: 0 of 32 items.

## 1. Purpose (not started)

Objectives:

- Explain in one or two sentences what this repository is for.
- Name the places where a user or another program starts using it.

Reading order:

1. `README.md`: README: the project's own description
2. `pyproject.toml`: entry point
3. `httpx/_models.py`: one of the most central files
4. `httpx/_types.py`: one of the most central files
5. `httpx/_urls.py`: one of the most central files

Key symbols:

- `httpx._urls.URL.__init__` (method) `httpx/_urls.py:77-124@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._urls.QueryParams.__init__` (method) `httpx/_urls.py:425-461@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._models.Response.__init__` (method) `httpx/_models.py:516-569@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._urls.URL.join` (method) `httpx/_urls.py:354-366@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._models.Headers.__init__` (method) `httpx/_models.py:144-164@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._models.Request.__init__` (method) `httpx/_models.py:383-439@26d48e0634e6ee9cdc0533996db289ce4b430177`

Quiz:

- Which of these does \`httpx.\_urls.URL.\_\_init\_\_\` call? Select all that apply. (`httpx/_urls.py:114@26d48e0634e6ee9cdc0533996db289ce4b430177`, `httpx/_urls.py:117@26d48e0634e6ee9cdc0533996db289ce4b430177`)
  - httpx.\_models.Headers.multi\_items
  - httpx.\_multipart.FileField.render\_headers
  - httpx.\_urlparse.urlparse
  - httpx.\_urls.QueryParams.\_\_init\_\_
- What does \`httpx.\_urls.QueryParams.\_\_init\_\_\` call? (`httpx/_urls.py:459@26d48e0634e6ee9cdc0533996db289ce4b430177`)
  - httpx.\_exceptions.RequestError.\_\_init\_\_
  - httpx.\_config.Limits.\_\_init\_\_
  - httpx.\_decoders.ByteChunker.\_\_init\_\_
  - httpx.\_utils.primitive\_value\_to\_str

## 2. Technology stack (not started)

Objectives:

- List the languages and main frameworks, and where each one is declared.
- Know which manifest or configuration file to open for each tool.

Reading order:

1. `pyproject.toml`: manifest or configuration file
2. `httpx/_main.py`: uses the main frameworks
3. `.github/workflows/publish.yml`: manifest or configuration file
4. `.github/workflows/test-suite.yml`: manifest or configuration file
5. `mkdocs.yml`: manifest or configuration file
6. `requirements.txt`: manifest or configuration file
7. `tests/client/test_async_client.py`: uses the main frameworks
8. `tests/client/test_auth.py`: uses the main frameworks

Key symbols:

- `httpx._main.format_request_headers` (function) `httpx/_main.py:116-126@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._main.format_response_headers` (function) `httpx/_main.py:129-144@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._main.print_help` (function) `httpx/_main.py:26-100@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._main.get_lexer_for_response` (function) `httpx/_main.py:103-113@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._main.download_response` (function) `httpx/_main.py:251-270@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._main.format_certificate` (function) `httpx/_main.py:194-209@26d48e0634e6ee9cdc0533996db289ce4b430177`

Prerequisites (general knowledge):

- **Automated testing**: Tests call the code with known inputs and assert on the outputs, so regressions are caught automatically.
- **Command-line interfaces**: A CLI parses arguments and options from the command line and dispatches to subcommands.
- **Static typing in Python**: Type hints document the expected types and let tools check them before running.
- **Module dependency cycles**: When modules import each other in a cycle, none can be understood or changed alone.

Exercises:

- (predict_impact) If the public interface of \`httpx/\_main.py\` changed, which files would be affected first? List the files that import it directly.

Quiz:

- What does \`httpx.\_main.format\_request\_headers\` call? (`httpx/_main.py:126@26d48e0634e6ee9cdc0533996db289ce4b430177`)
  - httpx.\_config.Timeout.\_\_eq\_\_
  - httpx.\_transports.base.BaseTransport.handle\_request
  - httpx.\_models.Headers.copy
  - httpx.\_urls.URL.join
- Which of these does \`httpx.\_main.format\_response\_headers\` call? Select all that apply. (`httpx/_main.py:144@26d48e0634e6ee9cdc0533996db289ce4b430177`, `httpx/_main.py:137@26d48e0634e6ee9cdc0533996db289ce4b430177`)
  - httpx.\_content.IteratorByteStream.\_\_iter\_\_
  - httpx.\_models.Request.\_\_init\_\_
  - httpx.\_status\_codes.codes.get\_reason\_phrase
  - httpx.\_urls.URL.join

## 3. Entry points (not started)

Objectives:

- Find every entry point: scripts, main functions, servers and endpoints.
- Explain what happens first when each entry point starts.

Reading order:

1. `pyproject.toml`: declared entry point

Prerequisites (general knowledge):

- **Command-line interfaces**: A CLI parses arguments and options from the command line and dispatches to subcommands.

## 4. Major components (not started)

Objectives:

- Name the main subsystems and what each is responsible for.
- Describe which subsystems depend on which.

Reading order:

1. `httpx/_models.py`: most central file of subsystem httpx
2. `httpx/_transports/base.py`: most central file of subsystem httpx/\_transports

Key symbols:

- `httpx._models.Response.__init__` (method) `httpx/_models.py:516-569@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._models.Headers.__init__` (method) `httpx/_models.py:144-164@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._models.Request.__init__` (method) `httpx/_models.py:383-439@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._models._normalize_header_key` (function) `httpx/_models.py:67-71@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._models._normalize_header_value` (function) `httpx/_models.py:74-82@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._models.Response.read` (method) `httpx/_models.py:876-882@26d48e0634e6ee9cdc0533996db289ce4b430177`

Exercises:

- (predict_impact) If the public interface of \`httpx/\_models.py\` changed, which files would be affected first? List the files that import it directly.

Quiz:

- Which of these does \`httpx.\_models.Response.\_\_init\_\_\` call? Select all that apply. (`httpx/_models.py:532@26d48e0634e6ee9cdc0533996db289ce4b430177`, `httpx/_models.py:554@26d48e0634e6ee9cdc0533996db289ce4b430177`)
  - httpx.\_models.Request.content
  - httpx.\_client.BaseClient.event\_hooks
  - httpx.\_models.Response.read
  - httpx.\_models.Headers.\_\_init\_\_
- Which of these does \`httpx.\_models.Headers.\_\_init\_\_\` call? Select all that apply. (`httpx/_models.py:155@26d48e0634e6ee9cdc0533996db289ce4b430177`, `httpx/_models.py:156@26d48e0634e6ee9cdc0533996db289ce4b430177`)
  - httpx.\_client.BaseClient.\_set\_timeout
  - httpx.\_transports.mock.MockTransport.\_\_init\_\_
  - httpx.\_models.\_normalize\_header\_key
  - httpx.\_models.\_normalize\_header\_value

## 5. Core domain logic (not started)

Objectives:

- Identify the central types and functions of the problem domain.
- Explain the main rules the domain code enforces.

Reading order:

1. `httpx/_models.py`: domain logic (by layer hint and PageRank)
2. `httpx/_types.py`: domain logic (by layer hint and PageRank)
3. `httpx/_urls.py`: domain logic (by layer hint and PageRank)
4. `httpx/_exceptions.py`: domain logic (by layer hint and PageRank)
5. `httpx/__init__.py`: domain logic (by layer hint and PageRank)
6. `httpx/_utils.py`: domain logic (by layer hint and PageRank)
7. `httpx/_config.py`: domain logic (by layer hint and PageRank)
8. `httpx/_auth.py`: domain logic (by layer hint and PageRank)

Key symbols:

- `httpx._urls.URL.__init__` (method) `httpx/_urls.py:77-124@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._urls.QueryParams.__init__` (method) `httpx/_urls.py:425-461@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._models.Response.__init__` (method) `httpx/_models.py:516-569@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._utils.primitive_value_to_str` (function) `httpx/_utils.py:15-27@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._urls.URL.join` (method) `httpx/_urls.py:354-366@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._models.Headers.__init__` (method) `httpx/_models.py:144-164@26d48e0634e6ee9cdc0533996db289ce4b430177`

Prerequisites (general knowledge):

- **Static typing in Python**: Type hints document the expected types and let tools check them before running.

Exercises:

- (locate) Which file defines \`httpx.\_urls.URL.\_\_init\_\_\`?
- (predict_impact) If the public interface of \`httpx/\_types.py\` changed, which files would be affected first? List the files that import it directly.

Quiz:

- What does \`httpx.\_urls.URL.join\` call? (`httpx/_urls.py:366@26d48e0634e6ee9cdc0533996db289ce4b430177`)
  - httpx.\_urls.QueryParams.items
  - httpx.\_api.patch
  - httpx.\_client.AsyncClient.\_\_init\_\_
  - httpx.\_urls.URL.\_\_init\_\_
- Which files import \`httpx/\_models.py\`? Select all that apply. (`httpx/_types.py:27@26d48e0634e6ee9cdc0533996db289ce4b430177`, `httpx/_exceptions.py:40@26d48e0634e6ee9cdc0533996db289ce4b430177`)
  - tests/common.py
  - httpx/\_decoders.py
  - httpx/\_exceptions.py
  - httpx/\_types.py

## 6. Key execution paths (not started)

Objectives:

- Trace a request or command from its entry point through the static call graph.
- Point out calls the static analysis could not resolve.

Reading order:

- nothing selected for this stage

## 7. Persistence and integrations (not started)

Objectives:

- Find where data is stored and loaded.
- List the external services and libraries the code talks to.

Reading order:

1. `httpx/_models.py`: uses urllib (http-client)
2. `httpx/_urls.py`: uses urllib (http-client)
3. `httpx/_utils.py`: uses urllib (http-client)
4. `httpx/_auth.py`: uses urllib (http-client)
5. `httpx/_content.py`: uses urllib (http-client)

Key symbols:

- `httpx._urls.URL.__init__` (method) `httpx/_urls.py:77-124@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._urls.QueryParams.__init__` (method) `httpx/_urls.py:425-461@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._models.Response.__init__` (method) `httpx/_models.py:516-569@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._utils.primitive_value_to_str` (function) `httpx/_utils.py:15-27@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._urls.URL.join` (method) `httpx/_urls.py:354-366@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._models.Headers.__init__` (method) `httpx/_models.py:144-164@26d48e0634e6ee9cdc0533996db289ce4b430177`

Quiz:

- Which files import \`httpx/\_urls.py\`? Select all that apply. (`httpx/_models.py:48@26d48e0634e6ee9cdc0533996db289ce4b430177`, `httpx/_types.py:28@26d48e0634e6ee9cdc0533996db289ce4b430177`)
  - tests/test\_wsgi.py
  - tests/test\_api.py
  - httpx/\_models.py
  - httpx/\_types.py
- Which files import \`httpx/\_utils.py\`? Select all that apply. (`httpx/_models.py:49@26d48e0634e6ee9cdc0533996db289ce4b430177`, `httpx/_urls.py:10@26d48e0634e6ee9cdc0533996db289ce4b430177`)
  - tests/test\_decoders.py
  - tests/models/test\_whatwg.py
  - httpx/\_urls.py
  - httpx/\_models.py

## 8. Testing and error handling (not started)

Objectives:

- Find the tests and what they cover.
- Explain how errors are represented and reported.

Reading order:

1. `httpx/_exceptions.py`: defines HTTPError
2. `tests/client/test_auth.py`: test file
3. `tests/client/test_client.py`: test file
4. `tests/conftest.py`: test file
5. `tests/models/test_responses.py`: test file
6. `tests/models/test_url.py`: test file

Key symbols:

- `httpx._exceptions.HTTPError` (class) `httpx/_exceptions.py:74-104@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._exceptions.RequestError` (class) `httpx/_exceptions.py:107-120@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._exceptions.TransportError` (class) `httpx/_exceptions.py:123-126@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._exceptions.TimeoutException` (class) `httpx/_exceptions.py:132-137@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._exceptions.NetworkError` (class) `httpx/_exceptions.py:167-172@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._exceptions.ReadError` (class) `httpx/_exceptions.py:175-178@26d48e0634e6ee9cdc0533996db289ce4b430177`

Prerequisites (general knowledge):

- **Automated testing**: Tests call the code with known inputs and assert on the outputs, so regressions are caught automatically.

Exercises:

- (locate) Which file defines \`httpx.\_exceptions.HTTPError\`?

Quiz:

- Which files import \`httpx/\_exceptions.py\`? Select all that apply. (`httpx/_models.py:24@26d48e0634e6ee9cdc0533996db289ce4b430177`, `httpx/__init__.py:7@26d48e0634e6ee9cdc0533996db289ce4b430177`)
  - tests/test\_auth.py
  - tests/models/test\_url.py
  - httpx/\_models.py
  - httpx/\_\_init\_\_.py

## 9. Important algorithms (not started)

Objectives:

- Read the largest and most central functions closely.
- Explain the algorithm each one implements and its cost.

Reading order:

1. `httpx/_models.py`: contains \_\_init\_\_ (large and central)
2. `httpx/_urls.py`: contains \_\_init\_\_ (large and central)
3. `httpx/_urlparse.py`: contains urlparse (large and central)
4. `httpx/_client.py`: contains \_\_init\_\_ (large and central)
5. `httpx/_main.py`: contains main (large and central)

Key symbols:

- `httpx._urlparse.urlparse` (function) `httpx/_urlparse.py:213-345@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._urls.URL.__init__` (method) `httpx/_urls.py:77-124@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._client.Client.__init__` (method) `httpx/_client.py:639-716@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._main.main` (function) `httpx/_main.py:313-506@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._models.Response.__init__` (method) `httpx/_models.py:516-569@26d48e0634e6ee9cdc0533996db289ce4b430177`

Exercises:

- (locate) Which file defines \`httpx.\_urlparse.urlparse\`?

Quiz:

- Which of these does \`httpx.\_urlparse.urlparse\` call? Select all that apply. (`httpx/_urlparse.py:219@26d48e0634e6ee9cdc0533996db289ce4b430177`, `httpx/_urlparse.py:246@26d48e0634e6ee9cdc0533996db289ce4b430177`)
  - httpx.\_transports.default.HTTPTransport.handle\_request
  - httpx.\_urls.QueryParams.\_\_eq\_\_
  - httpx.\_exceptions.InvalidURL.\_\_init\_\_
  - httpx.\_urlparse.quote
- Which of these does \`httpx.\_client.Client.\_\_init\_\_\` call? Select all that apply. (`httpx/_client.py:698@26d48e0634e6ee9cdc0533996db289ce4b430177`, `httpx/_client.py:662@26d48e0634e6ee9cdc0533996db289ce4b430177`)
  - httpx.\_client.BaseClient.event\_hooks
  - httpx.\_auth.DigestAuth.\_get\_header\_value
  - httpx.\_utils.URLPattern.\_\_init\_\_
  - httpx.\_client.BaseClient.\_\_init\_\_

## 10. Trade-offs (not started)

Objectives:

- Spot dependency cycles, layer crossings and highly coupled files.
- Discuss what these choices make easy and what they make hard.

Reading order:

1. `httpx/_models.py`: high betweenness: many dependency paths cross it
2. `httpx/__init__.py`: in an import cycle of 6 files
3. `httpx/_config.py`: in an import cycle of 11 files
4. `httpx/_auth.py`: in an import cycle of 11 files
5. `httpx/_content.py`: in an import cycle of 11 files
6. `httpx/_decoders.py`: in an import cycle of 11 files
7. `httpx/_client.py`: in an import cycle of 6 files
8. `httpx/_api.py`: in an import cycle of 6 files

Key symbols:

- `httpx._models.Response.__init__` (method) `httpx/_models.py:516-569@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._client.Client.__init__` (method) `httpx/_client.py:639-716@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._models.Headers.__init__` (method) `httpx/_models.py:144-164@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._models.Request.__init__` (method) `httpx/_models.py:383-439@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._client.AsyncClient.__init__` (method) `httpx/_client.py:1353-1430@26d48e0634e6ee9cdc0533996db289ce4b430177`
- `httpx._models._normalize_header_key` (function) `httpx/_models.py:67-71@26d48e0634e6ee9cdc0533996db289ce4b430177`

Prerequisites (general knowledge):

- **Module dependency cycles**: When modules import each other in a cycle, none can be understood or changed alone.

Exercises:

- (predict_impact) If the public interface of \`httpx/\_\_init\_\_.py\` changed, which files would be affected first? List the files that import it directly.

Quiz:

- Which of these does \`httpx.\_models.Request.\_\_init\_\_\` call? Select all that apply. (`httpx/_models.py:399@26d48e0634e6ee9cdc0533996db289ce4b430177`, `httpx/_models.py:400@26d48e0634e6ee9cdc0533996db289ce4b430177`)
  - httpx.\_models.Response.is\_informational
  - httpx.\_exceptions.CookieConflict.\_\_init\_\_
  - httpx.\_urls.URL.\_\_init\_\_
  - httpx.\_models.Headers.\_\_init\_\_
- Which of these does \`httpx.\_client.AsyncClient.\_\_init\_\_\` call? Select all that apply. (`httpx/_client.py:1413@26d48e0634e6ee9cdc0533996db289ce4b430177`, `httpx/_client.py:1376@26d48e0634e6ee9cdc0533996db289ce4b430177`)
  - httpx.\_transports.default.AsyncResponseStream.\_\_init\_\_
  - httpx.\_models.Headers.get\_list
  - httpx.\_utils.URLPattern.\_\_init\_\_
  - httpx.\_client.BaseClient.\_\_init\_\_
