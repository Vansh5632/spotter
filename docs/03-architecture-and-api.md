# 03 — System architecture, data and API contracts

## 1. Technology choices

| Layer | Selected technology |
|---|---|
| Backend | Python 3.12, Django 5.2, Django REST Framework 3.18, Gunicorn |
| Data | PostgreSQL 17, Django ORM; PostgreSQL-backed weather, route and throttle caches |
| External HTTP | One process-wide HTTPX client with 8 s overall and 3 s connect timeouts, bounded retries |
| Geospatial | Shapely for geometry/corridor operations, Pyproj for projection/transformation |
| Geocoding / routing | TomTom Search and Routing, Maps v1, truck mode |
| Forecasts | Open-Meteo hosted forecast API, subject to account/use terms |
| Frontend | React, TypeScript, Vite, TanStack Query, Tailwind, shadcn/ui primitives |
| Map | MapTiler SDK, GeoJSON layers, custom weather raster overlay |
| API transport | JSON HTTP versioned under `/api/v1/` |
| Tests | Pytest, Vitest, React Testing Library, Playwright |

Lockfiles are [backend/uv.lock](../backend/uv.lock) and [frontend/package-lock.json](../frontend/package-lock.json). Architecture is a modular monolith; no microservices.

## 2. Responsibilities and dependency direction

- **Django API**: request validation, session-scoped journey access, response schemas, error handling.
- **Journey orchestrator**: the evaluation workflow in [backend/journeys/views.py](../backend/journeys/views.py); coordinates provider services and persistence.
- **Geocoding provider**: [backend/tomtom.py](../backend/tomtom.py) normalizes resolved locations and timezones.
- **Routing provider**: requests primary + two alternatives, truck mode, departure/traffic, route geometry, cumulative distance and travel duration. Validates geometry/progress and extracts known restrictions. Never sends cargo load as gross vehicle weight.
- **Checkpoint/ETA engine**: [backend/routing.py](../backend/routing.py) interpolates distance and time from normalized route geometry and progress points.
- **Weather provider**: [backend/open_meteo.py](../backend/open_meteo.py) batches forecast data, normalizes units and maps missing values to null.
- **Risk classifier / load rules**: [backend/risk.py](../backend/risk.py) matches doc 02.
- **Risk aggregation**: segment vertex slices, category miles, mean.
- **Recommendation engine**: hard filters then strict lexicographic sorting.
- **Heatmap service**: [backend/heatmap.py](../backend/heatmap.py) builds an independent corridor grid; no route ranking.
- **Persistence/cache**: Django ORM for journey records, 15-minute snapshots, 15-minute forecast samples and 10-minute route samples.

Provider DTOs -> adapters -> normalized domain DTOs -> pure functions -> repository/API serialization. Vendor-specific fields stay out of core functions and React. Core functions run without a database or network.

## 3. Backend modules

```text
backend/
  config/                 # settings, URLs, WSGI
  journeys/               # models, views, storage, weather and route caches
  risk.py                 # thresholds, load rules, classifier, aggregation, recommendation
  evaluation.py           # journey evaluation
  routing.py              # checkpoints, ETAs, segment vertex indices
  tomtom.py               # search and truck routing
  open_meteo.py           # forecast adapter
  heatmap.py              # corridor, grid, frames
  journey_inputs.py       # request validation and timezones
  provider_http.py        # shared HTTPX client
  health.py
  tests/
  manage.py
  pyproject.toml
  uv.lock
  Dockerfile
  Dockerfile.dev
```

## 4. Provider choices and preflight

TomTom Maps v1 is the implemented routing API. It supplies `progress` fields (`pointIndex`, `distanceInMeters`, `travelTimeInSeconds`) through extended route representation. Orbis v3 was not selected. Live Search and Routing samples are recorded in [TOMTOM_PREFLIGHT.md](../TOMTOM_PREFLIGHT.md). HERE remains a documented alternative only; a provider change requires approval.

Open-Meteo: hourly `wind_speed_10m`, rain + showers, snowfall, time and response units; multiple coordinates can be grouped. Precipitation fields denote preceding-hour sums, and wind is instantaneous at the labeled time. Follow doc 02 for matching and validation. The current integration uses the free noncommercial endpoint and does not read an Open-Meteo API key. Never equate batch HTTP count with billing units.

MapTiler SDK: the public basemap key is the only frontend provider secret. Backend TomTom credentials stay on the server.

## 5. Logical data models

Canonical IDs are opaque strings or UUIDs. Store timestamps as timezone-aware UTC values; format origin, destination and checkpoint local times in presentation with explicit timezones. Distances at provider level are meters, durations seconds; convert to miles only with explicit unit naming. Wind is mph, load is lbs, rain/snow are inches/hour. GeoJSON uses `[longitude, latitude]` order. Unknown stays null.

