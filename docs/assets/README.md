# Images

Captured from a running CodeAtlas with [pallets/flask](https://github.com/pallets/flask) 3.1.2 (`2c1b30d`) imported by URL and indexed with the local embedding model. **The answer in `ask.png` and `demo.gif` comes from the built-in mock provider**, which only names the excerpts it was given; retrieval, citations and highlighting are real. Timings visible in the images are not benchmark results.

To capture them again (needs `ffmpeg` and Playwright's Chromium):

```sh
make build
uv run codeatlas import https://github.com/pallets/flask --branch 3.1.2   # prints the repository id
CODEATLAS_MOCK_PROVIDER=1 uv run codeatlas serve --no-browser             # prints the sign-in URL
cd e2e && node support/capture.mjs '<sign-in URL>' <repository id> ../docs/assets
```

The script selects the mock provider and grants it consent for that repository. Set `CODEATLAS_HOME` to a new directory to leave your own settings alone.
