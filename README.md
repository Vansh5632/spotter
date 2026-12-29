# Spotter — Weather-Aware Truck Routing

**Phase 1** provides a local React preview, Django REST Framework health endpoint, PostgreSQL, a shared API contract and tests. The preview displays the synthetic example from [the algorithm](docs/02-core-algorithm.md#10-worked-end-to-end-synthetic-example). The remaining journey operations are design contracts for later phases.

**Goal** — Help a truck driver compare route alternatives by weather at estimated arrival times, load-aware risk and travel duration. The [assignment](reference/fs-assessment-spotter.pdf) and [project instructions](AGENTS.md) define the scope.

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

Use [the environment template](.env.example) for variable names. Provider keys are optional for Phase 1. The development stack passes only the required settings to each service. PostgreSQL runs on the internal network. Django applies migrations after database readiness, then Vite starts and proxies `/api` to Django.

```sh
export COMPOSE_FILE=docker-compose.dev.yml
docker compose up -d --build --wait --wait-timeout 120
docker compose ps
curl -fsS http://127.0.0.1:8000/api/v1/health/
curl -fsS http://127.0.0.1:5173/api/v1/health/
```

Both endpoints should return `{"status":"ok"}`. Open [the development preview](http://127.0.0.1:5173/) to see the three routes, the recommendation for B and the exclusion of C. The preview is development-only. The production build currently displays API health.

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

The backend uses Python 3.12, Django 5.2, DRF 3.16 and [uv.lock](backend/uv.lock). The frontend uses Node 22, React 19, TypeScript and Vite with [package-lock.json](frontend/package-lock.json). For host development, run `uv sync --locked` in `backend/` and `npm ci` in `frontend/`. Use Compose for database tests. A fresh host checkout needs `npm run generate:types` before editor type checking.

## Contracts and project documents

The [OpenAPI 3.1 contract](contracts/openapi.yaml) defines the request and response shapes. Vite generates TypeScript declarations from it before development, type checking and building. Python tests validate the [shared JSON example](contracts/three-route.json), and React imports the same file in the development preview. The example uses illustrative geometry and UTC timestamps. Its checkpoint weather comes directly from the worked example, independent of the proposed hourly matching policy.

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
- Live journey evaluation, interactive maps, hosting and the Loom recording are future work.