| Entity | Required fields and meaning |
|---|---|
| Location | name, latitude, longitude, timezone; provider place ID optional |
| Journey | id, origin, destination, departure_time, load_weight_lbs, checkpoint_interval_miles, created_at, status, snapshot provenance, anonymous session ownership |
| Route | route_id, geometry LineString, checkpoints[], segments[], summary |
| Progress point | geometry index, distance and duration from origin |
| Checkpoint | id, sequence, latitude, longitude, distance_from_origin_miles, elapsed_seconds, eta, weather, risk, timezone |
| Weather | wind_speed_mph, rain_intensity_in_hr, snow_intensity_in_hr (nullable), forecast_time, precipitation_period_start/end, forecast_issued_at nullable, retrieved_at, provider, data_status |
| Checkpoint risk | wind_risk, load_adjusted_wind_risk, rain_risk, snow_risk, final_risk, risk_score nullable, reasons[] |
| Segment | id, start/end checkpoint IDs, vertex_start/vertex_end indices into the route LineString, distance_miles, risk_level, risk_score nullable. The client rebuilds the drawn slice as start checkpoint, `route.geometry.coordinates[vertex_start:vertex_end]`, end checkpoint. |
| Route summary | total_distance_miles, total_duration_seconds, arrival_time, low/moderate/high/severe/no_travel/unknown_miles, average_risk nullable, weather_complete, eligibility_status, eligibility_reasons[] |
| Recommendation | recommended_route_ids[], ranked_route_ids[], excluded_routes with reasons[], status, explanation |
| Heatmap (transient) | grid_points[], reference time, 49 frames, variables, timestamped values, corridor mask, units |

Risk enums: LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL, UNKNOWN; ordinal scores 1–5 or null. Route eligibility values: ELIGIBLE, NO_TRAVEL, INCOMPLETE, RESTRICTED. Recommendation status: RECOMMENDED or NO_ELIGIBLE_ROUTE.

The implemented schema is [contracts/openapi.yaml](../contracts/openapi.yaml).

## 6. PostgreSQL persistence

Implemented schema: journeys -> routes (1:N), routes -> checkpoints and segments (1:N each), journey -> recommendation snapshot. Weather, risk and summaries use JSON fields. Route geometry is not stored on journey snapshots. Checkpoint and segment tables remain in the schema and are unused by the current save path. Foreign keys, ordered sequences, session ownership and unique constraints are in [backend/journeys/models.py](../backend/journeys/models.py). PostGIS is not used.

Three caches and one snapshot lifetime:

| Store | Contents | Lifetime |
|---|---|---|
| Journey snapshot | Evaluation owned by the originating session. Derived summaries and corridor only; no route geometry. | 15 minutes |
| `WeatherSample` | Normalized forecast or complete heatmap frames | 15 minutes |
| `RouteSample` | Normalized TomTom candidates, including geometry and restricted sections | 10 minutes |

`RouteSample` is independent of journey snapshot storage. It is keyed by origin, destination, departure and the truck routing parameters. Load and checkpoint spacing stay out of that key. Empty or failed routing responses are not stored. Expired journey, weather and route rows are removed on the next evaluation.

Network requests run outside the save transaction. Anonymous access is limited to the originating session. There is no product authentication.

## 7. Versioned API contracts

| Method | Path | Result |
|---|---|---|
| GET | `/api/v1/locations/search/?q=...` | Resolved places with coordinates and timezone |
| POST | `/api/v1/journeys/` | Validate and evaluate a journey; return ID, routes, summaries, recommendation and warnings |
| GET | `/api/v1/journeys/{id}/heatmap/` | Independent corridor geometry and 49 forecast frames |
| GET | `/api/v1/health/` | PostgreSQL readiness |

Validate coordinates and resolved place identity. Label the origin-local input time before serializing an ISO timestamp with offset. Trust no frontend score.

Heatmap responses share grid coordinates once, per-variable units, a forecast reference timestamp, 49 offsets and compact ordered arrays with nulls for unavailable values.

## 8. Error and lifecycle behavior

- 200 successful GET; 201 created/evaluated journey; 400 malformed/invalid inputs; 404 missing or inaccessible journey; 413 oversized body; 429 rate limit; 502 malformed upstream response; 503 required provider unavailable; 500 unexpected server error without secrets.
- No eligible route is a valid result, not an HTTP error. Partial route availability and missing forecast data return usable candidate results and warnings whenever possible.
- Journey evaluation is synchronous, with bounded timeouts. Heatmap is a separate request; its failure does not erase route results.
- CSRF protection applies to cookie-based mutation. Production is same-origin. Provider calls stay server-side. Logs are redacted. Journey bodies are limited to 64 KiB.
