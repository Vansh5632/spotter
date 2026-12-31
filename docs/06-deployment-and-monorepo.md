# 06 — Monorepo, deployment and DevOps

## 1. Approved infrastructure boundary

**One AWS EC2 virtual machine**, Ubuntu LTS, Docker and Docker Compose. All services run on that same host. Use one host with three service containers, not three EC2 instances and not a single multi-process Docker image. No separate production frontend server: the Nginx image builds React in a multi-stage build and serves the static production assets.

```mermaid
flowchart TD
    B[Browser / HTTPS] --> N
    subgraph EC2[Single EC2 host]
      N[Nginx container: React static build and reverse proxy]
      D[Django container: Gunicorn and REST API]
      P[(PostgreSQL container)]
      V[(Persistent EBS-backed Docker volume)]
      N -->|Internal /api/v1/| D
      D -->|Private Compose network| P
      P --> V
    end
    D --> T[TomTom / Open-Meteo]
    B --> M[MapTiler basemap]
```

A single host is an assessment-friendly cost/operational choice, not highly available production infrastructure. PostgreSQL data must survive container recreation. Persistent storage on the same EC2 host is not a substitute for an independent backup.

**Do not add** RDS, load balancer, Kubernetes, multiple compute instances, external frontend host, Redis or a microservice/broker tier. GitHub Actions runs CI; it is not another application host.

Local development uses [docker-compose.dev.yml](../docker-compose.dev.yml): Vite on `127.0.0.1:5173` proxying `/api` to Django on `127.0.0.1:8000`. Production uses [docker-compose.yml](../docker-compose.yml): only Nginx is published.

## 2. Monorepo layout

```text
spotter/
  AGENTS.md
  README.md
  IMPLEMENTATION_PLAN.md
  TOMTOM_PREFLIGHT.md
  frontend/
    src/
    public/
    tests/
    package.json
    package-lock.json
    vite.config.ts
    tsconfig.json
    Dockerfile.dev
  backend/
    config/
    journeys/
    tests/
    manage.py
    pyproject.toml
    uv.lock
    Dockerfile
    Dockerfile.dev
  contracts/
    openapi.yaml
    three-route-input.json
    three-route.json
  infrastructure/
    nginx/
      Dockerfile
      default.conf
    scripts/
      deploy.sh
      backup.sh
      publish.sh
  docs/
  .github/
    workflows/
      ci.yml
      deploy.yml
  docker-compose.yml
  docker-compose.dev.yml
  .env.example
  .gitignore
```

The public GitHub monorepo uses independently pinned frontend and backend dependencies. [Deploy Spotter](../.github/workflows/deploy.yml) calls CI, builds both images on GitHub Actions and publishes them to GHCR. The runner uses [publish.sh](../infrastructure/scripts/publish.sh) to send the deployment files over SSH. The host runs [deploy.sh](../infrastructure/scripts/deploy.sh) with its private environment file.

## 3. Compose services and access

| Service | Responsibility | Interface |
|---|---|---|
| nginx | React static assets, SPA fallback, reverse proxy to Django, HTTPS | Public 80/443, redirect HTTP to HTTPS in production |
| backend | Gunicorn, Django, DRF, provider integration | Internal only in production; `127.0.0.1:8000` in development |
| db | PostgreSQL, snapshots, weather/route caches and throttle counters | Internal only; persistent named volume |

Development commands:

```sh
export COMPOSE_FILE=docker-compose.dev.yml
docker compose up -d --build --wait --wait-timeout 120
```

After completing the [host and GitHub setup](release.md#single-ec2-release), dispatch the release checks from the repository.

```sh
gh workflow run deploy.yml --ref main
```

API requests under `/api/v1/` reach Django. Production is same-origin. Healthchecks wait for database readiness before migrations. Service images are pinned. See [docs/release.md](release.md) for backup, restore and the API workflow.

## 4. Configuration and secrets

| Setting | Use |
|---|---|
| `DJANGO_SECRET_KEY`, `DJANGO_DEBUG` | Secure unique key; debug disabled in production |
| `DJANGO_ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` | Explicit deployment origin(s) |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | Private connection |
| `TOMTOM_API_KEY` | Backend only |
| `VITE_MAPTILER_KEY` | Public map key restricted where the provider supports domain/origin restrictions |
| `TLS_DIR` | Absolute certificate directory in production |

Open-Meteo currently uses the free noncommercial endpoint. The backend does not read `OPEN_METEO_API_KEY`.

Commit only templates with placeholders. Do not bake server keys into images or expose them as `VITE_*` variables. EC2 security group: public HTTP/HTTPS only; administrative SSH restricted; no public backend or PostgreSQL ports. Enforce HTTPS and correct CSRF/cookie/security settings before exposing the hosted application. Credentials, account limits and DNS/certificate access must be supplied; never invent them.

## 5. CI/CD and deployment sequence

1. Pushes and pull requests run CI. Application and deployment pushes to `main` or a manual dispatch run CI on the exact release commit.
2. Build both images on GitHub, push commit SHA tags to GHCR and verify the images.
3. Send Compose and release scripts over verified SSH. EC2 pulls the images using a temporary registry login.
4. Wait for PostgreSQL and run Django's deployment checks.
5. On updates, check the backup archive before running migrations. Create the shared throttle table if necessary.
6. Start the Compose stack, check health and public TLS, then test static assets, `/api/v1/health/`, journey evaluation and heatmap on the hosted environment.
7. If an update fails, retain redacted logs and restore prior image/config as appropriate. Never blindly delete persistent volumes.
8. Document recovery, volume restore, restart and redeploy. Monitor disk, DB/cache growth, CPU/RAM and provider quotas.

Backups can contain session data, location data, unexpired snapshots and unexpired route-cache rows. The deployed host is a `t3.small` in Ohio (`us-east-2`) with 30 GB encrypted gp3 storage and a TLS certificate for the reviewer hostname. Do not allocate paid resources or change a live environment without authorization.

### Production forecast cache verification

The [production test results](performance-results.md#production-forecast-cache) show a cache hit after five minutes and a fresh provider call after the 15-minute expiry.

Run this check on the deployed Django service with its PostgreSQL cache. Use a public test location and a fixed UTC forecast window. Keep the coordinates, variables, units and model selection identical. Start with an uncached request and use the configured 15-minute expiry.

| Check | Expected evidence |
|---|---|
| First request | Cache miss, one Open-Meteo call, and recorded `retrieved_at` and `expires_at`. |
| Five minutes later | Cache hit, zero new provider calls and the original retrieval timestamp. |
| Just after expiry | Cache miss, a new provider call and a later retrieval timestamp. Forecast values may be identical. |

Record the UTC timestamps, cache outcomes and upstream call counts from redacted Django logs. In staging, simulate a provider outage after expiry and verify unavailable readings become Unknown under the agreed risk rules.

Check the live response for issuance metadata. If absent, keep `forecast_issued_at` null and label the displayed time as retrieval. Report the model run age as unverified. Open-Meteo's individual model updates cannot identify the run behind a specific Best Match response. [Model update metadata](https://open-meteo.com/en/docs/model-updates)

## 6. Submission deliverables

- GitHub monorepo with code, lockfiles, migration files, setup/env docs, tests, source overview, algorithms and assumptions, deployment and troubleshooting.
- [Hosted HTTPS application](https://spotter-assignment.vansh.si/).
- 5–10 minute Loom walkthrough. Still outstanding.
- Genuine measured benchmarks and test outcomes. Local results are in [performance-results.md](performance-results.md).
