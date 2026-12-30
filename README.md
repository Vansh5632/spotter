# Spotter — Weather-Aware Truck Routing

Spotter uses TomTom truck routes, Open-Meteo hourly forecasts and the MapTiler SDK. The React planner submits trips to Django REST Framework. PostgreSQL stores permitted evaluations and temporary forecast samples. The synthetic example exercises [the algorithm](docs/02-core-algorithm.md#10-worked-end-to-end-synthetic-example).

**Goal** — Help a truck driver compare route alternatives by weather at estimated arrival times, load-aware risk and travel duration. The [assignment](reference/fs-assessment-spotter.pdf) and [project instructions](AGENTS.md) define the scope.

**Current status** — The development stack and the isolated production build have passed local verification. The [release guide](docs/release.md) covers the single-EC2 setup, backup, restore, API workflow, limitations and demo outline. Hosted verification requires an approved target.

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

Use [the environment template](.env.example) for variable names. Live location search and routing require `TOMTOM_API_KEY`. The development stack passes only the required settings to each service. PostgreSQL runs on the internal network. Django applies migrations after database readiness, then Vite starts and proxies `/api` to Django.

```sh
export COMPOSE_FILE=docker-compose.dev.yml
docker compose up -d --build --wait --wait-timeout 120
docker compose ps
curl -fsS http://127.0.0.1:8000/api/v1/health/
curl -fsS http://127.0.0.1:5173/api/v1/health/
```

Both endpoints should return `{"status":"ok"}`. Open [the planner](http://127.0.0.1:5173/), select Chicago and Detroit from the suggestions, choose a future departure in Chicago time, enter cargo weight and select **Evaluate routes**. The weather service uses Open-Meteo's free noncommercial API. Forecasts are estimates. Truck restrictions depend on provider coverage and the vehicle information available.

When TomTom marks a localized truck restriction or closure, Spotter can make one additional truck routing request around the affected area. Look for **Detour** on the route card and dashed purple lines on restricted roads. If no eligible route is available, check the marked sections and edit the trip. The weather score describes forecast conditions only.

Select **Forecast** on the live map to load wind, rain and snow for the entire corridor. Hour zero is the UTC hour of evaluation. The slider uses the downloaded frames through +48 h. It leaves checkpoint ETAs and recommendations intact.

Open [the development preview](http://127.0.0.1:5173/?preview) to test without routing or forecast calls. With 45,000 lb and 25-mile spacing, B wins and C is excluded. Select C and inspect mile 50 to see the load rule. Enter zero cargo to make C eligible. At 10-mile spacing, additional checkpoints lack weather and no route qualifies.

Full snapshots require verified permission to retain geocoding and route geometry. The default stores derived summaries only and the complete journey is available on the current page. Set `RETAIN_ROUTE_GEOMETRY=1` only if the terms permit this use and the 15-minute retention period. Retrieval uses the originating session. A snapshot is historical. Forecast samples expire 15 minutes after retrieval and expired rows are removed on the next evaluation.

The local Compose stack enables `SPOTTER_PREVIEW=1` for the development-only `POST /api/v1/preview/evaluate/` endpoint. It uses a fixed clock, places and departure. Set `VITE_MAPTILER_KEY` in the root `.env` for the public basemap. Without a key or WebGL, the preview uses a labeled route diagram. The example uses illustrative geometry in southern England and the stated UTC times. The production build excludes the preview.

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

The backend uses Python 3.12, Django 5.2, DRF 3.18 and [uv.lock](backend/uv.lock). The frontend uses Node 22, React 19, TypeScript and Vite with [package-lock.json](frontend/package-lock.json). For host development, run `uv sync --locked` in `backend/` and `npm ci` in `frontend/`. Use Compose for database tests. A fresh host checkout needs `npm run generate:types` before editor type checking.

Run `npm ci`, `npx playwright install chromium` and `npm run test:e2e` from `frontend/` with the development stack running. The browser test intercepts provider traffic. With a configured public map key it uses the SDK with a local style. Without a key it exercises the diagram. See the [performance report](docs/performance-results.md) for benchmark instructions and limitations.

## Contracts and project documents

The [OpenAPI 3.1 contract](contracts/openapi.yaml) defines the request and response shapes. Vite generates TypeScript declarations before development, type checking and building. Django evaluates the [synthetic inputs](contracts/three-route-input.json) and Python tests compare its results with the [expected response](contracts/three-route.json). Live precipitation uses the hour ending at or immediately after the ETA. Wind interpolates between adjacent valid readings.

See the [implementation checklist](IMPLEMENTATION_PLAN.md) and [TomTom preflight report](TOMTOM_PREFLIGHT.md) for current status.

| File | Content |
|---|---|
| [AGENTS.md](AGENTS.md) | Agent operating instructions, precedence, guardrails |
| [01-requirements.md](docs/01-requirements.md) | Explicit PDF scope, deliverables, acceptance |
| [02-core-algorithm.md](docs/02-core-algorithm.md) | Finalized checkpoint, ETA, risk, aggregation, ranking and examples |
| [03-architecture-and-api.md](docs/03-architecture-and-api.md) | Stack, service boundaries, models, endpoint contracts |
| [04-frontend-and-design.md](docs/04-frontend-and-design.md) | UI direction, components, map and forecast timeline |
| [05-performance-and-testing.md](docs/05-performance-and-testing.md) | Caching, optimizations, test plan, benchmarks |
| [06-deployment-and-monorepo.md](docs/06-deployment-and-monorepo.md) | One EC2 host, three services, repo and delivery |
| [07-implementation-roadmap.md](docs/07-implementation-roadmap.md) | Work packages, dependencies, exit criteria |
| [08-decisions-and-references.md](docs/08-decisions-and-references.md) | Decision log, open questions, sources and caveats |

## Quick architecture

```mermaid
flowchart TD
    U[React dashboard] --> N[Nginx]
    N --> A[Django REST API and journey orchestrator]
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

**Deployment:** a single GitHub monorepo; one EC2 virtual machine running Nginx (serving compiled React), Django/Gunicorn and PostgreSQL containers. No app runtime is needed for the static frontend.

## Scope discipline

- Required weather model: wind, rain, snow only; load-dependent adjustment applies to wind only.
- Safety model is an assessment-specific heuristic, not validated real-world routing or legal advice.
- Three routes requested; actual valid alternatives may be fewer. Never fabricate routes.
- Route risk is based on checkpoint arrival times; the 0–48 hour slider is a separate forecast visualization.
- PostgreSQL is a selected persistence layer, not where business rules are implemented.
- Hosting and the Loom recording require a deployment target.
