# 05 — Performance, caching and testing

## 1. Performance strategy

Highest potential costs: alternative routing, geocoding as users type, per-checkpoint weather, a corridor grid times 49 hours times 3 variables, and rendering. Prioritize correctness over optimizations that lower risk-sampling resolution.

### Backend / network

- Location search debounce proposed 300 ms, minimum ~3 chars; abort obsolete UI requests.
- Request two alternative routes plus primary in one provider request where supported; verify fewer results/restrictions; deduplicate actual route geometries using documented method (not arbitrary duplication).
- Batch multiple locations/time ranges; deduplicate shared sampled coordinates or documented equivalent provider cells, then match ETA per checkpoint separately. Do not round location indiscriminately across different weather cells. Limit batch size and concurrency by provider contract. Batch count is not equivalent to billing count.
- Keep valid forecast reuse separate from immutable prior route evaluation. Use provider model/valid time metadata where available; distinguish issuance vs retrieval. Retain expiry and enforce freshness; missing data -> Unknown, no stale forecast imputed as current.
- Cache keys include all relevant parameters, API version, provider/model, normalized locations/time coverage/units, route departure and restrictions; heatmap key includes corridor, resolution, forecast reference and layer parameters. Do not cache failures as valid weather.
- Synchronous initial route evaluation with bounded timeouts; heatmap separate. Network calls outside long DB transactions; bulk persist coherent records, add necessary indexes, avoid N+1 queries.
- Limit request rates and maximum corridor/grid/payload resources; if service can't cover entire journey, disclose instead of silently truncating risk checkpoints. No arbitrary load maximum or unsupported weather estimates.

### Cache baseline (initial defaults subject to provider permissions and testing)

| Data | Proposed TTL / lifecycle |
|---|---|
| Geocoding | 24 h if provider terms allow |
| Routing | 10 min, exact relevant inputs incl. departure; respect routing freshness/terms |
| Forecasts | 15–30 min cache; invalidate when known model changes or validity expires |
| Heatmap | 15–30 min, same forecast reference/version and corridor |
| Evaluated journey | Saved snapshot (allowed retention only), not a fresh evaluation |

Use Django/PostgreSQL-backed cache initially. Redis only if measured need is approved. No storage of provider responses beyond applicable terms. TTL is a proposal, not a forecast correctness guarantee.

### Rendering and data volume

- Lazy load map and heatmap; return evaluated routes first. Heatmap error does not clear valid route results.
- Adaptive corridor grid, starting budget about 200–400 grid points for typical journeys (not a validated forecast resolution). For huge corridors select documented grid density/cap while retaining truthful coverage status and the fixed requested checkpoint spacing.
- Example 300 cells * 49 hours * 3 variables = 44,100 values, about 176.4 kB decimal (172.3 KiB) for bare Float32 values; JSON, missing masks, metadata overhead extra. Share coordinates/times once, compact arrays, HTTP compression. Frame generation can be lazy/bounded/local, no external query per timeline tick.
- Preserve original geometry for risk computations; rendering-only simplification with topology/segment labels preserved. Use GeoJSON rendering rather than hundreds of DOM marker components; selection by layer styling, not recreation. Ensure accessible details remain available.
- Keep canvas/map lifecycle independent from React re-render; cancel stale async work, cache/replace image source, release decoded frames and event listeners; do not animate dozens of weather icons. Respect reduced-motion.
- Memoize only expensive derived presentation data as needed; test before optimizing.

## 2. Target metrics (goals, not measured)

Location search debounce ~300 ms; typical full route evaluation aim <5 s (network/provider dependent), cached journey GET <500 ms, loaded slider update <100 ms, zero new external API calls per slider tick, smooth pan/zoom/animation aiming at 60 FPS on capable desktop. Record hardware/browser, sample route length/checkpoints, cold vs warm cache, p50/p95 latency and deviations. Measure payload sizes, API call accounting, database queries, cache hit rate, rendering/frame rate and memory. Use representative 100/500/1500 mi at 25 mi spacing and 3000 mi at 10 mi spacing; checkpoint count per route 5/21/61/301 respectively (assuming exact distances). Actual provider usage within entitlement limits.

## 3. Testing design

Use Pytest for unit/integration, mocked HTTP fixtures for normal automated runs; separate opt-in credentialed live smoke tests. Complete decision-branch coverage of pure risk and ranking; don't substitute coverage percentage for correctness. Use Vitest/React Testing Library for UI, Playwright for E2E, Locust for controlled backend load, Lighthouse and browser profiler plus manual accessibility/performance testing.

