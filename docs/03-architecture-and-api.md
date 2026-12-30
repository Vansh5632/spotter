# 03 — System architecture, data and API contracts

## 1. Technology choices

| Layer | Selected technology |
|---|---|
| Backend | Python, Django, Django REST Framework, Gunicorn |
| Data | PostgreSQL, Django ORM; database-backed cache initially |
| External HTTP | One process-wide HTTPX client with 8 s overall and 3 s connect timeouts, bounded retries |
| Geospatial | Shapely for geometry/corridor operations, Pyproj for projection/transformation |
| Geocoding / routing | TomTom Search/Geocoding and Routing (truck mode) |
| Forecasts | Open-Meteo hosted forecast API, subject to account/use terms |
| Frontend | React, TypeScript, Vite, TanStack Query, Tailwind, shadcn/ui |
| Map | MapTiler SDK, GeoJSON layers, custom weather raster overlay |
| API transport | JSON HTTP versioned under /api/v1/ |
| Tests | Pytest, Vitest, React Testing Library, Playwright; load/profiling tooling |

Do not pin speculative versions in this plan. Choose compatible stable dependencies and commit lockfiles at implementation. Architecture is a modular monolith; no microservices.

## 2. Responsibilities and dependency direction

- **Django API**: serializers, request validation, session-scoped journey access, response schemas, error handling.
- **Journey orchestrator**: the single evaluation workflow; coordinates provider services and persistence. Views do not contain algorithm code.
- **Geocoding provider**: normalize valid resolved locations; handle ambiguous queries and provider failures.
- **Routing provider**: request primary + two alternatives, truck mode, departure/traffic where supported, route geometry, cumulative distance and travel duration data. Validate geometry/progress; extract route restrictions when known. Never send cargo load as gross vehicle weight. Provider limitations must be disclosed.
- **Checkpoint/ETA engine**: pure distance and time interpolation based on normalized route geometry and progress points.
- **Weather provider**: batch forecast data by location and required time window; normalize units and temporal semantics; map missing values to null.
- **Risk classifier / load rules**: pure functions matching doc 02.
- **Risk aggregation**: segment geometry, category miles, mean.
- **Recommendation engine**: hard filters then strict lexicographic sorting.
- **Heatmap service**: independent corridor, sampling grid, weather values for common timestamps; no route ranking.
- **Persistence/cache**: Django ORM for journey records and history snapshots, temporary caches where allowed.

Provider DTOs -> adapters -> normalized domain DTOs -> pure functions -> repository/API serialization. Do not leak vendor-specific fields into core functions or React. DB rows are not the only data model; core functions should run without a database or network.

## 3. Proposed backend packages

```text
backend/
  config/                 # settings, URLs, WSGI
  apps/
    journeys/             # models, serializers, views, URLs, orchestration
    routing/              # provider adapter, geocoding, route normalization, checkpoints
    weather/              # provider adapter, forecast selection, cache
    risk/                 # thresholds, load_rules, classifier, aggregation, recommendation
    heatmap/              # corridor, grid, service
  common/                 # units, geometry, exceptions, constants, domain DTOs
  tests/
  manage.py
  requirements.txt
  Dockerfile
```

## 4. Provider choices and preflight

TomTom was selected over HERE/ORS due to documented detailed route progress. Verify exact available API version before coding. TomTom Maps v1 uses progress fields (pointIndex, distanceInMeters, travelTimeInSeconds) via extended route representation; Orbis v3 changes these to progressPoints, pathIndex, travelDurationInSeconds via response attribute selection. Do not mix versions. TomTom docs recommend new Orbis integration; check stable/preview status and available credentials. Need cumulative time anchors and truck alternatives, not just total trip duration. Read current docs and run a credentialed sample in a controlled environment with sanitized outputs; no live verification occurred during planning. HERE is a documented alternative only; provider change requires approval.

Open-Meteo: use hourly wind_speed_10m, rain + showers, snowfall, time and response units; multiple coords can be grouped. Precipitation fields denote preceding-hour sums, and wind is instantaneous at the labeled time. Follow doc 02 for matching and validation. API call accounting and permission (noncommercial use, attribution, limits, data freshness) must be verified for the hosted assessment. Never equate batch HTTP count with billing units.

