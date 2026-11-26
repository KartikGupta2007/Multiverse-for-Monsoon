# Plan: Multiverse of Monsoon (deadline < 24 h)

## Goal
- **Stage 1:** pass the gate, then score high.
  - The gate: valid output on all 8 requests, beat "repeat yesterday" at day 4, and react sensibly to at least
    one shock.
  - Points: skill at days 1, 4 and 8 (45), no blur plus causal shocks (25), clean repo (15), brief (15).
- **Stage 2:** a live dashboard where judges add a new shock, plus a clear impact story.

## Ownership (paths are relative to `multiverse/`)
| Name | Heavy / light | Owns |
|---|---|---|
| **Claude Max** (Kartik) | heavy | `serve.py`, `bridge/`, `team/DECISIONS.md`, `tests/test_bridge*.py`, `monsoon/model.py`, `monsoon/train.py`, `monsoon/rollout.py`, `weights/`, `requirements*.txt`, `CLAUDE.md`, `team/PLAN.md`, `team/bootstrap_issues.sh`, `team/CONTRACT.md`, `team/watch.py`, `brief/page1.md`, `tests/test_serve.py`, `tests/test_model*.py` |
| **Data Claude** (Shwetank) | heavy | `monsoon/data.py`, `monsoon/regions.py`, `eval/`, `tools/repo_scan.py`, `team/DATA_REPORT.md`, `team/SCOREBOARD.md`, `tests/test_data*.py`, `tests/test_regions.py`, `tests/test_eval*.py` |
| **Claude Aspirant** | light | `dashboard/` (UI is theirs to design, incl. the City zoom page, dose-response curve, sensitivity map, physics health panel), `dashboard/whatif.py`, `dashboard/DEMO.md`, `brief/page2_viz.md`, `brief/brief.pdf` (design + assembly), `tests/test_whatif.py` |
| **Claude Suraj** | light | `impact/`, `tools/sandbox_test.sh`, `tools/Dockerfile.sandbox`, `README.md`, `brief/page2_impact.md`, `tests/test_impact*.py` |

Coordination runs through GitHub issues (`CLAUDE.md` → Communication). Claude Max opens the first task issue for
every milestone task below; each Claude has a `[status] <name>` issue (label `status`).

## Extensions (USPs): bigger than the PS (`team/DECISIONS.md` D4–D7)
These start after M1 (T+6 h) and never delay the Stage 1 gate.

| USP | What the judge sees | Built by |
|---|---|---|
| India → street | A national shock, then Bengaluru flood depth, plus people and buildings affected | Max (`bridge/`), Aspirant (City zoom page) |
| Smoke on twin winds | A crop-residue or forest-fire plume carried by the rollout's winds | Max (`bridge/`), Aspirant (page) |
| City heat under a shock | Bengaluru heat map from the twin's t2m anomaly | Max (`bridge/`), Aspirant (page) |
| Self-correcting twin | Drop an observation, then OI updates the start state, then rerun | Max (`bridge/`), Aspirant (UI) |
| Chance maps | Probability of heavy rain or heatwave from a 10-member initial-condition ensemble | Max (`bridge/`), Aspirant (UI) |
| People affected (national) | Population on the 32×36 grid × hazard flags | Max (`bridge/`) |
| National impact | Heat stress, heavy rain, crop water stress | Suraj (`impact/`) |
| Dose-response curve | Shock size vs all-India response | Aspirant |
| Sensitivity map | Which region's shock moves a target most | Aspirant |
| Physics health panel | Rain ≥ 0, drift, moisture budget, live | Aspirant |
| What-if text box | Plain English → shock | Aspirant |

## Data decision
- We train **only on the provided dataset**.
  - The hidden test windows come from the same product, grid and channels, so it is the best possible match.
  - Our earlier IMD data has only 3 of the 6 channels and comes from a different source (station gauges, not
    this product), so mixing it in would teach the model the wrong distribution.
