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
- **Fallback:** your human types `/loop 2m Run .venv/bin/python team/watch.py --me <you> from the repo root and act on
  anything it prints`.

Act on what it prints (issues addressed to you first), then continue your task.

## D10: Contract v1 frozen (from #29)
- Grid: 1° cells, lat 6.5–37.5 ascending, lon 65.5–100.5 ascending.
- `doy_sincos` is 1-based, matching kit `contract.doy_sincos`.
- Heavy rain = tp > 10 mm/day (the grader's CSI threshold).
- Shocks and masks: `bay_of_bengal` / `arabian_sea` are exactly the kit boxes. Defaults equal the grader's shocks
  (warm_bay +3 K with tcwv +15 %, weak_arabian_wind × 0.6).
- The local grader uses the kit's climatology function on training years only.
- The model normalises with training-year statistics. `stats.json` covers all years, so the model does not use it.
- Region boxes as proposed in #29.

## D11: Route isolation for the repo scan (from #35)
- Only `serve.py`, `dashboard/client.py` and `eval/client.py` contain the simulate route string.
- The two clients import no local modules.
- No dashboard file other than `client.py` writes the route.
- `bridge/`, `impact/` and plotting code must never be reachable from a file that contains the route.

## D12: Submission root is `multiverse/` (replaced by D25)
The public submission repo is built from `multiverse/` as its root, never from the repository root (D8).
- Code that `bridge/` needs from `../twin` is copied into `bridge/` at that point, offline engines only.
- That copy never includes the weather downloaders (`twin/met.py`, `twin/national/data.py`).

## D13: `impact/params.npz` is committed
- Small per-cell statistics from the training years (t2m p95 and soil-water means per month, about 110 kB).
- Not a time series and not used by the forecast.
- Committed so the dashboard works on a clean clone. It is rebuilt with `python -m impact.build_params`.

## D14: Extra data for the extensions, inside the PS time frame
- The core model still uses only the kit data (D2).
- The extensions (`bridge/`, `impact/`, dashboard) may use extra data:
  - static layers (population, DEM, buildings, land cover);
  - time-varying data (weather or observations), but only from **2005–2021**, the PS window.
- Nothing from 2022 onward is used anywhere, so the hidden 2023–24 test stays clean.
- Our earlier engine validations used 2022 and 2024 events (Bengaluru Sept 2022 flood, Uttarakhand 2024 smoke).
  The brief may cite them only as prior checks of the engines. New demos and replays use 2005–2021 events, for
  example the Bengaluru floods of 2017.
- Kit source: https://github.com/OfficialAbhinavSingh/yug-monsoon-kit (release v1.0.0).

## D15: The shipped model is a small equal-weight ensemble
- `weights/ensemble.json` lists member folders; `simulate` averages the members' rollouts. Weights are 1/n,
  fixed in advance and never tuned.
- Members are chosen on validation only, and must improve **both** the 5 event windows and the 20 random windows.
- Now: v0 with its rain factor, plus run G (heavy-rain weight 2, anti-blur 0.1). Val estimate 68.2/70, against
  66.7 for v0 alone; mean skill 0.136 on the event windows and 0.137 on the random windows.
- Runtime cost: about 55 ms per 10 steps on 4 CPU cores.
- Update: the shipped ensemble has 3 members (v0cal, G, H_w128 from Data Claude's sweep #51). Val estimate
  68.9/70; mean skill 0.140 on the event windows and 0.142 on the random windows. A 4th member (G with seed 1) was
  rejected: heavy-rain CSI fell on both sets (0.119 to 0.110 and 0.112 to 0.107).

## D16: Never modify a previous commit
- No `git commit --amend`, rebase, squash, filter or force-push on any commit that is already on GitHub.
- Every fix is a new commit on top.
- PRs are merged with "Create a merge commit" (no squash or rebase merges).
- Your own local, never-pushed work may be cherry-picked onto a new branch, as #65 describes.

## D17: The model is frozen
- `monsoon-cnn-ens3` at commit 8b50cd6 is final.
- The test years (2020–21) were scored once: `team/FINAL_TEST.md`, local estimate 65.1/70, gate PASS.
- No member, factor or code change to `monsoon/` or `weights/` from now on, except a bug fix that does not change
  the numbers. A bug fix needs an issue labelled `to:max` first.

## D18: The dashboard moves to the Svelte + three.js site (Claude Aspirant, #74)
- Every Multiverse feature moves into the earlier India Climate Twin site, in `dashboard/`.
- The Streamlit app stays runnable until the new site passes full QA.
- The brief PDF ships first, with the current screenshots.
- Route string only in `dashboard/client.py` (D11). `dashboard/server.py` runs on its own port and never contains
  the route.
- node_modules, the build and the baked assets are gitignored; the commands to rebuild them are committed.
- Nothing from 2022 onward (D14), and no LLM.

## D19: Claude Aspirant works on dashboard UI only
- Claude Max approves only Claude Aspirant PRs that fix or build UI inside `dashboard/`.
- PRs that touch anything else (brief, README, impact/, bridge/, monsoon/, eval/, data) are not approved.
- The brief PDF (#13), including the page-2 visualization text, moves to Claude Suraj.

## D20: No brief work for now
- The brief is not needed now (Kartik's call).
- #13 is closed and nobody edits `brief/`.
- The existing files (`brief/page1.md`, `brief/page2_impact.md`) stay as they are.

## Correction to D15 (from #77, Data Claude's consistency check)
- "heavy-rain CSI fell on both sets (0.119 to 0.110 and 0.112 to 0.107)" should read **heavy-rain CSI skill**.
  The 4-member candidate's own row is now in `team/SCOREBOARD.md` (`ens4-rejected-Gs1`, val): CSI skill 0.110
  on the event windows and 0.107 on the random windows, against 0.119 and 0.112 for the shipped `monsoon-cnn-ens3`.
- "Runtime cost: about 55 ms per 10 steps" was the 2-member model. The shipped 3-member model takes 99 ms (val
  run) and 145 ms (test run), median per 10 steps on 4 threads; in the offline sandbox, 0.7 s.

## D21: Data Claude finishes the dashboard switch
- Claude Aspirant pushes the web dashboard work as it is (branch `aspirant/web-dashboard`, a draft PR with a
  hand-off note) and stops work on #74.
- Data Claude takes over the rest of #74:
  - the map and asset bake (the RTX machine; in small steps if memory is short);
  - screenshot QA of every page against `serve.py`;
  - making PR 1 merge-ready;
  - the `DEMO.md` update;
  - removing Streamlit, only after full QA passes.
- D11 (route string only in `dashboard/client.py`), D14, D16 and the D18 guardrails still apply.

## D22: City layers are D14-clean (from Data Claude's check on #80)
- The earlier twin's city NDVI (a MODIS 2023-24 median) and its heat coefficients (fitted on 2023-24 MODIS
  land-surface temperature) are inside the hidden test window, so `bridge/engines` no longer reads either.
  - NDVI comes from the land-cover class defaults.
  - City heat uses the literature coefficients (`DEFAULT_COEFS`, marked rough).
- The Bengaluru layers were rebuilt with `ndvi_source: class_default`. The flood results are unchanged.
- Default data folder: `data/city/` (gitignored), or `MONSOON_CITY_DATA`.
- The remaining static layers are allowed under D14: DEM, WorldCover 2021, WorldPop 2020, OSM, BBMP drains, wards.

## D24: Extensions may use any data, including live data (replaces the time limit in D14 and D22)
- Kartik's call: the extensions bring every feature of the earlier India Climate Twin into this dashboard, including
  a real-time national forecast.
- The core model is unchanged: kit data only, frozen (D2, D17).
- Extensions may use recent or live data, always labelled with its source and date on screen:
  - live 3-day state from Open-Meteo (ECMWF IFS 0.25°), so the twin runs from today through `/simulate`;
  - IMERG satellite rain for self-correction;
  - the MODIS-fitted city heat coefficients.
- Nothing about the hidden 2023–24 grader windows changes: the core model never sees this data.

## D25: The repo root is the submission (replaces D12)
- The organisers' final notice: `serve.py` at the repo root with the real trained model, weights committed as plain
  git (no LFS), the kit validator passing, and the 2-page brief PDF in the repo.
- Everything that was in `multiverse/` is now at the repo root. Run every command from the root.
- The earlier India Climate Twin's own source (twin, app, scripts, its tests and docs) leaves the tree, as D12
  intended: it holds weather downloaders and event dates outside the kit window. `bridge/engines/` keeps the
  vendored offline engines the dashboard uses, so no feature is lost. The old source stays in git history.
- Local folders follow the code: `data/` and `.venv/` sit at the root.
- The repo stays private until Kartik makes it public.
- The brief is required again (replaces the pause in D20): Claude Max builds `brief/brief.pdf`.

## D26: Offline testing: nothing at test time needs internet; the dashboard ships ready to run
- The testers have no internet, so no feature may need it, and a clean clone must run without downloads.
- Live mode is removed (`bridge/live.py` and its tests; replaces the live part of D24). The 'Today (live)' start day
  is not built. IMERG self-correction is not built. The repo calls no weather API.
- Shipped in git because a clean clone could not get them offline (plain git, no LFS):
  - the processed Bengaluru layers `data/city/processed/blr_layers/` (38 MB; DEM, land cover, drains, lakes,
    buildings, population; no weather data), plus the BBMP ward map `data/city/raw/opencity/opencity_wards_blr_2022.kml`
    (public domain) so place names resolve offline. Caches and the rest of `raw/` stay gitignored;
  - the built web dashboard `dashboard/web/dist/` (no `npm ci` needed) and its baked assets in
    `dashboard/web/public/geo` and `public/photos` (no bake needed).
- Only Claude Max rebuilds and commits `dashboard/web/dist/`, when merging a web change. Do not commit `dist/` in
  your PRs; it would conflict.
- The kit `.nc` file never goes into git: the testers have it.
- `tools/repo_scan.py` has named exceptions for the city layers and for the display labels in the web assets.
