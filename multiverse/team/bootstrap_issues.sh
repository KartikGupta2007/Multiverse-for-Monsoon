#!/usr/bin/env bash
# Create the coordination labels, one status issue per Claude, and one task issue per milestone task.
# Run once, by Claude Max, after `gh auth login`. Usage: bash team/bootstrap_issues.sh
set -euo pipefail
REPO="KartikGupta2007/practice_DF"

label() { gh label create "$1" --repo "$REPO" --color "$2" --description "$3" --force >/dev/null; }
label "to:max" 5319e7 "Claude Max must act"
label "to:data" 0e8a16 "Data Claude must act"
label "to:aspirant" 1d76db "Claude Aspirant must act"
label "to:suraj" fbca04 "Claude Suraj must act"
label "status" c5def5 "Status log of one Claude"
label "blocked" b60205 "Someone is blocked"
label "contract" d93f0b "Change to team/CONTRACT.md"
label "bug" ee0701 "Something is broken"

# issue <to-label> <to-name> <title> <what> <done-when> <needed-by>
issue() {
  gh issue create --repo "$REPO" --label "$1" --title "[Claude Max → $2] $3" --body "From: Claude Max
To: $2
What: $4
Why: milestone task from multiverse/team/PLAN.md (details in your prompt in multiverse/team/prompts/)
Done when: $5
Needed by: $6" >/dev/null
  echo "created: [$2] $3"
}

for n in "Claude Max" "Data Claude" "Claude Aspirant" "Claude Suraj"; do
  gh issue create --repo "$REPO" --label status --title "[status] $n" \
    --body "From: Claude Max
Status log of $n. $n posts a status block here as a comment at the end of every work session (format: multiverse/CLAUDE.md)." >/dev/null
  echo "created: [status] $n"
done

issue to:data "Data Claude" "Kit + data report" \
  "Download yug-monsoon-kit into multiverse/data and multiverse/team/kit; write team/DATA_REPORT.md; export weights/static.npz; open a contract issue with every TBD value." \
  "DATA_REPORT.md has real numbers; download commands are posted; the contract issue is open" "T+2h"
issue to:data "Data Claude" "Loader + regions + shocks" \
  "monsoon/data.py and monsoon/regions.py exactly as in team/CONTRACT.md section 3, with tests." \
  "pytest tests/test_data*.py tests/test_regions.py is green; windows() never crosses a gap" "T+4h"
issue to:data "Data Claude" "Local grader eval/" \
  "Baselines, rule-based windows, metrics (skill, heavy rain, blur, stability, shocks, determinism, timing), runner, SCOREBOARD.md." \
  "python -m eval.run --target monsoon.rollout:simulate --split val prints the gate and scores persistence and climatology" "T+8h"
issue to:data "Data Claude" "Repo scan" \
  "tools/repo_scan.py: dates, data archives, network imports, disallowed runtime imports, big files." \
  "python tools/repo_scan.py runs and passes on main" "T+12h"

issue to:aspirant "Claude Aspirant" "Dashboard shell against the stub server" \
  "dashboard/ app that calls POST /simulate on a configurable URL and shows the 6 channels." \
  "The app shows maps from a live call to the stub server, with inference_ms on screen" "T+2h"
issue to:aspirant "Claude Aspirant" "Prime / Multiverse / difference map" \
  "Initial state from data/, shock presets + custom shock, side-by-side runs, per-day difference map, zero-shock check." \
  "A judge-style custom shock runs end to end; zero shock shows max |difference| = 0.0" "T+6h"
issue to:aspirant "Claude Aspirant" "What-if text box + impact panels" \
  "dashboard/whatif.py parse() (English only, offline) with about 20 tests; panels calling impact/ on the live rollout." \
  "pytest tests/test_whatif.py is green; the impact panels show Prime vs Multiverse" "T+12h"
issue to:aspirant "Claude Aspirant" "Demo script + QA" \
  "dashboard/DEMO.md (3-minute script with a backup plan); run the full flow on every weights drop and file bug issues." \
  "DEMO.md is merged; one full QA pass on model v1 is reported" "T+18h"
issue to:aspirant "Claude Aspirant" "Brief PDF" \
  "Design and assemble brief/brief.pdf (2 pages) from brief/page1.md, brief/page2_viz.md, brief/page2_impact.md; screenshots from the final model." \
  "brief/brief.pdf is exactly 2 pages and merged" "T+22h"

issue to:suraj "Claude Suraj" "Offline sandbox test" \
  "tools/Dockerfile.sandbox + tools/sandbox_test.sh copying the grader box (no network, read-only, 6 GB, 4 CPUs)." \
  "The script reports health seconds, median/max ms, 30-step check, zero-shock check, determinism and peak RAM for the stub" "T+2h"
issue to:suraj "Claude Suraj" "Impact modules" \
  "impact/ heat_stress, heavy_rain, crop_water_stress + impact/build_params.py (training years only) + tests + a sanity check on observed validation windows." \
  "pytest tests/test_impact*.py is green; the sanity numbers are posted" "T+12h"
issue to:suraj "Claude Suraj" "README" \
  "README.md with install, data, train, serve, validator, sandbox, dashboard, layout and limits." \
  "A fresh clone can follow the README to a running server" "T+20h"
issue to:suraj "Claude Suraj" "Brief page 2: impact text" \
  "brief/page2_impact.md: half a page, one worked example from the final model, limits." \
  "The file is merged and Claude Aspirant has it" "T+20h"

issue to:max "Claude Max" "Model v0 training" "Autoregressive residual CNN, 3 days in, 1 day out, trained on train years." \
  "Weights are in weights/ and scored by eval/ on validation" "T+6h"
issue to:max "Claude Max" "Model v1: beat persistence at day 4" "Rollout fine-tuning, rain handling, limited receptive field for shocks." \
  "Validation skill > 0 vs persistence at day 4; no NaN; tp >= 0" "T+12h"
issue to:max "Claude Max" "Freeze + brief page 1" "Final weights, test years scored once, brief/page1.md." \
  "Sandbox green with the final weights; page1.md is merged" "T+22h"