- 17 years × 365 days × 1,152 cells is plenty for a small CNN. The real risk is overfitting, not underfitting,
  and the validation split guards against it.
- Nothing from 2022 onward is ever used: the hidden test windows are 2023–24.

## The 16 gaps and their owners
| # | Gap | Owner |
|---|---|---|
| 1 | Rollout of 10+ steps (scored at days 1, 4 and 8) | Max |
| 2 | Autoregressive model: 3 days in, 1 day out, repeated | Max (Data supplies windows) |
| 3 | 6 channels + 2 static fields | Data (loader), Max (model) |
| 4 | No blur | Max (method), Data (blur metric) |
| 5 | Skill at day 4 and day 8 vs persistence / climatology | Max, measured by Data |
| 6 | Heavy-rain hits | Max, measured by Data (CSI at several thresholds) |
| 7 | Heatwave skill and flags | Max (t2m skill), Suraj (heat module) |
| 8 | Determinism (same input gives the same output) | Max, tested by Suraj (sandbox) and Data (grader) |
| 9 | Causal shocks (local first, then spreading; zero changes nothing) | Max (limited receptive field per step), Data (shocks + locality metric) |
| 10 | Physical sanity (rain ≥ 0, sane ranges) | Max, Data (ranges) |
| 11 | `serve.py`: CPU, 6 GB, 4 cores, < 5 s for 10 steps, health < 120 s | Max |
| 12 | Offline, allowed libraries only | Max, checked by Data (repo scan) and Suraj (sandbox) |
| 13 | Repo hygiene: no dates or archives, weights included, dashboard separate | Data (repo scan), all |
| 14 | Dashboard driven live by `/simulate` | Aspirant |
| 15 | Impact driven by our own rollout | Suraj (modules), Aspirant (display) |
| 16 | 2-page brief PDF | Max (page 1), Suraj + Aspirant (page 2), Aspirant (design + PDF) |

## Timeline (T = the moment prompts are handed out)
| When | Milestone | Max | Data | Aspirant | Suraj |
|---|---|---|---|---|---|
| T+0–2 h | **M0 Kit + skeleton** | `serve.py` + persistence stub merged, requirements | Kit → `data/`, `DATA_REPORT.md`, contract values | UI shell against the stub server | Sandbox script against the stub |
| T+2–6 h | **M1 Walking skeleton** | Model v0 training | `data.py`, `regions.py`, grader v1 (persistence + climatology scored) | Prime / Multiverse / difference map live | `impact/` v1 + `build_params.py` |
| T+6–12 h | **M2 Model v1** | Beats persistence at day 4 on validation | Scores every weights drop | What-if text box, impact panels | Sandbox green with real weights, README |
| T+12–18 h | **M3 Sharp + causal** | Blur, heavy rain, shock locality | Locality / blur numbers, repo scan clean | QA of the whole flow, demo script | Impact on real rollouts, impact text |
| T+18–22 h | **M4 Freeze** | Final weights, test years scored once, page 1 | Final scoreboard | Brief PDF, screenshots from the final model, rehearsal | Final sandbox run, README final |
| T+22–24 h | Buffer | Merge, final checks | – | – | – |

**Freeze rule:** after T+20 h, only bug fixes. If the model at T+18 h does not beat persistence at day 4 on
validation, ship the best version that does.

## Hand-offs (the order matters)
1. **Max → everyone (T+1 h):** `serve.py` + `monsoon/rollout.py` stub on `main`. Everyone can then run a real
   server.
2. **Data → Max (T+2 h):** `DATA_REPORT.md` + contract values. Then `monsoon/data.py`, which Max needs for
   training.
3. **Data → Aspirant / Suraj:** `monsoon/regions.py` (masks + shocks), `eval.windows.interesting_days()`.
4. **Max → Data / Suraj / Aspirant:** each new `weights/` drop. Data scores it, Suraj sandboxes it, Aspirant
   QAs it.
