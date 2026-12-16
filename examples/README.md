# Example exports

What CodeAtlas exports for five repositories, as Markdown to read and JSON to process. Each folder has `overview`, `architecture`, `dependencies`, `learning` and `interview`.

| Repository | Main language | Commit |
| --- | --- | --- |
| [flask](flask/) | Python | `2c1b30d0503cfb064f1cb252e6614a06915a362a` |
| [httpx](httpx/) | Python | `26d48e0634e6ee9cdc0533996db289ce4b430177` |
| [zod](zod/) | TypeScript | `e30870369d5b8f31ff4d0130d4439fd997deb523` |
| [cobra](cobra/) | Go | `40b5bc1437a564fc795d388b23835e84f54cd1d1` |
| [codeatlas](codeatlas/) | Python, TypeScript | `1b218c07dc37bf70f9b999e0569a0f4b76b63674` |

- **No AI.** The repositories were indexed with `CODEATLAS_EMBEDDINGS=off` and no provider. Everything here is derived from source, manifests and Git history.
- **"Not established by the code"** marks a question for which the index holds no evidence.
- **CodeAtlas's own export** includes its test and evaluation fixtures, so it lists frameworks, languages and import cycles that exist only there. It shows the commit above, before the documentation was written.
- Layers, reading orders and frameworks come from names and static imports. They are suggestions.

To create them again:

```sh
uv run python scripts/export_examples.py              # all five
uv run python scripts/export_examples.py flask cobra  # some
```

The script clones each repository at its pinned commit into a temporary directory and reads it; nothing in it is run. CodeAtlas is exported from the current `HEAD`.
