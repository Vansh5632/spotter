# Spotter weather-aware truck routing implementation plan

## Phase 1 — Repository foundation and API contract

The master prompt's Phase 1 covers the repository and contract work in P0. The owner reviews this gate before Phase 2A and 2B. The example is a fixed contract fixture and the only implemented HTTP endpoint is health.

- [x] Initialize Git, protect local credentials, lock dependencies and configure automated checks.
- [x] Define the versioned API and validate the shared three-route example against it.
- [x] Start PostgreSQL, Django REST Framework and React in local Compose. Verify database readiness and API proxying.
- [x] Verify the browser preview and check that the production build excludes the example.
- [x] Run linting, formatting, strict type checks, tests and the frontend build. Document setup and results.

**Phase 1 verification** — The [local setup and check commands](README.md#development-checks) passed with Django 5.2.20, DRF 3.16.1, PostgreSQL 17.11 and Node 22.23.4. Direct and proxied health requests returned HTTP 200. All nine Pytest cases and the React test passed. Chromium displayed the three routes at 1440 × 900 and 390 × 844 with no horizontal overflow or external calls. GitHub Actions is configured and the checks ran locally.

**Skills** — Applied `python-design-patterns` to isolate readiness from the domain, `python-code-style` for Ruff and strict mypy, and `openapi-spec-generation` for the versioned contract and schema checks. Used `systematic-debugging` and `verification-before-completion` to isolate the host's ROS plugin, fix the test pairing and rerun the checks in Compose. `api-design-principles` was unavailable. The project API document and OpenAPI guidance supplied the design rules.

**Review point** — The shared example uses illustrative coordinates and the exact checkpoint readings in doc 02. Phase 2A will implement the algorithm against this fixture. Phase 2B will build the actual form and interactive map. The MapTiler key is pending. The forecast matching, duplicate normalization and precision proposals remain open for review.

## Phase 2 — Deterministic evaluation and interactive map

- [x] Test checkpoint placement, timing interpolation, UTC conversion, load rules, risk miles and ranking independently of Django.
- [x] Connect a development-only POST endpoint to the synthetic road, timing and weather inputs. Validate the returned journey against the Phase 1 contract and expected results.
- [x] Submit the form, inspect the recommendation and select excluded routes and checkpoints on the map. Verify MapTiler and the fallback in a browser.
- [x] Run the full checks and inspect the production build for development data and credentials.

**Phase 2 verification** — 124 backend tests and 3 React tests passed with linting, formatting, type checks and the build. The development endpoint calculated B as the winner and excluded C. Chromium verified the live MapTiler basemap at 1440 × 900 and 390 × 844, then exercised the fallback with tiles blocked. Changing cargo to zero made C eligible. Changing spacing to 10 miles exposed missing weather and no eligible winner. The example uses illustrative geometry in southern England with the original times and weather.

**Skills** — Django Expert, Django TDD, Python design, typing, testing and error handling guided the pure algorithm and preview endpoint. UI UX Pro Max, frontend-design, React best practices and composition, shadcn and web design guidelines guided the interface and browser review. The unavailable `impeccable` and `tailwind-design-system` skills were replaced by the approved design document and browser review.

## Phase 3 — Live evaluation and session-scoped persistence

- [x] Implement and test provider normalization, weather matching, duplicate paths and request failure handling.
- [x] Add PostgreSQL migrations, cache expiry, session isolation and retrieval under the permitted storage policy.
- [x] Connect the live trip form and verify a real Chicago–Detroit journey. Run all checks before the overlay.

**Phase 3 verification** — Chromium submitted Chicago to Detroit on 30 December 2026 at 02:38 Chicago time with 45,000 lb and 25-mile spacing. HTTP 201 returned 13, 14 and 15 checkpoints, all Low. A won by duration, 1,079 seconds faster than B. All three arrival times and segment totals reconciled. The browser rendered live MapTiler routes. PostgreSQL tests verified rollback, CSRF, session isolation, permitted full snapshots with synthetic data, expiry and partial outages. 193 backend tests and 7 React tests passed. Lint, format, type and build checks passed. The SDK is a separate large chunk.

**Skills** — Django Expert and Django Security guided session ownership and CSRF. Python Resilience and Error Handling Patterns guided timeouts, retries and sanitized responses. PostgreSQL Table Design, Supabase Postgres Best Practices and SQL Optimization Patterns guided indexes, bulk writes and prefetch. The unavailable `database-migration` skill was replaced by Django migration checks.

**Retention** — Until the account terms are confirmed, only derived summaries are stored. Full route retrieval requires explicit permission. The live API signals this with `snapshot_available`. The forecast cache uses a provisional 15-minute TTL. Production verification remains pending.

## Phase 4 — Corridor forecast

- [x] Generate a bounded grid from all route paths and fetch 49 UTC frames independently.
- [x] Render the three measurement layers with a local slider and consistent legends.
- [x] Verify missing data, geographic alignment, browser responsiveness and uninterrupted recommendations.

**Implementation** — `backend/heatmap.py` buffers the projected route union in Web Mercator. The radius is the larger of 10 km at the center latitude and 1/32 of the longest projected extent. Sampling starts at 4 km or coarser, targets about 300 active cells and caps the grid at 400 active and 4,096 total cells. A single raster excludes antimeridian crossings and latitudes beyond ±85.0511°. The journey migration stores only the derived grid for this feature. The session-scoped API caches complete forecasts for 15 minutes. Hour zero is the UTC hour containing evaluation. `Forecast.tsx` reuses one image source under the route lines.

**Verification** — Compose Pytest (219), Vitest (11), Django checks, migration check, Ruff, mypy, ESLint, Prettier, TypeScript and Vite build passed. Live Chicago–Detroit returned 49 frames for 306 cells in a 42 × 18 grid. The first completed download took 9.56 s with one upstream retry. Cache hits took 77 and 108 ms. Chromium at 1440 × 900 and 390 × 844 showed the overlay and route results. All 49 offsets and three layers produced zero additional API calls and unchanged route comparisons. Two animation frame intervals per slider update gave 55.6/89.8 ms and 48.1/136.7 ms p50/p95 on software rendering. The second p95 exceeded the 100 ms target.

**Skills** — Python resilience and testing patterns for provider failures and cache expiry, React best practices for local slider state and the web design guidelines for keyboard controls and responsive layout. Impeccable was unavailable. Next phase covers production review and performance.

## Phase 5 — Production quality review

- [x] Review risk, provider errors, input limits, session isolation and query patterns. Exercise the regressions before and after corrections.
- [x] Verify desktop and mobile journeys, keyboard operation, independent forecast rendering and error recovery.
- [x] Run the local quality checks, dependency audits and [performance measurements](docs/performance-results.md).

**Changes** — `backend/risk.py` and `evaluation.py` preserve missing data alongside a known No Travel condition and explain differences hidden by rounding. The provider adapters retain earlier successful batches during an outage and handle malformed geometry, invalid timing and broken responses. The journey API rejects oversized bodies. DRF 3.18.3 resolves the five reported advisories. Added the benchmark, Playwright tests and CI steps.

**Verification** — 226 Pytest cases, 11 Vitest cases, both Playwright viewports, Django checks, migration consistency, Ruff, mypy, ESLint, Prettier, TypeScript and Vite passed locally. Python runtime and npm audits reported zero known vulnerabilities. The live slider's slower run exceeded the p95 target. Production measurements remain pending.

**Skills** — Code Review Excellence guided the review. Systematic Debugging and Verification Before Completion guided regression reproduction and reruns. Django Security guided request and session checks. Web Design Guidelines guided keyboard and responsive review. Playwright, Lighthouse and dependency audits covered the unavailable `webapp-testing`, `impeccable` and `insecure-defaults` skills. Next phase prepares the single-host release.

## Phase 6 — Single-host release preparation

- [x] Build production images, configure secure same-origin access and run migrations, health checks and shared throttling.
- [x] Verify an isolated local release, database recreation and backup restoration.
- [x] Document deployment, API use, limitations and the walkthrough in the [release guide](docs/release.md).
- [ ] Confirm rights and obtain authorization for EC2, DNS and TLS. Verify the hosted journey, provider usage and [production cache](docs/06-deployment-and-monorepo.md#production-forecast-cache-verification).

**Changes** — `docker-compose.yml`, `backend/Dockerfile`, production Django settings, Nginx configuration, deployment and backup scripts, environment template and provider credits. The production network publishes only Nginx. Gunicorn runs as a nonroot user. The release uses host-only HSTS and PostgreSQL for the shared rate counters.

**Verification** — Compose built and started all three services on loopback. TLS, redirect, static assets, gzip, CSRF, invalid host, payload limits, shared heatmap throttling, health and preview exclusion passed. A synthetic session survived database recreation and was restored into a separate database. The release script ran again with no pending migrations. The final run passed 232 backend tests, 11 frontend tests, lint, formatting, type checks and the build. Playwright exercised desktop and mobile against both builds with intercepted providers. One dev mobile run used the diagram. A separate run rendered the geographic overlay at both sizes. Django's deployment check reported W005 and W021 for the host-only HSTS policy. Python runtime and npm scans reported zero known vulnerabilities.

**Skills** — Django Security guided secure proxy and cookie settings. Verification Before Completion guided the local release, restart, recovery and browser checks. Public deployment, cache expiry on the host and the recording await an approved target.

## Original starting point

The working folder contains the original assessment, project instructions, README, eight planning documents and [TomTom feasibility checks](TOMTOM_PREFLIGHT.md). There is no Git history, application code, dependency lockfile, database schema, application test suite, deployment configuration or CI workflow. P0 has started with provider checks. Owners are roles for assignment, and one developer can cover multiple roles.

The [assignment](reference/fs-assessment-spotter.pdf) governs explicit requirements. The [project instructions](AGENTS.md), [algorithm](docs/02-core-algorithm.md) and [decision log](docs/08-decisions-and-references.md) govern approved details. The [roadmap](docs/07-implementation-roadmap.md) guides sequencing. Report conflicts for owner resolution before implementing the affected behavior. Keep the source documents as the baseline and record any approved clarifications with their evidence.

## What the driver should experience

The driver selects two resolved places, a departure in the origin's local time and cargo weight in pounds. They can choose 10, 25 or 50 miles between checkpoints. The default is 25 miles. They receive up to three distinct truck routes, with each route's arrival time, weather exposure in miles and an explanation of the recommendation. A driver can inspect an excluded route and see precisely which checkpoint or restriction made it ineligible.

Two views of weather answer different questions. The route evaluation asks what the truck is expected to encounter when it reaches each checkpoint. The corridor map shows predicted conditions across the area at one shared forecast time. Moving through hours 0–48 changes the overlay only. The app describes an assessment-specific decision aid. Conditions between samples, forecast uncertainty and incomplete truck restriction coverage limit what it can establish.

## Fixed behavior and acceptance example

Use [requirements IN-01–03 and OUT-01–08](docs/01-requirements.md) and the [exact rules](docs/02-core-algorithm.md) as the test specification.

1. Request a primary truck route and two alternatives. Disclose fewer distinct results and handle zero routes explicitly. Keep cargo weight separate from gross vehicle weight.
2. For distance D and spacing Δ, use ceil(D/Δ) + 1 checkpoints, including both endpoints once. Place each point at min(i × Δ, D) along the road. Interpolate elapsed seconds between cumulative distance/time anchors and add to UTC departure. Use geometric length through intervening vertices for sparse anchors. Preserve provider totals. Missing timing makes evaluation incomplete.
3. Match weather to each location and ETA. Normalize 10 m wind to mph, rain plus showers to inches/hour and fresh snowfall depth to inches/hour from response metadata. Compare unrounded values. Preserve provenance, validity, retrieval and issuance when available.
4. Apply load escalation to wind alone. At 55 mph or more any load gives No Travel. At 45 to below 55 mph, over 30,000 lb gives No Travel. At 35 to below 45 mph, over 40,000 lb gives Severe. Exact weight thresholds do not trigger escalation. Use the highest applicable risk.
5. At checkpoints and on segments, known No Travel takes precedence over Unknown, then take the highest remaining risk. Each segment follows the road and takes the worse endpoint. Count each mile once. Average the 1–5 scores weighted by actual segment length. An Unknown checkpoint makes the mean null even if adjacent No Travel segments mask it in the mileage totals.
6. Exclude any route with No Travel, incomplete data or a known restriction. Preserve every exclusion reason. Compare eligible routes by ascending Severe miles, High miles, mean risk and duration, in that order. Stop at the first difference. Return every tied winner or an empty recommendation when none qualify.

| Risk | Score | Wind mph | Rain in/hr | Snow in/hr |
|---|---:|---|---|---|
| Low | 1 | [0, 25) | [0, 0.10) | [0, 0.5) |
| Moderate | 2 | [25, 35) | [0.10, 0.25) | [0.5, 1) |
| High | 3 | [35, 45) | [0.25, 0.50) | [1, 2) |
| Severe | 4 | [45, 55) | [0.50, 1.00] | [2, 3] |
| No Travel | 5 | ≥55 | >1.00 | >3 |
| Unknown | null | Invalid or missing | Invalid or missing | Invalid or missing |

Use the synthetic 08:00 departure, 45,000 lb and 25-mile example in doc 02 §10 across core tests, API fixtures and browser tests. At 40 mph, A's load escalates wind to Severe. At 48 mph, C's load triggers No Travel.

| Route | Miles | Minutes | Low / Moderate / High / Severe / No Travel / Unknown miles | Mean | Result |
|---|---:|---:|---|---:|---|
| A | 100 | 120 | 0 / 0 / 50 / 50 / 0 / 0 | 3.50 | Eligible |
| B | 125 | 150 | 25 / 50 / 50 / 0 / 0 / 0 | 2.20 | Recommended |
| C | 75 | 90 | 25 / 0 / 0 / 0 / 50 / 0 | 3.6667… | Excluded |

B wins at the first comparison because it has zero Severe miles against A's 50. C's shortest duration cannot override its exclusion. Add separate fixtures where each later criterion decides the winner, since this example alone cannot prove the full ordering.

## Ownership and dependencies

| Role | Responsibility | Handoff |
|---|---|---|
| Foundation coordinator | Repository, shared contracts, dependency locks, decisions and provider preflight | Versioned domain and HTTP fixtures for all consumers |
| Core backend | Units, route progress, checkpoints, risk, aggregation and ranking | Deterministic functions and expected results for integration |
| Integration and persistence | TomTom, Open-Meteo, Django orchestration, REST, PostgreSQL and cache | Normalized data, session-scoped snapshots and API responses |
| Frontend | Form, journey state, comparison, map, checkpoint details and accessibility | Persistent map and working fixture UI for heatmap integration |
| Heatmap and performance | Corridor/grid service, frame contract and frontend weather layers | Georeferenced overlay and measured browser performance |
| QA and DevOps | Compose, CI, cross-system tests, deployment and release evidence | Reproducible build, verified hosted app and submission package |

The coordinator owns changes to shared DTOs and root manifests. QA and DevOps own Compose and workflows. The frontend owner controls the map lifecycle and layer order. The heatmap owner controls the weather layer and its data. Each role owns its component tests. The project owner decides material changes, access and spending.

**Critical path** — P0 → P1 → P2 → P3 → P5 → P6 → P7. P4 can start after the P0 contract and fixture handoff. P2 provider probes can overlap P1. P5 needs the P2 weather adapter, P4 map and P3 journey access for integration. P6 requires all three user-facing paths to work together. A blocked provider check permits fixture work but blocks claims of live readiness.

## Work packages and completion checks

### P0 — Establish the repository and verify feasibility

**Owners** — Foundation coordinator with Integration, Frontend and QA. **Depends on** — supplied documents.

- Initialize one Git repository here. Establish the [monorepo layout](docs/06-deployment-and-monorepo.md) with independent frontend and backend dependencies, infrastructure, root Compose files, CI, ignore rules and placeholder environment templates. Select compatible stable versions and lock them. Keep the original PDF and instructions available.
- Set up a local three-service skeleton and reproducible build checks. Use React, TypeScript and Vite, Django REST Framework and PostgreSQL. Confirm the API path reaches Django and database readiness precedes migrations.
- Freeze the [domain and API contract](docs/03-architecture-and-api.md) with the consumer teams. Define opaque IDs, GeoJSON longitude then latitude, meters and seconds, timezone-aware UTC, explicit display units, nullable values, all six risk states, overlapping exclusion reasons, tie lists and warnings. Agree a compact heatmap schema. Prepare synthetic success, partial and no-eligible fixtures.
- Check provider entitlements, terms and sample payloads under authorized access. Test TomTom truck routing with alternatives and cumulative progress, Open-Meteo multi-location forecast units and coverage, and MapTiler raster replacement without rebuilding the map. Keep only permitted sanitized fixtures. Record failures or missing access explicitly.

**Exit** — Local skeleton builds, contract examples are agreed, and each provider has evidence or a named blocker. The core and UI can proceed on fixtures.

### P1 — Build and test the pure algorithm

**Owner** — Core backend. **Depends on** — P0 normalized contracts. **Covers** — OUT-02–06.

- Implement route progress validation, distance interpolation, checkpoint placement, elapsed time and polyline slicing in routing. Use Shapely and Pyproj where needed. Keep units and domain structures independent of provider payloads, Django, network and ORM.
- Implement thresholds, load escalation, component reasons, endpoint precedence, six mileage buckets, weighted means, eligibility and comparison in risk. Keep display rounding outside classification and ranking.
- Use Pytest for values below, at and above every cut point, strict load boundaries, zero load, invalid inputs and No Travel with missing data. Verify 100, 120 and 15 miles at 25-mile intervals give 5, 6 and 2 points. Test all intervals, curves, nonuniform speeds, sparse or invalid anchors, midnight and timezone changes.
- Check positive segment lengths, distance reconciliation, short final segments, masked Unknown, overlapping exclusions, all-ineligible results, ties and each comparison priority. Resolve comparison precision before final tie acceptance.

**Exit** — The entire A/B/C fixture and [core test matrix](docs/05-performance-and-testing.md) pass without a database or network. Hand expected outputs to Integration and Frontend.

### P2 — Normalize routing and forecast data

**Owner** — Integration and persistence. **Depends on** — P0 provider evidence and P1 data structures. **Covers** — IN-01–02, OUT-01–02 and OUT-05.

- Resolve ambiguous place names and coordinates. Use `timezonefinder` for places and checkpoints and `zoneinfo` for timestamp conversion. Request truck alternatives with departure and traffic. Map TomTom Maps v1 progress into the domain contract. Check monotonicity, endpoints, geometry, duplicate routes and known restriction notices.
- Batch Open-Meteo locations and required time windows. Reuse only equivalent samples, then match each ETA independently. Verify preceding-hour precipitation, exact-hour behavior and instantaneous wind policy before integrating. Preserve nulls outside coverage and separate issuance from retrieval.
- Use HTTPX with bounded concurrency, timeouts and limited safe retries. Account for provider usage separately from HTTP request counts. Test malformed responses, missing timing, partial forecasts, 429, outages, expired data and insufficient alternatives with mocked HTTP. Run authorized live smoke checks separately.

**Exit** — Adapters produce the P1 inputs from verified payload formats. Missing data and provider failures have explicit outcomes. Any unresolved live access remains visible.

### P3 — Evaluate, store and expose journeys

**Owner** — Integration and persistence. **Depends on** — P1 and P2. **Covers** — IN-01–03 and OUT-01–06.

- Validate distinct resolved locations, nonzero journey, origin-local departure converted to UTC, supported coverage, finite nonnegative cargo and allowed spacing. Keep evaluation synchronous with bounded upstream work.
- Build a single orchestrator for routes → checkpoints → forecasts → risk → recommendation. Keep views focused on validation, access and serialization. Return available alternatives with warnings and every exclusion reason.
- Migrate journeys, routes, ordered checkpoints, segments and recommendation snapshots with foreign keys, ownership indexes and sequence uniqueness. Use short transactions for coherent writes after network calls. Enforce session ownership, CSRF and immutable snapshot provenance. Implement permitted PostgreSQL-backed caching with version, inputs, model, time coverage and expiry in keys.
- Implement the four initial endpoints under `/api/v1/` and reserve the heatmap endpoint for P5.

| Method and path | Required behavior |
|---|---|
| GET `locations/search/?q=...` | Return candidates and timezone status |
| POST `journeys/` | Return 201 with the evaluation, summaries, warnings and recommendation |
| GET `journeys/{id}/` | Retrieve the session's dated snapshot or return 404 |
| GET `health/` | Lightweight service health |
| GET `journeys/{id}/heatmap/` | P5 independent forecast frames and availability |

**Exit** — Mocked API evaluation produces B, retrieval preserves results, cross-session reads fail and failed writes roll back. A valid evaluation with no eligible route remains a successful response. Test invalid requests, rate limits, malformed upstream responses and outages against doc 03 §8.

### P4 — Deliver the map-first journey workflow

**Owner** — Frontend. **Depends on** — P0 contracts, P3 for live integration. **Covers** — IN-01–03 and OUT-01–07.

- Build the [original dashboard](docs/04-frontend-and-design.md) with planning sidebar, large map and expandable comparison/checkpoint panel. Stack controls and summaries on mobile. Use Tailwind, shadcn/ui, Phosphor, Meteocons, Manrope, IBM Plex Mono and custom markers.
- Use React Hook Form and Zod for input feedback, Fetch and TanStack Query for server state. Debounce location search, cancel obsolete requests and guard against stale responses. Mark edited results stale and request backend reevaluation for load changes.
- Draw all candidate routes and risk segments with MapTiler GeoJSON. Keep selection distinct from recommendation. Show absolute risk miles, deciding criterion, arrival, duration and exclusions. Provide checkpoint details with local ETA and zone, measurements, load adjustment and triggered rules.
- Test overlap, keyboard navigation, accessible lists, contrast, mobile controls, fewer routes, no eligible routes, missing data and provider errors using Vitest and React Testing Library. Use synthetic data only in test contexts.

**Exit** — The fixture workflow works on desktop and mobile. A driver can inspect A and C while B remains recommended. The same UI consumes P3 responses without calculating scores locally.

### P5 — Add an independent forecast corridor

**Owner** — Heatmap and performance with Frontend and Integration. **Depends on** — P2 forecasts, P3 journey access and P4 map. **Covers** — OUT-08.

- Buffer the union of all candidate polylines. Project a bounded adaptive grid, sample hourly weather and mask unavailable areas. Keep checkpoint spacing independent of grid resolution.
- Return shared coordinates, corridor mask, reference time, 49 timestamps, units and compact ordered arrays for wind, rain and snow. Test scope, expiry, projection and missing values. Load after route results and isolate failures.
- Render Canvas rasters below route lines with fixed physical scales per variable. Show timestamp, relative hour and a distinct weather legend. Reuse the map and image source, bound frame memory and cancel superseded work.

**Exit** — Verify all 49 hours, geographic alignment, consistent colors and missing masks. Scrubbing and switching layers after loading generate zero new weather requests, preserve the viewport and leave all journey results intact. A heatmap outage leaves route comparison usable.

### P6 — Verify integration and measure performance

**Owner** — QA and DevOps with all workstreams. **Depends on** — P3–P5.

- Run GitHub Actions lint, type checks, Pytest, UI tests, production build and Playwright with fixtures. Keep credentialed smoke checks opt-in. Exercise input → three routes → B → inspect A/C → scrub 0/24/48 → retrieve snapshot. Test stale response races, failures, mobile and keyboard access.
- Profile 100, 500 and 1,500 miles at 25-mile spacing and 3,000 miles at 10-mile spacing. Expect 5, 21, 61 and 301 checkpoints per route. Use controlled Locust tests, Lighthouse, browser profiling and manual checks. Record environment, cold/warm p50 and p95, payload size, quota consumption, database queries, cache hits, memory and frame rate.
- Treat evaluation under 5 seconds, cached retrieval under 500 ms, loaded slider updates under 100 ms and roughly 60 FPS on capable desktop hardware as targets. Preserve sampling and scoring when tuning. Report actual deviations.

**Exit** — CI evidence, tested failure states, verified provider behavior under authorized access and documented measurements. Record unresolved issues before release.

### P7 — Host and submit

**Owner** — QA and DevOps with coordinator and project owner. **Depends on** — P6 and deployment authorization.

- Use one approved Ubuntu LTS EC2 host with Docker Compose. Nginx serves the compiled React app and proxies same-origin API calls to Django/Gunicorn. PostgreSQL uses a persistent EBS-backed volume. Expose public HTTPS with HTTP redirect, keep backend and DB private and restrict administrative access.
- Verify configuration, secret handling, backup and restore. Deploy pinned images from an approved build, run migrations once after readiness and check health, TLS, route evaluation, session retrieval and heatmap. Verify persistence across container recreation and document rollback.
- Complete the [production forecast cache check](docs/06-deployment-and-monorepo.md#production-forecast-cache-verification) on EC2. Record cache hits, expiry, provider call counts and whether the response identifies the forecast run. Confirm the driver sees the retrieval time when issuance is unavailable.
- Publish the GitHub monorepo with setup, assumptions, attribution, limitations, tests, benchmark evidence and recovery instructions. Supply the hosted URL and a 5–10 minute Loom showing a real journey, ETA weather, a load rule, the deciding criterion, an excluded route and independent slider. Clearly label synthetic examples if needed to demonstrate a boundary.

**Exit** — Verify the repository, public application and walkthrough links from the evaluator's perspective. Match the rubric with evidence for logic (40%), UI and performance (40%), code quality (15%) and documentation and walkthrough (5%).

## Open decisions and verification gates

These items come from [doc 08](docs/08-decisions-and-references.md). Proposed values need evidence. Provider or major architectural changes require explicit owner approval.

| Needed by | Responsible role | Decision and evidence required |
|---|---|---|
| P0 / P2 | Coordinator and Integration | Verify account access, public assessment use, quota accounting, attribution, storage and caching terms. Confirm Open-Meteo plan eligibility and MapTiler domain restrictions and overlay rights. |
| P0 / P2 | Integration | Verify sections, ferries, waits and restrictions using the tested TomTom Maps v1 contract. Escalate unavailable capabilities before considering a provider change. |
| P1 / P2 | Core and Integration | Verify the approved duplicate-path rule, integer distances and exact averages. Test near-equal values, invalid anchors and exact multiples. |
| P2 / P4 | Integration and Frontend | Verify the [approved timezone policy](docs/08-decisions-and-references.md) through the serialized request and checkpoint display. Test missing origin zones, repeated and skipped times and labeled UTC fallback. |
| P2 | Integration and Core | Verify the approved precipitation bucket and wind interpolation policies, units, horizon, issue metadata and model freshness. |
| P3 | Integration and coordinator | Agree retention, expiry, deletion and session access. Validate proposed 24-hour geocoding, 10-minute routing and 15–30-minute forecast and heatmap caches against terms and freshness. Confirm HTTP schemas, warnings and error precedence. |
| P5 | Heatmap and Frontend | Choose the exact UTC reference for hour zero. The proposal uses the forecast reference at evaluation. Verify grid projection, buffer width, spacing, 200–400 point starting budget, scale, interpolation, mask and raster replacement. The slider horizon does not cap trip duration. |
| P6 / P7 | QA and project owner | Confirm quota and performance budgets, EC2 region, instance, storage, DNS, TLS, costs, credentials, deployment approval, migration and recovery path. Select a reproducible real demonstration journey. |

The first implementation handoff is the P0 contract and feasibility record. Each subsequent handoff should identify requirements covered, inputs and outputs, changed files, approved decisions, exact test outcomes, blockers and the next dependent task.
