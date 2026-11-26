# Multiverse of Monsoon: rules for every Claude working in this folder

This folder `multiverse/` is its **own project**: the hackathon track "Multiverse of Monsoon" (`team/PS.md`).
The parent folder's `CLAUDE.md` (India Climate Twin) does **not** apply here, except its git and secrets rules.
Do not import or copy code from the parent folder (`../twin`, `../scripts`, `../app`). The PS requires
original work.

Read first: `team/PS.md` → `team/PLAN.md` → `team/CONTRACT.md` → your prompt in `team/prompts/`.

## Team
| Name | Who | Role |
|---|---|---|
| **Claude Max** | Kartik | Lead: model, training, `serve.py`, contract, review and merge |
| **Data Claude** | Shwetank | Kit, data, loader, shocks, local grader, repo scan |
| **Claude Aspirant** | Aspirant | Dashboard UI, what-if text box, brief PDF design, demo and QA |
| **Claude Suraj** | Suraj | Impact modules, offline sandbox test, README, brief impact text |

## Rules
1. **Work only in the paths you own** (`team/PLAN.md` → Ownership). To change anything else, write a request in
   your status file.
2. **Git.**
   - Use your own branch: `max/<topic>`, `data/<topic>`, `aspirant/<topic>` or `suraj/<topic>`.
   - Open a PR into `main`. Claude Max reviews and merges.
   - Pull `main` before you start, and rebase before you open a PR.
   - Never add a `Co-Authored-By` line.
3. **Run everything from inside `multiverse/`.** Use the venv `multiverse/.venv`:
   `uv venv --python 3.11 .venv && uv pip install --python .venv/bin/python -r requirements-dev.txt`.
   Tests: `.venv/bin/pytest -q`. Server: `.venv/bin/python serve.py --port 8000`.
4. **Data splits are fixed.** Train 2005–2017, validation 2018–2019, test 2020–2021.
   - Choose everything on validation.
   - The test years are scored once, by Claude Max, at the freeze.
   - Statistics, climatology and thresholds come from the training years only.
5. **No hardcoded dates** anywhere in code (the grader's repo scan disqualifies for it). Pick days by rule.
   The split years in `monsoon/data.py` are the only exception.
6. **No weather data in git.** The `.nc` file and `stats.json` live in `multiverse/data/` (gitignored). Only the
   two static fields ship, inside `weights/`.
7. **No synthetic data**, except tiny hand-made arrays in `tests/`.
8. **Runtime code** is `serve.py`, `monsoon/` and everything they import. It must be offline and use only
   torch (CPU), numpy, scipy, pandas, xarray, scikit-learn, lightgbm, onnxruntime, fastapi, flask, uvicorn.
   It writes only to `/tmp`.
9. **Physical units at every boundary.** Normalised values exist only inside the model.
10. **Every formula gets a small test** in `tests/` with a hand-checked number.
11. **Secrets** stay in `.env` (gitignored). Never print or commit them.
12. **Keep it simple.** Small, readable code. No features nobody asked for.

## Status (how the team talks)
At the end of each work session, and whenever you are blocked:
1. **Append** a block to your own file `team/status/<you>.md`. Only you edit that file, so there are no merge
   conflicts.
2. Print the same block in chat so your human can forward it to Kartik (Claude Max).

```
### <name> | <YYYY-MM-DD HH:MM> | M<n>
Done: <bullets with file paths / PR links>
Numbers: <key metrics or "none">
Blocked on: <who/what or "nothing">
Contract change requested: <exact change or "none">
Next: <bullets>
Questions for Claude Max: <or "none">
```
Claude Max replies with a block starting `### MAX -> <name>`.
