# 01 — Requirements and acceptance

## Primary source

Spotter, “Full Stack Developer — Weather-Aware Truck Routing,” supplied `fs-assessment-spotter.pdf`, pp. 1–2. Requirements were rechecked against the attachment. This document paraphrases the brief, separating it from our added decisions.

## Objective

Build a React + Django web application that recommends the best route for a truck based on weather risk, load weight and travel time.

## Required user inputs (three conceptual inputs)

| ID | Input | Meaning |
|---|---|---|
| IN-01 | Origin and destination | Two geographic locations supplied as one journey input category |
| IN-02 | Departure date/time | Planned departure, interpreted in the origin's local timezone and converted to UTC |
| IN-03 | Load weight | Cargo load in pounds (lbs), not gross vehicle mass |

Checkpoint interval is an additional configuration control, not a fourth mandatory input: support 10, 25 and 50 miles, default 25 (agreed assumption).

## Required outputs

| ID | Output | Dependency |
|---|---|---|
| OUT-01 | Three route alternatives where available | Geocoded origin/destination, departure, routing API |
| OUT-02 | Weather at checkpoints | Routes, checkpoint distances, ETAs, location-specific forecasts |
| OUT-03 | Risk at each checkpoint | Wind speed, rainfall rate, snowfall rate and load weight |
| OUT-04 | Best eligible route | No Travel eligibility, Severe miles, High miles, average risk and duration |
| OUT-05 | Checkpoint and route ETAs | Departure and cumulative travel durations |
| OUT-06 | Route summaries | Route distances, durations, risk-mile distributions, score and eligibility |
| OUT-07 | Interactive map | All candidate routes, risk-coded segments, checkpoints, ETAs and accessible route summaries |
| OUT-08 | Corridor weather heatmap with 0–48 h slider | Geographical hourly forecast values, independent of the route ETA risk workflow |

Foundational data: routes, spatial checkpoints/forecasts and ETAs. Derived results: checkpoint risks, summaries and recommendation. Map and heatmap are presentation outputs, but the heatmap requires its own area/time data and is not decorative.

Third-party routing, geocoding and weather APIs are explicitly permitted. There is no requirement to implement a routing engine.

## Explicit weather/load and ranking rules

The PDF defines five risk categories, three weather factors, three wind/load rules and a four-step priority order. The exact normalized boundaries, assumptions, numeric scoring, No Travel handling and examples are in [02-core-algorithm.md](02-core-algorithm.md).

## Deliverables and evaluation

| Rubric | Weight |
|---|---:|
| Routes, weather, risk and recommendation logic | 40% |
| UI, map and heatmap smoothness/performance | 40% |
| Code quality | 15% |
| Documentation and walkthrough | 5% |

- GitHub repository (a single monorepo).
- Hosted application (single EC2 instance).
- 5–10 minute Loom walkthrough.
- Prioritize correctness and clarity over extra features.

## Agreed supplemental requirements

- Validate inputs, support empty load, detect duplicate or limited route results.
- Use truck-oriented routing; obey known official road closures/restrictions where provider data and supplied vehicle information allow. Do not claim comprehensive truck compliance.
- Default to 25-mile checkpoints; use same interval across all candidate routes.
- Mark unavailable forecasts/invalid data Unknown and exclude incomplete routes from recommendation.
- Do not extrapolate outside available forecast coverage or reuse expired forecasts as fresh.
- Keep a separate, independently loaded heatmap workflow.
- Persist journey snapshots in PostgreSQL, subject to provider retention terms, and use temporary caching where allowed.
- Explain each risk and recommendation; address loading/failures and responsive/accessibility considerations.

## Explicitly out of scope

Additional real-world risk factors (wind gusts/direction, fog, icing, flooding, official weather-alert scoring, vehicle dimensions as mandatory inputs); authentication/accounts, fleet management, toll/fuel planning, turn-by-turn navigation, departure optimization, separate servers, route optimization beyond provided alternatives. The owner explicitly skipped the proposed extra weather factors. Known road restrictions remain a route validation condition (not part of risk scoring).

## Acceptance checklist

Local evidence on 30 December 2026: 239 Pytest cases, 13 Vitest cases, health checks, lint, type checks and the frontend build. Playwright was not rerun after the segment contract change. Hosted app and Loom remain outstanding.

- [x] Valid input produces up to three distinct available routes; missing alternatives are disclosed.
- [x] Each route has actual route-distance checkpoints, including origin and destination, and ETA-matched forecasts.
- [x] Classifications match exact thresholds and load rules for all boundary cases.
- [x] Segment risk miles reconcile to route distance and scores use a 1–5 distance-weighted scale.
- [x] Recommendation follows hard eligibility filtering and strict ordered priorities; ties remain equal.
- [x] All routes, even ineligible ones, are discoverable on the map and comparison panel.
- [x] Forecast slider offers 0 through 48 hours inclusive; independent weather overlays use consistent physical measurement legends.
- [x] Missing data, provider failures and stale snapshots are disclosed, not hidden or classified Low.
- [ ] UI is usable, responsive and explainable; tested performance is reported honestly. Local measurements are in [performance-results.md](performance-results.md). Playwright was not rerun after the latest payload change.
- [ ] Source, run/setup instructions, assumptions, live hosted app and Loom are delivered. Source and local setup are in the README. Hosted URL and Loom are still outstanding.