### Core deterministic tests

| Group | Required cases |
|---|---|
| Weather | Below/exactly/above every threshold in doc 02 (wind 25/35/45/55; rain .10/.25/.50/1.00; snow .5/1/2/3). Exact rain 1.00 and snow 3.0 Severe; above -> No Travel. |
| Load | Wind 40 at 40,000 High, 40,001 Severe; wind 50 at 30,000 Severe, 30,001 No Travel; W>=55 all loads No Travel; never reduces risk. |
| Combining | Max valid component, missing/invalid null Unknown, known No Travel overrides Unknown. Rain/snow unaffected by load. |
| Intervals | 10/25/50; 100/25 -> 5, 120/25 -> 6, 15/25 -> 2; exact multiple no duplicate destination; origin/destination included. |
| Geometry/time | Curved route vs straight line, sparse progress anchors, unequal travel speeds, ETA at midnight/DST/timezone crossings, malformed/missing timing flagged. Verify units and ETA monotonicity. |
| Forecast | UTC valid intervals, exact/hourly boundary semantics, rain + showers vs total precipitation, snowfall depth unit, unavailable ETA, stale/missing values, issue vs retrieval. |
| Aggregation | Endpoint max; Unknown+known -> Unknown with No Travel dominance; segment lengths positive and sum to route; short final segment weighted by actual distance; null mean if unknown checkpoint. |
| Eligibility/ranking | Known restrictions/No Travel/Unknown excluded, all ineligible, fewer/no candidates, equal Severe -> High, equal first two -> mean, then duration, exact ties equal. No round-before-classify, deterministic ties. |
| Fixture | Doc 02 synthetic A/B/C sample gives B; C excluded; exact miles and means (3.50, 2.20, 3.6667...). |

### Integrations

- Geocoding valid, invalid, ambiguous, time zone, stale query/cancellation; coordinates in correct lon/lat order.
- TomTom primary+alternatives, truck mode, progress anchors, actual version field mapping, known restrictions, duplicate/limited alternatives, malformed/empty responses, timeouts, blocked credentials, 429.
- Open-Meteo multiple locations, actual usage quota and field units, matching valid timestamps, missing/no coverage, unavailable service.
- Database persistence and FKs, session-scoped retrieval, saved snapshot provenance; no expired cache used as fresh, cache key isolation, immutable prior evaluations and rollback on failure.
- Orchestrator normal, partially available, all blocked, provider failure, no geometry, missing ETA, cancellation and repeated identical requests.
- Heatmap correct grid coordinate orientation/projection, masks, 49 hourly offsets, absolute intensities/colors, unknown cells; no route rerank.

### Frontend and E2E

- Form validation, origin timezone, load/interval, location search cancellation, disabled duplicate submit, stale journey result.
- Map rendering all alternatives, route IDs, risk segment colors and layers, checkpoint popup with exact backend explanation, keyboard-accessible checkpoint list. Test overlapping routes, small viewports, contrast.
- Recommended vs selected route distinct, comparison/absolute risk miles, No Travel/Unknown clearly distinguished, no eligible state.
- Heatmap independent loading/errors, all 49 hours, selection/layer toggle changes local display only, no new external calls for slider after frames loaded; map viewport stable. Legend measurement units and timestamps, missing cells.
- Playwright fixture: enter inputs -> evaluate 3 routes -> B recommended -> inspect A/C -> check checkpoint ETAs -> toggle layers -> scrub 0/24/48 -> retrieve stored journey. Also simulate provider failure, fewer routes, all ineligible, old response races, no weather, mobile. Ensure no claims of live data from fixtures.

## 4. CI and release quality gates

GitHub Actions parallel/independent backend and frontend jobs: lint, typecheck, test with PostgreSQL test service if needed, frontend build, package integration/E2E with fake provider fixtures. No live keys required for regular CI; optional smoke job opt-in with secrets. Run tests before deploy. Do not deploy from untrusted PRs. Document actual test/benchmark outcomes; no placeholder passing claims.

Before delivery: check all algorithm tests and thresholds, integration contract and account access, responsive UX and map/heatmap, no request-per-slider-tick, no exposed secrets/missing data classified Low, DB restore procedure, healthy deployed app, correct attribution, docs and Loom. Test user-facing errors and safe defaults. Track failures and limitations honestly.
