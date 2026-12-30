# Spotter — Weather-Aware Truck Routing

Spotter uses TomTom truck routes, Open-Meteo hourly forecasts and the MapTiler SDK. The React planner submits trips to Django REST Framework. PostgreSQL stores permitted journey snapshots plus short-lived forecast and route caches. The synthetic example exercises [the algorithm](docs/02-core-algorithm.md#10-worked-end-to-end-synthetic-example).

**Goal** — Help a truck driver compare route alternatives by weather at estimated arrival times, load-aware risk and travel duration. The [assignment](reference/fs-assessment-spotter.pdf) and [project instructions](AGENTS.md) define the scope.

**Current status** — Local development checks passed on 30 December 2026. An earlier local release drill verified the isolated production Compose build, backup and restore. The [release guide](docs/release.md) covers the single-EC2 setup, backup, restore, API workflow, limitations and demo outline. Hosted verification and the Loom recording still require an approved target.

## Run locally

Install Docker with Compose v2 and Python 3 for the one-time secret setup. Run the commands from the repository root. If `.env` already contains populated `DJANGO_SECRET_KEY` and `POSTGRES_PASSWORD` settings, skip the setup block. Otherwise, generate only missing values. Keep the same database password for the lifetime of the local volume.

```sh
python3 - <<'PY'
from pathlib import Path
from secrets import token_urlsafe

file = Path(".env")
file.touch(mode=0o600)
file.chmod(0o600)
lines = file.read_text().splitlines()
for key in ("DJANGO_SECRET_KEY", "POSTGRES_PASSWORD"):
    matches = [i for i, line in enumerate(lines) if line.startswith(key + "=")]
    if len(matches) > 1:
        raise SystemExit(f"Duplicate setting: {key}")
    if not matches:
        lines.append(f"{key}={token_urlsafe(48)}")
    elif lines[matches[0]] == key + "=":
        lines[matches[0]] = f"{key}={token_urlsafe(48)}"
file.write_text("\n".join(lines) + "\n")
PY
```

Use [the environment template](.env.example) for variable names. Live location search and routing require `TOMTOM_API_KEY`. The development stack passes only the required settings to each service. PostgreSQL runs on the internal network. Django applies migrations after database readiness, then Vite starts on port 5173 and proxies `/api` to Django on port 8000.

```sh
export COMPOSE_FILE=docker-compose.dev.yml
docker compose up -d --build --wait --wait-timeout 120
docker compose ps
curl -fsS http://127.0.0.1:8000/api/v1/health/
curl -fsS http://127.0.0.1:5173/api/v1/health/
```

Both endpoints should return `{"status":"ok"}`.

## Walkthrough

Open [the planner](http://127.0.0.1:5173/). Type at least three characters, wait for suggestions, and pick a resolved place for origin and destination. Select the origin before departure: the picker uses the origin timezone. Choose a future departure in that local time, enter cargo weight and select **Evaluate routes**. The weather service uses Open-Meteo's free noncommercial API. Forecasts are estimates. Truck restrictions depend on provider coverage and the vehicle information available.

A live Chicago–Detroit trip is the usual local check. After results appear, open **Compare routes** to see risk miles. Select a route or checkpoint on the map or in the list. When TomTom marks a localized truck restriction or closure, Spotter can make one additional truck routing request around the affected area. Look for **Detour** on the route card and dashed purple lines on restricted roads. If no eligible route is available, check the marked sections and edit the trip. The weather score describes forecast conditions only.

Read a result in this order: eligibility first, then Severe miles, High miles, average risk, then duration. The backend ranks only eligible routes. Selecting another route changes the map highlight; it does not change the recommendation.

Select **Forecast** on the live MapTiler map to load wind, rain and snow for the entire corridor. Hour zero is the UTC hour of evaluation. The slider uses the downloaded frames through +48 h. It leaves checkpoint ETAs and recommendations intact. Without a MapTiler key or WebGL, the planner draws a labeled route diagram and Forecast is unavailable.

## Retention and caches

PostgreSQL keeps three separate lifetimes:

- Full journey snapshots last 15 minutes. They store route geometry only when `RETAIN_ROUTE_GEOMETRY=1`. The default stores derived summaries. The complete journey remains available on the current page. Retrieval uses the originating session. A snapshot is historical.
- Forecast samples expire 15 minutes after retrieval.
- Normalized TomTom candidates, including route geometry and restricted sections, expire after 10 minutes. This cache is stored even when snapshot geometry retention is off.

Expired rows are removed on the next evaluation. Set `RETAIN_ROUTE_GEOMETRY=1` only if the terms permit snapshot storage, retrieval and the 15-minute retention period. Provider rights for the short-lived route cache remain an open item in [the decision log](docs/08-decisions-and-references.md).

A repeat evaluate with the same origin, destination and departure can skip TomTom. Load and checkpoint spacing still recompute risk. Empty routing results are not cached. Segment payloads carry `vertex_start` and `vertex_end`; the map rebuilds each road slice from the route LineString and the checkpoint endpoints.

Set `VITE_MAPTILER_KEY` in the root `.env` for the public basemap.

Run `docker compose down` to stop the stack and retain the database volume. After changing dependencies, rebuild with `docker compose up -d --build --renew-anon-volumes --wait` to refresh the frontend dependency volume.

## Development checks

The [CI workflow](.github/workflows/ci.yml) uses the same Compose services. Run these commands with `COMPOSE_FILE` set as above.

```sh
docker compose exec -T backend python manage.py check
docker compose exec -T backend ruff check .
docker compose exec -T backend ruff format --check .
docker compose exec -T backend mypy .
docker compose exec -T backend pytest -q
docker compose exec -T frontend npm run lint
docker compose exec -T frontend npm run format:check
docker compose exec -T frontend npm run typecheck
docker compose exec -T frontend npm test
docker compose exec -T frontend npm run build
```

On 30 December 2026 these local checks passed: 239 Pytest cases and 13 Vitest cases, plus Django checks, Ruff, mypy, ESLint, Prettier, TypeScript and the Vite build. Direct and proxied health requests returned `{"status":"ok"}`. `POST /api/v1/preview/evaluate/` returned 404. Playwright, Locust and Lighthouse were not rerun after the segment contract change. See the [performance report](docs/performance-results.md).

The backend uses Python 3.12, Django 5.2.20, DRF 3.18.3 and [uv.lock](backend/uv.lock). The frontend uses Node 22, React 19, TypeScript and Vite with [package-lock.json](frontend/package-lock.json). For host development, run `uv sync --locked` in `backend/` and `npm ci` in `frontend/`. Use Compose for database tests. A fresh host checkout needs `npm run generate:types` before editor type checking.

Run `npm ci`, `npx playwright install chromium` and `npm run test:e2e` from `frontend/` with the development stack running. The browser test intercepts provider traffic. With a configured public map key it uses the SDK with a local style. Without a key it exercises the diagram.

## Source map

| File | Role |
|---|---|
| [backend/risk.py](backend/risk.py) | Thresholds, load rules, aggregation and ranking |
| [backend/evaluation.py](backend/evaluation.py) | Journey evaluation from routes and checkpoint weather |
| [backend/routing.py](backend/routing.py) | Checkpoints, ETAs and segment vertex indices |
| [backend/tomtom.py](backend/tomtom.py) | Search and truck routing adapter |
| [backend/open_meteo.py](backend/open_meteo.py) | Forecast retrieval and ETA matching |
| [backend/heatmap.py](backend/heatmap.py) | Corridor grid and 49 forecast frames |
| [backend/journeys/route_cache.py](backend/journeys/route_cache.py) | 10-minute normalized TomTom cache |
| [frontend/src/Planner.tsx](frontend/src/Planner.tsx) | Live planner shell |

## Contracts and project documents

The [OpenAPI 3.1 contract](contracts/openapi.yaml) defines the request and response shapes. Vite generates TypeScript declarations before development, type checking and building. Django evaluates the [synthetic inputs](contracts/three-route-input.json) and Python tests compare its results with the [expected response](contracts/three-route.json). Live precipitation uses the hour ending at or immediately after the ETA. Wind interpolates between adjacent valid readings.

| File | Content |
|---|---|
| [AGENTS.md](AGENTS.md) | Agent operating instructions, precedence, guardrails |
| [02-core-algorithm.md](docs/02-core-algorithm.md) | Checkpoint, ETA, risk, aggregation, ranking and examples |
| [openapi.yaml](contracts/openapi.yaml) | Implemented HTTP contract |
| [release.md](docs/release.md) | Single-host release, backup, API workflow and Loom outline |
| [performance-results.md](docs/performance-results.md) | Local measurements and remaining caveats |
| [08-decisions-and-references.md](docs/08-decisions-and-references.md) | Decision log, open questions, sources and caveats |
| [01-requirements.md](docs/01-requirements.md) | Assignment scope and acceptance |
| [03-architecture-and-api.md](docs/03-architecture-and-api.md) | Stack, modules, persistence and endpoints |
| [04-frontend-and-design.md](docs/04-frontend-and-design.md) | UI direction and implemented frontend files |
| [05-performance-and-testing.md](docs/05-performance-and-testing.md) | Caching, test design and measurement goals |
| [06-deployment-and-monorepo.md](docs/06-deployment-and-monorepo.md) | One EC2 host, Compose services and repository layout |
| [07-implementation-roadmap.md](docs/07-implementation-roadmap.md) | What shipped and what remains |
| [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) | Phase verification log |
| [TOMTOM_PREFLIGHT.md](TOMTOM_PREFLIGHT.md) | TomTom Maps v1 feasibility notes |

## Architecture

Local development uses Vite on `5173` and Django on `8000`. Production uses Nginx for the React build and HTTPS, Gunicorn for Django, and PostgreSQL on one host.

```mermaid
flowchart TD
    U[React planner] --> A[Django REST API]
    A --> R[TomTom geocoding and routing]
    A --> W[Open-Meteo weather]
    A --> C[Checkpoint and ETA engine]
    C --> E[Risk classification and load adjustment]
    W --> E
    E --> S[Segment aggregation and recommendation]
    S --> P[(PostgreSQL)]
    A --> H[Independent corridor weather grid]
    H --> U
    U --> M[MapTiler map and raster overlay]
```

**Deployment:** a single monorepo; one EC2 virtual machine running Nginx (serving compiled React), Django/Gunicorn and PostgreSQL containers. No app runtime is needed for the static frontend.

## Scope discipline

- Required weather model: wind, rain, snow only; load-dependent adjustment applies to wind only.
- Safety model is an assessment-specific heuristic, not validated real-world routing or legal advice.
- Three routes requested; actual valid alternatives may be fewer. Never fabricate routes.
- Route risk is based on checkpoint arrival times; the 0–48 hour slider is a separate forecast visualization.
- PostgreSQL is a selected persistence layer, not where business rules are implemented.
- Hosting and the Loom recording require a deployment target.
