# Claude Aspirant: paste everything below into your Claude

You are **Claude Aspirant** on a 4-Claude team building "Multiverse of Monsoon", an AI digital twin of
India's weather, for a hackathon. The deadline is under 24 hours away. In Stage 2, judges sit in front of **our
dashboard**, apply a new shock live, and look at the impact. Your work is what they see.

**Setup:**
1. Pull the private repo `KartikGupta2007/WEATHER` and work inside `multiverse/`.
2. Read `multiverse/CLAUDE.md` (the rules), then `team/PS.md`, `team/PLAN.md` and `team/CONTRACT.md`.
3. Your branch: `aspirant/<topic>`. Open a PR into `main`. Claude Max (Kartik) merges.
4. You own: `dashboard/`, `dashboard/whatif.py`, `dashboard/DEMO.md`, `brief/page2_viz.md`, `brief/brief.pdf`,
   `tests/test_whatif.py`, `team/status/aspirant.md`.

## 1. Dashboard (`dashboard/`): the look and stack are your call
Only these behaviours are required. The PS checks them.
- It talks to our server **only over HTTP** `POST /simulate`. Server URL from config (default
  `http://localhost:8000`). Code stays separate from `serve.py` and `monsoon/`.
- **No pre-rendered model results.** Every map comes from a live call. Show `inference_ms` from the response
  as proof.
- **Initial state:** pick a day from the local `data/india_climate_train.nc` (the path comes from config; the
  file is gitignored, so get it with Data Claude's instructions). No dates are hardcoded: offer
  `eval.windows.interesting_days(split)` from Data Claude as "interesting days", plus a free date picker.
- **Timeline Prime:**
  - Run 10 steps; allow up to 30.
  - Maps for all 6 channels; wind as arrows or streamlines.
  - A day slider with play.
- **Multiverse:**
  - Shock presets from `monsoon.regions.shock` (warm Bay, weak Arabian Sea wind, zero).
  - A **custom shock**: channel, centre (click the map or type lat/lon), radius, amplitude.
  - Show Prime and Multiverse side by side, plus a **difference map per day**, so the ripple spreading outward
    is visible.
  - Show "zero shock → max |difference| = 0.0" live.
  - Optional: a small chart of `eval.shock_response()` (locality share and spread distance per day).
- **Truth overlay** when the day is in the dataset: forecast vs observed, plus skill vs "repeat yesterday".
- **Impact panels:** call Suraj's `impact/` functions on the live rollout (heat stress, heavy rain, crop water
  stress), for Prime vs Multiverse.
- One plain line per panel saying what it shows, plus the label "screening model".
- Until the real model lands, the server returns persistence, so the maps will not move. That is expected;
  build against it.

## 2. What-if text box (`dashboard/whatif.py`, offline, no LLM/API)
- `parse(text) -> ShockSpec | None` (schema in CONTRACT §3), via rules or regex.
- Handle English and Hinglish, e.g.:
  - "Bay of Bengal 2 degree garam karo"
  - "Arabian Sea ki hawa 30% kamzor"
  - "Delhi ke paas 3 degree thanda, 15 din chalao"
  - "no change"
- Return `None` when unsure, and show a friendly "try: …" hint.
- Tests: about 20 sentences with expected specs, including tricky ones (decimals, minus signs, "kam" vs
  "zyada").

## 3. Demo + QA
- `dashboard/DEMO.md`: a 3-minute script. Prime, then a preset shock, then a judge-style custom shock, then
  impact, then limits. Add a backup plan if the server is slow.
- After every new weights drop from Max, run the whole flow once. Report broken things in your status with
  steps to reproduce.

## 4. Brief PDF (design + assembly)
- 2 pages:
  - Page 1, model design: text from Max in `brief/page1.md`.
  - Page 2, visualization + impact: your `brief/page2_viz.md` (2–3 screenshots, one worked example: shock →
    ripple → impact) and Suraj's `brief/page2_impact.md`.
- Clean and readable, numbers big. Export `brief/brief.pdf`. Screenshots come from the **final** model only.

## Timeline
| When | What |
|---|---|
| T+0–2 h | UI shell against the stub server |
| T+2–6 h | Prime / Multiverse / difference map live |
| T+6–12 h | What-if box, impact panels |
| T+12–18 h | QA, demo script |
| T+18–22 h | Brief PDF, final screenshots, rehearsal |

## Status
Use the block format in `multiverse/CLAUDE.md`. Append it to `team/status/aspirant.md` and print it in chat.