MapTiler SDK: verify key/origin restrictions, attribution, use of third-party route data with the chosen basemap and ability to replace raster/image frames in the pinned version. Do not expose backend API secrets to React; public basemap key only, restricted where supported.

## 5. Logical data models

Canonical ID format: opaque UUID-like IDs. Store timestamps as timezone-aware UTC values; format origin/destination/checkpoint local times in presentation with explicit timezones. Distances at provider level in meters, durations seconds; convert to miles only with explicit unit naming, wind mph, load lbs, rain/snow inches/hour. GeoJSON uses [longitude, latitude] order. Validation coordinates must be finite and in valid ranges. Unknown stays null.

| Entity | Required fields and meaning |
|---|---|
| Location | name, latitude, longitude, timezone (or explicit unknown timezone status if unavailable); provider place ID optional |
| Journey | id, origin, destination, departure_time, load_weight_lbs, checkpoint_interval_miles, created_at, attempt/status, snapshot provenance, anonymous session ownership |
| Route | id, journey_id, geometry LineString, distance_meters, duration_seconds, progress_points[], departure_time, arrival_time, checkpoints[], segments[], summary, restrictions/data flags |
| Progress point | geometry index, distance_meters (from origin), duration_seconds (from origin); verify monotonic anchors, endpoints and coordinate linkage |
| Checkpoint | id, route_id, sequence, latitude, longitude, distance_from_origin_miles, elapsed_seconds, eta, weather, risk; timezone or explicit UTC display fallback |
| Weather | wind_speed_mph, rain_intensity_in_hr, snow_intensity_in_hr (nullable), forecast_time, precipitation_period_start/end, forecast_issued_at nullable, retrieved_at, provider, data_status, source metadata as permitted |
| Checkpoint risk | wind_risk, load_adjusted_wind_risk, rain_risk, snow_risk, final_risk, risk_score nullable, reasons[] |
| Segment | id, start/end checkpoint IDs, vertex_start/vertex_end indices into the route LineString, distance_miles, risk_level, risk_score nullable. The client rebuilds the drawn slice as start checkpoint, `route.geometry.coordinates[vertex_start:vertex_end]`, end checkpoint. |
| Route summary | total_distance_miles, total_duration_seconds, arrival_time, low/moderate/high/severe/no_travel/unknown_miles, average_risk nullable, weather_complete, eligibility_status, eligibility_reasons[] |
| Recommendation | journey_id, recommended_route_ids[], ranked_route_ids[], excluded_routes with reasons[], status, explanation; equal-ranking groups may be added |
| Heatmap (transient) | corridor_geometry, grid_points[], reference/forecast_start_time, forecast_hours=48, frame_count=49, variables[], timestamped values, availability/provenance, units |

Risk enums: LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL, UNKNOWN; ordinal scores 1–5 or null. Use status separate from score. Route eligibility values: ELIGIBLE, NO_TRAVEL, INCOMPLETE, RESTRICTED; underlying reasons may overlap. Journey statuses should distinguish validation failure, no routes, completed (possibly with ineligible/incomplete alternatives), and provider error. Recommendation status: RECOMMENDED or NO_ELIGIBLE_ROUTE.

## 6. PostgreSQL persistence

Planned relational schema: journeys -> routes (1:N), routes -> checkpoints and segments (1:N each), journey -> recommendation snapshot. Store weather/risk per checkpoint and route summary in structured columns or validated JSON fields; geometry/progress via JSON fields initially; use FKs, ordered checkpoint sequence, indexes on journey/route and session ownership. Use unique constraints where meaningful (e.g. route checkpoint sequence). PostGIS is optional and not selected for initial implementation. Use consistent canonical summary data to avoid divergence.

Weather cache table/Django DB cache has provider/normalized request keys, values, issued/retrieved metadata and expiry; no indefinite raw provider response retention. Heatmap frames cached temporarily. Normalized TomTom candidates are cached for 10 minutes, keyed by origin, destination, departure and the truck routing parameters; load and checkpoint spacing stay out of that key. Empty or failed routing responses are not stored. Persist immutable journey evaluations for retrieval/debugging where terms allow; do not silently overwrite original forecasts or serve them as current. If provider terms restrict storage, keep only permissible derived data and short-lived responses, document the limitation, and revisit retrieval UX.

