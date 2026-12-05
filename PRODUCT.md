# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users
Primary: recruiters and engineers who land on the GitHub repo and judge the team's skill in under a minute. They
skim, look at the visuals, and check that the project is real, working and well built. Secondary (not designed for
first): climate and ML researchers, open-source contributors.

## Product Purpose
Twinsoon (formerly "Multiverse of Monsoon", a hackathon project, now continued as open source) is a causal digital
twin of India's weather. A small PyTorch CNN ensemble rolls India's weather forward day by day from three observed
days (Timeline Prime), then runs again with one shock, such as a warmer Bay of Bengal (the Multiverse). The
difference is the shock's own footprint, which the dashboard follows down to heat, crops and Bengaluru street floods.
Success for the README: a visitor stars the repo and runs it locally.

## Positioning
Counterfactual ("what if") weather for India that runs live, offline, on a laptop CPU in about 0.1 s per 10-day
forecast, with the shock's spread shown to be local and causal, and carried from a 1° national grid down to a 30 m
city flood engine.

## Operating Context
Visitors read the README on github.com in light or dark mode, mostly on a laptop. GitHub markdown only: images
(SVG, PNG, GIF), a small HTML subset (p/div align, picture, details, table, sub/sup), no CSS, no scripts. Animated
SVG through img works.

## Capabilities and Constraints
- Model server `serve.py` (`/health`, `/simulate`), dashboard (Svelte + three.js, FastAPI backend), 12 pages.
- Weights, built site and Bengaluru city layers ship in git; weather data comes from the yug-monsoon-kit release.
- Python 3.11, uv. Apache-2.0.
- No hosted demo exists. No paper, no DOI.

## Brand Commitments
- Name: Twinsoon. Terms "Timeline Prime" and "the Multiverse" stay as the names of the two runs.
- The dashboard's visual identity: deep teal #07303a, teal #0f7f8a, mist #8fb0b6, saffron #f3a712, font Anek.
- The mark: a monsoon drop, left half solid (what happened), right half saffron contour lines drawn from the twin's
  real rain response (tools/brand/).
- Must not read as a generic AI-made repo (emoji bullet lists, badge walls) or as an academic paper.

## Evidence on Hand
- Test-year metrics (2020-2021) and charts: README "How good is it", docs/img/chart_*.png.
- Dashboard screenshots: docs/img/*.jpg (they still show the old name).
- Real model output for visuals: assets/brand/field.npz (rain response, days 1-10, warm Bay of Bengal).
- 4 contributors; 0 stars; no users, testimonials or press. Never invent any.

## Product Principles
1. Show the twin working before explaining it.
2. Every number is a real, reproducible result on unseen years.
3. Honest about limits, but limits are not the opening.
4. India first: the monsoon, the map and the city are the subject, not decoration.
