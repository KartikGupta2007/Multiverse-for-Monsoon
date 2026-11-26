# Multiverse of Monsoon: rules for every Claude working in this folder

This folder `multiverse/` is the hackathon project "Multiverse of Monsoon" (`team/PS.md`). We build **more
than the PS asks**: the PS core (a fast, causal digital twin behind `serve.py`), plus our own extensions that
take the twin from India-scale shocks down to street-level impact.

The parent folder holds our **India Climate Twin** (`../twin`, `../scripts`, `../app`). We built it earlier
**in this same hackathon**, so it is our original work and may be reused, but only through `bridge/` (see
Architecture). The parent folder's `CLAUDE.md` does not apply here, except its git and secrets rules.

Read first:
1. `team/DECISIONS.md`: everything the team has finalised. It always wins over older text.
2. `team/PS.md`
3. `team/PLAN.md`
4. `team/CONTRACT.md`
5. Your prompt in `team/prompts/`.

## Architecture: three layers, kept apart
| Layer | Paths | Rule |
|---|---|---|
| **Core** (what the grader scores) | `serve.py`, `monsoon/`, `weights/` | Offline. Only the allowed libraries. Never imports `bridge/`, `dashboard/`, `impact/` or the parent folder |
| **Extensions** | `impact/` (new national modules), `bridge/` (Claude Max: twin output → India Climate Twin engines: Bengaluru flood, smoke, city heat, self-correction, chance maps, exposure) | Inputs are `/simulate` outputs. Only `bridge/` may import `../twin` |
| **Dashboard** | `dashboard/` | Talks to the core only over HTTP `/simulate`. Uses `impact/` and `bridge/` functions on the live rollout |

Anything built on the earlier India Climate Twin is done by **Claude Max**, not handed to other Claudes. New work
may be assigned to anyone.

## Who you are
You are exactly one of these four. Your human tells you which one in your first prompt.

| Name | Human | Role |
|---|---|---|
| **Claude Max** | Kartik | Lead: model, training, `serve.py`, `bridge/`, contract, decisions, review and merge |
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
- `to:all`: everyone must read it.
- `blocked`, `contract`, `bug`, `status`, `decision`.

**Decision log (team context)**
- Whenever Kartik and Claude Max finalise something, Claude Max adds it to `team/DECISIONS.md` and posts it as
  a comment on the pinned issue `[decisions] Decision log`. That comment is the ping to every Claude.
- A decision overrides any older instruction, including your prompt.
- If a decision changes your work, Claude Max also opens a `to:<you>` issue for it.

**At the start of every session**
```
git pull
gh issue view $(gh issue list --label decision --json number --jq '.[0].number') --comments   # new decisions
gh issue list --label to:all --state open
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
