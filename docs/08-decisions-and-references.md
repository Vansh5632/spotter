# 08 — Decision log, verification backlog and references

## 1. Decision log

Sources: `reference/fs-assessment-spotter.pdf` (original assignment) and owner-approved chat planning, 2026-12-29. "Agreed" means accepted in discussion. Implementation status is recorded in the later rows and in the README.

| Decision | Status / rationale |
|---|---|
| React, Django; 3 route options; checkpoints every 10/25/50 miles; three weather factors and load rules; ordered route priorities; heatmap 0–48 h | Required in PDF |
| 25 mi default, common interval; include origin/destination, partial final segment | Agreed assumption |
| Cumulative route geometry and travel durations, not uniform whole-route speed | Agreed |
| Continuous wind bins; overlapping shared boundaries assigned higher category; preserve strict > rain/snow No Travel | Agreed |
| Weather/load combination = maximum risk, load modifies only wind according to PDF | Agreed |
| Adjacent endpoint max risk for entire segment | Agreed conservative heuristic, not actual measured conditions throughout |
| Scores 1–5; distance-weighted average of segment values | Explicit owner choice; ordinal scale assumption |
| No Travel hard filter; Unknown/incomplete routes ineligible; exact ties equally recommended | Agreed; hard filter added because PDF omits No Travel in ranking order |
| Extra weather/safety factors | Explicitly skipped by owner; never incorporate into classifier or extra required inputs |
| Known restrictions/official road closures | Agreed route validation where available, not a promise of coverage or new score |
| TomTom + Open-Meteo + MapTiler | Agreed selection. [TomTom Maps v1 Search and Routing smoke checks](../TOMTOM_PREFLIGHT.md) succeeded. Usage rights and other provider checks remain pending. |
| Local timezone resolution | Owner approved Django coordinate lookup with `timezonefinder` for places and checkpoints, then Python `zoneinfo` for date-specific conversions. Label departure in the origin's zone. Block evaluation if that zone is unknown. For repeated local times let the driver choose the UTC offset. Reject skipped times and ask for a valid time. Use UTC for internal calculations and forecast requests. Label checkpoint ETAs in UTC when the local zone is unavailable. |
| Forecast matching | Owner approved the preceding-hour precipitation bucket ending at or immediately after the ETA. Use the exact wind sample on the hour and interpolate between valid adjacent hourly samples otherwise. Never extrapolate. |
| Duplicate paths | Owner approved removing repeated coordinates and redundant straight-line vertices in the same direction before comparing ordered geometry. Preserve distinct detours, parallel paths, reversals and known restriction flags. |
| Ranking precision | Owner approved integer millimeters for distances and exact weighted averages. One mile is 1,609,344 mm. Keep threshold inputs unrounded and round only for presentation. |
| Custom corridor heatmap from same weather provider; timeline independent of route recommendation | Agreed |
| Layer visualizations of wind, rain, snow; 49 frames | Agreed |
| PostgreSQL | Owner selected; snapshots and temporary cache subject to permitted data retention; no RDS/PostGIS required |
| Django DRF modular monolith, orchestrator, HTTPX, geometry tools | Agreed |
| React TS Vite Tailwind shadcn, TanStack Query, React Hook Form/Zod, Fetch | Agreed |
| Original industrial-minimal map-first hybrid dashboard, Phosphor, Meteocons, Manrope and IBM Plex Mono | Agreed; replaces earlier Lucide + Inter suggestion |
| PostgreSQL-backed cache; adaptive heatmap grid; implemented TTLs | Forecast and heatmap samples last 15 minutes. Normalized TomTom routes last 10 minutes. Snapshot lifetime is 15 minutes. Provider permission for these TTLs remains open. |
| Heatmap hour 0 | Implemented as the UTC hour of evaluation. The slider does not change route recommendation. |
| Unit, integration, UI/E2E, performance tests; CI | Executed locally. See README, IMPLEMENTATION_PLAN and performance-results. The first EC2 release passed CI and live journey checks. |
| Single EC2 host / Compose / Nginx static frontend, Django and PostgreSQL containers | Agreed; one machine, not a single Docker image |
| EC2 size and region | Owner selected `t3.small` in Ohio (`us-east-2`). GitHub Actions publishes SHA-tagged images to GHCR and deploys them over SSH from `main`. |
| One monorepo with independent dependencies, root Compose, docs, CI; no Nx/Turborepo | Agreed |

## 2. Must resolve or verify before hosted use

Do not hide uncertainty behind code. Use explicit acceptance from owner for a material change; ordinary implementation details can be proposed, tested and recorded without altering the algorithm.