Use short database transactions to commit coherent journey results; perform network requests outside transactions. Keep failure state and warnings, avoid partial records that look completed. Limit anonymous access to its own session, audit/admin procedures separate; no product authentication screens.

## 7. Versioned API contracts (planning baseline)

Endpoint names reflect previous agreement; use DRF serializers and document actual schema/OpenAPI when implemented. Below examples are structural and illustrative, not real journeys.

| Method | Path | Result |
|---|---|---|
| GET | /api/v1/locations/search/?q=... | List of resolved/possible places with coordinates and timezone if resolved |
| POST | /api/v1/journeys/ | Validate and evaluate journey; return journey ID, routes, summaries, recommendations and warnings |
| GET | /api/v1/journeys/{id}/ | Retrieve authorized stored evaluation snapshot and timestamps |
| GET | /api/v1/journeys/{id}/heatmap/ | Independent corridor geometry and 49 forecast frames (or missing status) |
| GET | /api/v1/health/ | Lightweight health; optional readiness checks for deployment |

Sample request:
```json
{
  "origin": {"name": "Origin A", "latitude": 41.8781, "longitude": -87.6298, "timezone": "America/Chicago"},
  "destination": {"name": "Destination B", "latitude": 42.3314, "longitude": -83.0458, "timezone": "America/Detroit"},
  "departure_time": "2027-01-01T14:00:00Z",
  "load_weight_lbs": 45000,
  "checkpoint_interval_miles": 25
}
```
Validate coordinates and resolved place identity; explicitly label the origin-local input time before serializing ISO timestamp with offset. Trust no frontend score.

Illustrative response summary (a real payload includes all returned routes, geometries, checkpoints and segment models):
```json
{
  "journey_id": "journey-uuid",
  "status": "COMPLETED",
  "routes": [
    {
      "route_id": "route_b",
      "summary": {
        "total_distance_miles": 125,
        "total_duration_seconds": 9000,
        "low_miles": 25, "moderate_miles": 50, "high_miles": 50,
        "severe_miles": 0, "no_travel_miles": 0, "unknown_miles": 0,
        "average_risk": 2.2, "eligibility_status": "ELIGIBLE",
        "eligibility_reasons": []
      }
    }
  ],
  "recommendation": {
    "recommended_route_ids": ["route_b"],
    "ranked_route_ids": ["route_b"],
    "excluded_routes": [],
    "status": "RECOMMENDED",
    "explanation": "Only eligible valid candidate."
  },
  "warnings": ["Fewer than three distinct routes available."]
}
```
Illustration intentionally shows one candidate; a full successful synthetic three-route fixture is in doc 02.

Heatmap response: shared grid coordinates once, per-variable units, forecast reference timestamp, 49 offsets/timestamps, compact ordered arrays with nulls for unavailable values, corridor mask. Specify layout of arrays and missing-value semantics in actual contract. Preserve absolute scale across times; do not send unrelated forecasts.

## 8. Error and lifecycle behavior

- 200 successful GET; 201 created/evaluated journey; 400 malformed/invalid inputs; 404 missing or inaccessible journey; 429 rate limit; 502 malformed upstream response; 503 required provider unavailable; 500 unexpected server error without secrets.
- No eligible route is a valid result (not an HTTP error). Partial route availability and missing forecast data should return usable candidate results and warnings whenever possible; no hidden data substitution.
- Synchronous journey evaluation initially, with bounded concurrency/batched weather calls and timeouts. No background job infrastructure unless profiling demonstrates need. Heatmap loaded via separate request; its failure does not erase route results.
- Cancellation or rapid resubmission: prevent obsolete client response from replacing newer result. Use appropriate timeout budgets and retry only safe/idempotent operations for transient failures; honor rate limits.
- Session-scoped access, CSRF protection for cookie-based mutation, same-origin frontend/backend in production, dev-only restricted CORS if necessary. Use safe query validation, server-side provider calls, redacted logs, HTTPS and no credential exposure. Set explicit payload/corridor bounds to prevent runaway external API cost.
