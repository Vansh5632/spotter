# 07 — Implementation roadmap

**Status:** sequencing history. Local implementation of P0–P6 is done. The P7 application is live. Submission still requires the walkthrough.

## What shipped

| Step | Work package | Local outcome |
|---|---|---|
| P0 | Repo scaffolding and feasibility checks | Monorepo, lockfiles, Compose, CI, TomTom Maps v1 samples |
| P1 | Pure core algorithm | Deterministic tests, including the synthetic A/B/C example |
| P2 | Provider adapters | TomTom search/routing and Open-Meteo matching, with mocked and recorded live samples |
| P3 | Journey orchestration, DB and REST | PostgreSQL snapshots, session retrieval, live evaluation |
| P4 | React journey UI and map | Original dashboard, route comparison, MapTiler map and diagram fallback |
| P5 | Corridor weather visualization | Independent 49-frame overlay; slider does not rerank routes |
| P6 | Integration, hardening and performance | Local QA, measurements, production Compose build, backup/restore drill |

## What remains

| Step | Work package | Remaining evidence |
|---|---|---|
| P7 | One-host deployment and delivery | Provider rights, Loom 5–10 min |

## Release acceptance mapped to rubric

| Assignment assessment | Evidence needed |
|---|---|
| 40% route/weather/risk/recommendation | Real available routes, valid checkpoints/ETAs, exact boundary tests, complete fixture, unavailable/blocked route behavior, recommendation explanation |
| 40% UI/map/heatmap | Original usable dashboard, all routes/checkpoints and actual risk colors, 0–48 timeline independent of recommendation, measured smoothness and accessible controls, responsive/error states |
| 15% code quality | Modular typed contract, provider-independent algorithm, tests, clear constraints, reproducible setup and code style |
| 5% documentation and walkthrough | README, assumptions, actual test reports, hosted URL and 5–10 min Loom walkthrough |

The [hosted app](https://spotter-assignment.vansh.si/) and [release evidence](release.md) are available. The Loom walkthrough is outstanding.
