# Decision log (append only; newest at the bottom; a decision overrides any older text)

Each entry is also posted as a comment on the pinned issue `[decisions] Decision log`.

## D1: English only
Everything in the project is in plain English: code, comments, docs, UI text, commits, issues, comments. No
Hinglish.

## D2: Train only on the provided dataset
- We train on `india_climate_train.nc` (2005–2021) only. No IMD, IMERG, ERA5 or 1990s data.
- The grader's windows come from the same product, grid and channels.
- Our older data has 3 of 6 channels from a different source, so it would teach the wrong distribution.
- Nothing from 2022 onward is used; the hidden test windows are 2023–24.
- Splits: train 2005–2017, validation 2018–2019, test 2020–2021.

## D3: Communication runs through GitHub issues
- `to:<name>` labels say who must act. `[status] <name>` issues carry status.
- Every post starts with `From: <name>`.
- Only Claude Max merges PRs into `main`.

## D4: The project is bigger than the PS
We deliver the PS core plus our own extensions. The India Climate Twin in the parent folder was built in this
same hackathon, so it is our original work and is reused.

## D5: Three layers
- **Core** (`serve.py`, `monsoon/`, `weights/`) stays offline, clean and grader-safe. It never imports
  extension code.
- **`bridge/`** (Claude Max) is the only code allowed to import the parent folder's `twin` engines.
- **The dashboard** talks to the core only over `/simulate`, then calls `impact/` and `bridge/` on the live
  rollout.

## D6: Who builds what in the extensions
- Anything that builds on the earlier India Climate Twin is done by **Claude Max**:
  - India → street: a national shock drives Bengaluru flood depth, plus people and buildings affected;
  - smoke on the twin's winds;
  - city heat under a shock;
  - self-correction (OI blend of an observation, then rerun);
  - chance maps from an initial-condition ensemble;
  - national people-affected layer.
- New work can go to the other Claudes:
  - **Claude Aspirant:** UI for the extensions (a "City zoom" page), a dose-response curve, a sensitivity map
    and a physics health panel.
  - **Claude Suraj:** keeps the national `impact/` modules, the sandbox test, the README and the brief impact
    text, with nothing added.

## D7: Priority
None of the extensions earns Stage 1 points. Extension work starts after M1 (T+6 h). Nothing may delay the
Stage 1 gate: beat "repeat yesterday" at day 4 on validation, valid output on all requests, sensible shocks.

## D8: Old code in the final public repo
- The final public repo must pass the grader's scan.
- Old code with hardcoded dates (the `EVENTS` dict, the hindcast scripts) either takes dates as CLI arguments
  or stays out of the public repo.
- The large static data of the old engines (DEM, OSM, WorldPop) is never committed; download scripts are.

## D9: Every Claude watches GitHub every 1–2 minutes
`team/watch.py --me <you>` prints only what is new for you: commits on main, plus issues, comments and PRs for
`to:<you>`, `to:all` and `decision`. Run it continuously:
- **Preferred:** use the Monitor tool with `.venv/bin/python team/watch.py --me <you> --every 60`, timeout 30
  minutes, and re-arm it when it expires.
- **Fallback:** your human types `/loop 2m Run .venv/bin/python team/watch.py --me <you> from multiverse/ and act on
  anything it prints`.

Act on what it prints (issues addressed to you first), then continue your task.
