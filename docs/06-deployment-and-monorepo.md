# 06 — Monorepo, deployment and DevOps

## 1. Approved infrastructure boundary

**One AWS EC2 virtual machine**, Ubuntu LTS, Docker and Docker Compose. All services run on that same host. Based on the design clarification, use one host with three service containers, not three EC2 instances and not a single multi-process Docker image. No separate production frontend server: the Nginx image builds React in a multi-stage build and serves the static production assets.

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

A single host is an assessment-friendly cost/operational choice, not highly available production infrastructure. PostgreSQL data must survive container recreation. Persistent storage on same EC2 host is not a substitute for an independent backup if production resilience later becomes necessary.

**Do not add** RDS, load balancer, Kubernetes, multiple compute instances, external frontend host, Redis or a microservice/broker tier initially. GitHub Actions runs CI; it is not another application host.

## 2. Monorepo layout

```text
weather-aware-truck-routing/
  AGENTS.md
  README.md
  frontend/
    src/
    public/
    tests/
    package.json
    package-lock.json
    vite.config.ts
    tsconfig.json
    .env.example
  backend/
    config/
    apps/
    common/
    tests/
    manage.py
    requirements.txt
    Dockerfile
    .env.example
  infrastructure/
    nginx/
      Dockerfile
      default.conf
    scripts/
      deploy.sh
      backup.sh
  docs/
    01-requirements.md
    02-core-algorithm.md
    03-architecture-and-api.md
    04-frontend-and-design.md
    05-performance-and-testing.md
    06-deployment-and-monorepo.md
    07-implementation-roadmap.md
    08-decisions-and-references.md
  .github/
    workflows/
      ci.yml
      deploy.yml
  docker-compose.yml
  docker-compose.dev.yml
  .env.example
  .gitignore
```

Single Git repo, independently pinned frontend/backend dependency sets. No Nx/Turborepo required. Maintain root README as actual setup and hosted demo instructions once implemented; retain the planning documents. Local-only or provider-sensitive inputs must not be committed.

## 3. Compose services and access

| Service | Responsibility | Interface |
|---|---|---|
| nginx | React static assets, SPA fallback, reverse proxy to Django, HTTPS | Public 80/443, redirect HTTP to HTTPS in production |
| backend | Gunicorn, Django, DRF, provider integration | Internal only (e.g. 8000 on Compose network) |
| db | PostgreSQL and database cache | Internal only, default 5432; persistent named volume |

Dev Compose may hot-reload React/Django and expose only necessary local ports. Production uses immutable builds. API requests under /api/v1/ must reach Django (not SPA fallback); preserve proper forwarded headers, configure trust, body limits, upstream timeouts. Serve same origin to avoid unnecessary CORS. Use healthchecks, DB readiness before migrations, graceful stop/restart, logs with rotation. Consider static Django admin requirements only if actually used; no public database/admin surface required. Use explicit pinned service image versions and compatible DB migration procedure.

Illustrative commands (will work only after repository files are created):
```sh
# Development
docker compose -f docker-compose.dev.yml up --build
# Production build/start after env/configuration and migration plan
docker compose up -d --build
```

## 4. Configuration and secrets

Proposed names; finalize in actual env templates.

| Setting | Use |
|---|---|
| DJANGO_SECRET_KEY, DJANGO_DEBUG | Secure unique key; debug disabled in production |
| DJANGO_ALLOWED_HOSTS, CSRF_TRUSTED_ORIGINS | Explicit deployment origin(s) |
| POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD, DB_HOST, DB_PORT | Private connection |
| TOMTOM_API_KEY | Backend only |
| OPEN_METEO_API_KEY | Optional authorized commercial/account endpoint if required |
| VITE_MAPTILER_KEY | Public map key restricted where provider supports domain/origin restrictions |
| Forecast/routing/cache/timeouts | Explicit validated settings, not hidden constants |
| Public hostname / TLS | Selected when deploy environment is confirmed |

Commit only templates with placeholders. Do not bake server keys into images/static build or expose them as VITE_* variables. Do not pass credentials in logs or docs. EC2 security group: public required HTTP/HTTPS only; administrative SSH restricted to authorized sources (or a known secure administrative method); no public backend or PostgreSQL ports. Keep OS and images maintained. Enforce HTTPS and correct CSRF/cookie/security settings before exposing the hosted application. Configure request throttling, upstream timeouts, usage/cost limits. Credentials, account limits and DNS/certificate access must be supplied/verified; never invent them.

## 5. CI/CD and deployment sequence

1. Commit to a single repo; CI runs lint/typecheck/backend+frontend tests/build/fixture E2E.
2. Only approved verified branches/releases can deploy. Store deployment credentials in authorized secrets; never expose to untrusted PRs.
3. Build or pull versioned immutable images for backend and Nginx+React using reproducible dependency locks.
4. Connect to the single EC2 host by approved deployment mechanism; provision OS/Docker/Compose and restricted network access.
5. Back up authorized persistent data before migrations; run Django migrations once with DB ready and check exit status.
6. Start/update Compose stack, ensure service health and public TLS works; test static assets, /api/v1/health/, journey evaluation, persisted retrieval and heatmap on hosted environment.
7. If update fails, retain logs with secrets redacted, restore prior image/config as appropriate and verify database migration compatibility/backup before rollback. Never blindly delete persistent volumes.
8. Document manual recovery, volume/backup restore, restart and redeploy instructions. For the assessment, monitor disk, DB/cache growth, CPU/RAM and provider quotas.

Use one EC2 compute host only; exact instance type, region, public DNS/TLS and automated vs manually approved deploy steps are not fixed (doc 08). Do not allocate paid resources or change a live environment without authorization. EC2 instance reachability, backup/restore and full compose startup need actual verification.

### Production forecast cache verification

**Pending P7 — QA and DevOps with Integration.** Run this check on the deployed Django service with its PostgreSQL cache. Use a public test location and a fixed UTC forecast window. Keep the coordinates, variables, units and model selection identical. Start with an uncached request and use the configured expiry. The times below assume the provisional 15-minute lifetime.

| Check | Expected evidence |
|---|---|
| First request | Cache miss, one Open-Meteo call, and recorded `retrieved_at` and `expires_at`. |
| Five minutes later | Cache hit, zero new provider calls and the original retrieval timestamp. |
| Just after expiry | Cache miss, a new provider call and a later retrieval timestamp. Forecast values may be identical. |

Record the UTC timestamps, cache outcomes and upstream call counts from redacted Django logs. In staging, simulate a provider outage after expiry and verify unavailable readings become Unknown under the agreed risk rules.

Check the live response for issuance metadata. If absent, keep `forecast_issued_at` null and label the displayed time as retrieval. Report the model run age as unverified. Open-Meteo's individual model updates cannot identify the run behind a specific Best Match response. [Model update metadata](https://open-meteo.com/en/docs/model-updates)

## 6. Submission deliverables

- GitHub monorepo with code, lockfiles, migration files, explicit setup/env docs, tests, source overview, algorithms and assumptions, deployment and troubleshooting.
- Hosted HTTPS application URL that the evaluator can open and use without unnecessary signup (still isolate anonymous journey data via session ownership).
- 5–10 minute Loom walkthrough: demonstrate inputs, three alternatives (when available), an ETA-based weather checkpoint with load adjustment, risk miles and rationale, selecting an excluded route, independent weather slider, missing/no eligible behavior if practical, architecture/test summary and known limitations.
- Include genuine measured benchmarks and test outcomes; never claim deployed, live or verified before it is true.