| Open item | Proposed next action |
|---|---|
| Provider credentials, account quotas, licensing and public assessment use | Confirm TomTom usage limits, Open-Meteo noncommercial eligibility or approved plan, MapTiler key/domain and cross-provider overlay/attribution. Confirm permitted retention and cache TTL. |
| Routing response edge cases | Use the tested TomTom Maps v1 fields. Verify closure, restriction, ferry and wait behavior. Preserve permitted sanitized fixtures. HERE requires owner approval. |
| Geo/time verification | Coordinate lookup, repeated times and skipped times have unit tests. The hosted Chicago–Detroit test returned three routes with 42 checkpoints. |
| Hourly forecast verification | Test the approved hour boundaries, missing brackets and unit conversion against normalized Open-Meteo responses. |
| Forecast freshness / coverage | The Chicago and Detroit samples returned 384 hours each without issuance metadata. Check coverage per location. Confirm the provisional 15-minute cache lifetime through the [P7 production check](06-deployment-and-monorepo.md#production-forecast-cache-verification). Record actual model age as unknown when issuance is unavailable. The 48-hour slider does not independently cap journey duration. |
| Corridor buffer/grid | Implemented Web Mercator buffer and adaptive grid are recorded in IMPLEMENTATION_PLAN. The hosted overlay loaded all 49 positions in one browser request. Account quotas still need confirmation. |
| Route duplication / eligibility | Geometry normalization is implemented and tested. Truck dimensions and gross weight remain unknown. |
| Data retention and access | Journey snapshots store summaries and the forecast corridor only. Route geometry is not stored on those snapshots, and the planner does not reload a saved evaluation. Forecast samples last 15 minutes. The 10-minute route cache still stores normalized TomTom geometry. Obtain permitted cache retention. Anonymous session ownership and expiry are implemented locally. |
| Performance and deployment | The EC2 release is live. See the [release guide](release.md) for TLS and cache verification. |
| Documentation and demo | Local README, OpenAPI, release notes and measurements exist. Complete the Loom walkthrough. |

## 3. Known limitations

- Risk thresholds, increasing wind risk with load, adjacent max, and 1–5 scale are assignment-specific. The latter assumes equal increments between ordinal categories. Real-world truck rollover risk can depend on mass, trailer profile, wind direction/gusts and more, intentionally omitted. Recommendation is conditional, not safety certification.
- Checkpoint sampling can miss localized weather between points. A conservative higher-endpoint segment label is a simplification, not proof all miles actually experience the same risk. Forecasts and route times are estimates.
- Truck mode cannot guarantee permission for all roads without vehicle size, GVW and complete restrictions. Do not pass payload as vehicle total mass.
- Provider forecasts use time and spatial grid resolution; do not imply real-time radar, sub-hour weather truth or precise dynamic vehicle behavior. Heatmap uses the same source but different sampling/time visualization.
- No Travel vs Unknown must remain distinct, and both can disqualify recommendation. Historic snapshot is not a refreshed forecast.
- Single EC2 has single-host availability and capacity limits. Local backup/restore was drilled. The hosted app passed HTTPS, session isolation and deployment checks. See the [release guide](release.md) for details.

## 4. Reference links used during research

Provider docs and terms must be checked again before committing to version-specific implementation/access; URLs below point to public documentation reviewed in the earlier planning discussion. Plan does not guarantee prices, quotas or access.

### Routing and forecasts
- TomTom classic Maps v1 Calculate Route (progress, alternatives, truck and mass fields): https://docs.tomtom.com/routing-api/documentation/tomtom-maps/v1/calculate-route
- TomTom Orbis v3 migration (progressPoints, paths): https://docs.tomtom.com/routing-api/documentation/tomtom-orbis-maps/v3/product-information/migration-guide
- TomTom Search: https://docs.tomtom.com/search-api/documentation/product-information/introduction
- TimezoneFinder coordinate lookup: https://timezonefinder.readthedocs.io/en/latest/1_usage.html
- Python timezone conversion: https://docs.python.org/3/library/zoneinfo.html
- TomTom plan/account info: https://docs.tomtom.com/platform/documentation/my-tomtom/plans-balance-and-top-ups
- HERE alternative (spans, not selected): https://docs.here.com/routing/docs/routing-v8-span
- HERE truck mode: https://docs.here.com/routing/docs/routing-v8-truck-routing
- Open-Meteo hourly forecast fields, units and timestamps: https://open-meteo.com/en/docs
- Open-Meteo pricing/usage: https://open-meteo.com/en/pricing
- Open-Meteo terms: https://open-meteo.com/en//terms
- Open-Meteo model freshness: https://open-meteo.com/en//docs/model-updates

### Map and frontend
- MapTiler SDK React integration: https://docs.maptiler.com/react/
- MapTiler raster overlay: https://docs.maptiler.com/sdk-js/examples/raster-layer/
- MapLibre ImageSource update: https://maplibre.org/maplibre-gl-js/docs/API/classes/ImageSource/
- MapTiler weather docs (prebuilt overlays considered, not selected for scoring): https://docs.maptiler.com/guides/adding-data/weather-data/
- MapTiler plans: https://www.maptiler.com/cloud/pricing/
- MapTiler terms: https://www.maptiler.com/terms/cloud/
- shadcn/ui Vite setup: https://ui.shadcn.com/docs/installation/vite
- TanStack Query: https://tanstack.com/query/latest/docs/framework/react/overview
- Phosphor React: https://github.com/phosphor-icons/react
- Meteocons (MIT, keep license): https://github.com/basmilius/meteocons
- W3C “Use of Color”: https://www.w3.org/WAI/WCAG22/Understanding/use-of-color.html

### UI references (patterns only, not assets to recreate)
- Drive Weather: https://driveweatherapp.com/
- Weather on the Way: https://weatherontheway.app/weather-forecast-for-truckers
- Highway Weather: https://www.weatherroute.io/
- Windy: https://www.windy.com/articles/40059
- Trucker Path Command map module: https://commandhelp.truckerpath.com/hc/en-us/articles/4414044667917-Maps-Module

### Safety context only, not extra scoring rules
- FMCSA hazardous conditions (US context): https://csa.fmcsa.dot.gov/safetyplanner/MyFiles/SubSections.aspx?ch=23&eta=1223&sec=68&sub=172
- FHWA road weather impacts and closures: https://ops.fhwa.dot.gov/publications/fhwahop16086/ch1.htm
- WYDOT wind/weight limitations and high-profile vehicles: https://www.dot.state.wy.us/home/travel/wyoming-wind.html
- NWS high winds: https://www.weather.gov/safety/wind-during
- NWS forecast horizon example: https://www.weather.gov/documentation/services-web-api

These safety references explain why the demo's model is not a real-world safety guarantee. They do not override the owner-approved PDF thresholds or authorize adding additional risk parameters.
