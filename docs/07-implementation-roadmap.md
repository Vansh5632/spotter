# 07 — Implementation roadmap and agent handoffs

**Status:** suggested development order based on approved planning. No implementation task is marked done. Agents should use this roadmap to create their own granular task plan, confirm repository state, and document any blockers. The plan is not the code or proof of completed work.

## A. Recommended vertical slices

| Step | Work package | Dependencies | Exit criteria |
|---|---|---|---|
| P0 | Repo scaffolding and feasibility checks | Original PDF + docs | Monorepo initialized; pinned runtime/dependencies; local compose skeleton; provider sample/entitlements or explicit blockers; sanitized fixtures; map raster replacement prototype |
| P1 | Pure core algorithm | P0 DTOs | Unit/geometry/threshold/ranking tests including synthetic A/B/C example pass; algorithm works without external calls/DB |
| P2 | Provider adapters | P0 API contracts, P1 normalized structures | TomTom geocoding/route/ETA progress, Open-Meteo units and ETA matching normalized; provider failures/mocks tested; real smoke tests only where credentials available |
| P3 | Journey orchestration + DB + REST | P1, P2 | PostgreSQL schema/migrations, five planned endpoints (heatmap endpoint completed P5), authorized snapshot retrieval, route results/risks/recommendations using mocks end-to-end |
| P4 | React journey UI and map | P0, DTO/API contract agreement | Original dashboard, input validation, route cards/risk distribution, route/checkpoint layers and popup, mobile/accessibility; fixtures until API available |
| P5 | Corridor weather visualization | P2 and P4 map foundation | Independent grid/cached frames, correct raster geography, Wind/Rain/Snow + 0–48 slider, consistent unit legend, no rerank or network call per tick |
| P6 | Integration, hardening and performance | P3–P5 | Live-provider demo (if authorized), full QA, validation/failure states, quotas/cache/p95 metrics, no regressions |
| P7 | One-host deployment and delivery | Verified P6 | CI passes, one EC2 Compose deployment verified, safe config, hosted URL, README/assumptions/test evidence, Loom 5–10 min |

Phases may be refined; do not begin unrelated features. Work on UI with synthetic fixtures while backend data contracts stabilize, but do not silently diverge from actual response shape.

## B. Proposed agent workstreams and ownership

Use these as handoff boundaries if the owner assigns different coding agents. No agent has been launched by this documentation.

| Workstream | Owns | Contract with others |
|---|---|---|
| Foundation / coordinator | Root monorepo, dependency choices, AGENTS.md, decisions, CI scaffolding, API schema agreement | Review merge boundaries; ensure build and shared definitions agree; coordinate provider preflight |
| Core backend | backend/apps/risk, routing/checkpoints, pure DTOs/units, core tests | Accept normalized route/weather values; return explainable scores and summaries; use doc 02 fixture |
| Integration + persistence | routing/weather providers, journeys, orchestrator, models/migrations, serializers, REST | Maintain normalized schema/endpoint fixtures, provider terms, DB/cache behavior, response warnings |
| Frontend | frontend/src features, UI design, map route layers, form, popup, state | Consume agreed API DTOs via mock then live backend; no duplicate risk logic; API changes coordinated |
| Heatmap / performance | backend/apps/heatmap and frontend weather layer files (coordinate ownership) | Consume corridor routes and Open-Meteo forecasts, agree compact 49-frame contract, benchmark smoothness and bounded memory |
| QA / DevOps | Tests not owned above, validation matrix, CI, infrastructure/compose scripts, release | Coordinate migrations, secrets/config, test fixture route and no eligible paths, deployment approvals |

If the owner uses multiple agents concurrently, assign disjoint files where possible. Do not independently revise shared DTOs, thresholds, package manifests, root Compose or workflow files without coordination. Pin interfaces and document any agreed revision before consumers change.

Suggested agent handoff template:
```text
Task and requirements covered:
Inputs / outputs / public contract:
Changed files:
Implementation details and approved decisions:
Tests run, exact outcomes (including failures):
Remaining risks or blocked items:
Next dependency / handoff:
```

## C. Contract-first and test-first priorities

1. Freeze domain enums, units, timestamp formats, known-unknown semantics, ordered route comparison tuple.
2. Test algorithm thresholds and endpoint cases before external integrations. Verify fixture scores and eligibility.
3. Validate provider sample responses/terms and schema adapter behavior. Resolve open provider/time/geometry issues in doc 08 before live rollout.
4. Expose fixture JSON through a test server or mocked fetch for frontend; never present it as a live forecast.
5. Implement and verify one complete evaluate journey path before adding elaborate styling.
6. Add heatmap independently; compare geographic/time references with route forecast data while retaining distinct time semantics.
7. Profile on real browsers and typical long routes; preserve sample interval and correctness when optimizing.

## D. Release acceptance mapped to rubric

| Assignment assessment | Evidence needed |
|---|---|
| 40% route/weather/risk/recommendation | Real available routes, valid checkpoints/ETAs, exact boundary tests, complete fixture, unavailable/blocked route behavior, recommendation explanation |
| 40% UI/map/heatmap | Original usable dashboard, all routes/checkpoints and actual risk colors, 0–48 timeline independent of recommendation, measured smoothness and accessible controls, responsive/error states |
| 15% code quality | Modular typed contract, provider-independent algorithm, tests, clear constraints, reproducible setup and code style |
| 5% documentation and walkthrough | README, doc assumptions, actual test reports, hosted URL and 5–10 min Loom walkthrough |

## E. Final agent checklist

- [ ] Read AGENTS.md and source PDF.
- [ ] Complete P0 provider feasibility and contract decisions or obtain owner-approved fallback.
- [ ] Implement exact agreed algorithm with pure deterministic tests.
- [ ] Implement valid normalized real data and persistence.
- [ ] Deliver usable responsive original UI and 49-frame forecast heatmap.
- [ ] Verify full E2E workflow, failures, freshness, access control and actual benchmark results.
- [ ] Deploy only on one approved EC2 host with persistent DB volume and safe HTTPS access.
- [ ] Create repo README, disclose decisions/limits, provide working hosted URL and Loom video.

No actual development, deployment or walkthrough has been done in planning, and this checklist remains unchecked.
