# India Climate Twin — rules for every Claude session

Read first: `Readme.md` (architecture), `CONTRACT.md` (interfaces), `DATA_SOURCES.md` (data layout).

- Use `.venv/bin/python` and `.venv/bin/pytest` (Python 3.12). Install with `uv pip install --python .venv/bin/python <pkg>` and add it to `requirements.txt`.
- Code against `CONTRACT.md`. Do not change a signature there without the team agreeing.
- **No synthetic data.** Training, results and demo use only real data from `data/raw/`. If data is missing, raise via `twin.config.need()` and tell a human. Tiny hand-made arrays are allowed only in `tests/`.
- Paths only via `twin.config`; credentials only via `twin.config.env()`. Never print or commit keys. `.env` and `data/` stay out of git.
- Every formula gets a small test in `tests/` with a hand-checked number.
- Rough literature constants live in one named dict per module with a `# rough:` comment saying where to calibrate.
- Keep it simple: screening models, not full physics. Say so in UI text.
- Do not commit; the humans commit.
