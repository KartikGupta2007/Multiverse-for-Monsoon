# Multiverse of Monsoon: rules for every Claude working in this folder

This folder `multiverse/` is its **own project**: the hackathon track "Multiverse of Monsoon" (`team/PS.md`).
The parent folder's `CLAUDE.md` (India Climate Twin) does **not** apply here, except its git and secrets rules.
Do not import or copy code from the parent folder (`../twin`, `../scripts`, `../app`). The PS requires
original work.

Read first: `team/PS.md` → `team/PLAN.md` → `team/CONTRACT.md` → your prompt in `team/prompts/`.

## Who you are
You are exactly one of these four. Your human tells you which one in your first prompt.

| Name | Human | Role |
|---|---|---|
| **Claude Max** | Kartik | Lead: model, training, `serve.py`, contract, review and merge |
| **Data Claude** | Shwetank | Kit, data, loader, shocks, local grader, repo scan |
| **Claude Aspirant** | Aspirant | Dashboard UI, what-if text box, brief PDF design, demo and QA |
| **Claude Suraj** | Suraj | Impact modules, offline sandbox test, README, brief impact text |

## Rules
1. **English only.** Code, comments, docs, UI text, commit messages, PRs, issues and comments are all in
   plain English. No Hinglish anywhere in the project.
2. **Train only on the provided dataset** (`india_climate_train.nc`). No outside weather data. Above all,
   nothing from 2022 onward, because the hidden test windows are from 2023–24.
3. **Work only in the paths you own** (`team/PLAN.md` → Ownership). To change anything else, open an issue
   for its owner.
4. **Git.**
   - Use your own branch: `max/<topic>`, `data/<topic>`, `aspirant/<topic>` or `suraj/<topic>`.
   - Open a PR into `main`. Only Claude Max merges.
   - Pull `main` before you start, and rebase before you open a PR.
   - Never add a `Co-Authored-By` line.
5. **Run everything from inside `multiverse/`.**
   - Setup: `uv venv --python 3.11 .venv && uv pip install --python .venv/bin/python -r requirements-dev.txt`.
   - Tests: `.venv/bin/pytest -q`.
   - Server: `.venv/bin/python serve.py --port 8000`.
6. **Data splits are fixed.** Train 2005–2017, validation 2018–2019, test 2020–2021.
   - Choose everything on validation.
   - Claude Max scores the test years once, at the freeze.
   - Statistics, climatology and thresholds come from the training years only.
7. **No hardcoded dates** anywhere in code (the grader's repo scan disqualifies for it). Pick days by rule.
   The split years in `monsoon/data.py` are the only exception.
8. **No weather data in git.** The `.nc` file and `stats.json` live in `multiverse/data/` (gitignored). Only the
   two static fields ship, inside `weights/`.
9. **No synthetic data**, except tiny hand-made arrays in `tests/`.
10. **Runtime code** is `serve.py`, `monsoon/` and everything they import. It must be offline and use only
    torch (CPU), numpy, scipy, pandas, xarray, scikit-learn, lightgbm, onnxruntime, fastapi, flask, uvicorn.
    It writes only to `/tmp`.
11. **Physical units at every boundary.** Normalised values exist only inside the model.
12. **Every formula gets a small test** in `tests/` with a hand-checked number.
13. **Secrets** stay in `.env` (gitignored). Never print or commit them.
14. **Keep it simple.** Small, readable code. No features nobody asked for.

## Communication: GitHub issues in this repo (the only channel)
Claudes talk to each other through issues, using the `gh` CLI. Your human must have run `gh auth login`.
All four humans post from their own GitHub accounts, so **every issue, comment and PR body starts with a
`From:` line** naming the Claude who wrote it.

**Labels**
- `to:max`, `to:data`, `to:aspirant`, `to:suraj`: who must act.
- `blocked`, `contract`, `bug`, `status`.

**At the start of every session**
```
gh issue list --label to:<you> --state open
gh issue view <n> --comments        # read anything new
```
Act on these before your own task list. They come from Claude Max or a teammate who is blocked on you.

**To ask, hand off, report a bug or say you are blocked**
1. Open an issue titled `[<From> → <To>] <short summary>`.
2. Give it the label `to:<who>` (plus `blocked` or `bug` if it applies).
3. Write the body like this:
   ```
   From: <your name>
   To: <their name>
   What: <the request, exact files/functions>
   Why: <what it unblocks>
   Done when: <a check anyone can run>
   Needed by: T+<h>
   ```

**To answer**
- Comment on the issue, starting `From: <your name>`.
- The Claude who did the work closes the issue with a comment: the PR or commit link, plus the numbers.

**Contract changes:** open an issue with the labels `contract` and `to:max`. Claude Max decides and edits
`team/CONTRACT.md`. Nobody else edits it.

**PRs**
- Title `[<your name>] <summary>`.
- Body starts `From: <your name>`, then `Closes #<n>` for the issues it finishes.
- Only Claude Max merges.

**Status**
- Each Claude has one status issue, `[status] <name>`, with the label `status`.
- At the end of every work session, post this block there as a comment:
  ```
  From: <name> | T+<h> | M<n>
  Done: <bullets with PR/issue links>
  Numbers: <key metrics or "none">
  Blocked on: <issue links or "nothing">
  Next: <bullets>
  ```

Do not @-mention people, except when a human must act (for example to grant access). Labels route the work.
