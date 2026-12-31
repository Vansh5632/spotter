# AGENTS.md — Weather-Aware Truck Routing

**Project:** Spotter full-stack developer assessment  
**Status:** Deployed on 2026-12-30. The [live app](https://spotter-assignment.vansh.si/) passed the Chicago–Detroit journey and forecast checks. See the [release guide](docs/release.md) for deployment and recovery. The Loom recording is pending.

## Read before changing the repo

1. [README.md](README.md) — setup, walkthrough, source map and current docs.
2. [docs/02-core-algorithm.md](docs/02-core-algorithm.md) — normative business logic.
3. [contracts/openapi.yaml](contracts/openapi.yaml) — implemented HTTP contract.
4. [docs/release.md](docs/release.md) — single-host release, API workflow and Loom outline.
5. [docs/08-decisions-and-references.md](docs/08-decisions-and-references.md) — decisions, open items and limits.
6. [docs/01-requirements.md](docs/01-requirements.md) — assignment and acceptance criteria.
7. [docs/03-architecture-and-api.md](docs/03-architecture-and-api.md) — architecture, data and contracts.
8. [docs/04-frontend-and-design.md](docs/04-frontend-and-design.md) — UI direction.
9. [docs/05-performance-and-testing.md](docs/05-performance-and-testing.md) — caching, tests and measurements.
10. [docs/06-deployment-and-monorepo.md](docs/06-deployment-and-monorepo.md) — infrastructure and repository.
11. [docs/performance-results.md](docs/performance-results.md) — local evidence.

[docs/07-implementation-roadmap.md](docs/07-implementation-roadmap.md) is sequencing history. [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) keeps the phase verification log.

## Non-negotiable instructions for coding agents

- Implement the PDF requirements and agreed core algorithm first. Do not change thresholds, risk ranking, load rules, 1–5 scores or hard No Travel eligibility without explicit approval.
- Keep weather risk restricted to wind, rain and snow, with load applied only to the wind risk. Additional real-world weather factors (gusts, crosswinds, visibility, ice, flooding, etc.) were deliberately excluded from the scoring scope; do not add them as features or inputs.
- Use React + TypeScript + Vite and Django + Django REST Framework, PostgreSQL, TomTom, Open-Meteo and MapTiler SDK as agreed. Request approval before changing providers or major architectural choices; a provider feasibility check is not a license to switch silently.
- Make the backend authoritative for classification, aggregation and recommendation. Frontend controls only presentation; the timeline must never rerank routes.
- Unknown data must not be imputed as zero or Low risk. A known No Travel condition overrides unknown weather. Do not label incomplete or restricted routes as recommended.
- Compute distances along actual route geometry and ETAs using cumulative provider durations, not straight-line distances or a single constant speed for the entire route.
- Keep weather and load rules independent of external providers, API views, ORM and UI. Test core functions with deterministic fixtures before integration.
- Implement a single monorepo, one AWS EC2 host, Docker Compose with Nginx/React build, Django/Gunicorn and PostgreSQL services. Do not add additional hosts, Kubernetes, RDS, separate frontend hosting or unnecessary microservices.
- Build an original map-first logistics UI. Use Phosphor, Meteocons, Manrope, IBM Plex Mono, and custom markers. Do not copy existing proprietary interfaces.
- Do not commit secrets, credentials, provider responses with licensing restrictions, or sensitive journey data. Follow attribution and storage terms. Clearly disclose model limitations; this is a pre-trip decision-support demonstration, not a safety guarantee.
- Implement only the assignment and agreed scope. No auth product, fleet management, turn-by-turn navigation, payments or unrelated features.
- Keep documentation updated when implementation reveals a constraint. Surface open decisions (see doc 08) instead of introducing hidden assumptions. Never claim tests or live integrations passed without evidence.
- After complete verification of a change, update the affected docs before handoff. Write only observed results, remaining limits and current file or command names. Do not leave README, OpenAPI, release notes or decision records describing the previous behavior.

## Agent procedure

Before code: inspect repository state; read these docs; verify API entitlements/sample responses early; make a small plan mapping each task to requirements and tests. During code: use focused changes, run relevant tests, record decisions and limitations, preserve existing work. After complete verification of the change: update the affected documentation with the observed outcomes. At handoff: report files changed, tests run and their outcomes, unresolved blockers, and the next dependency. The roadmap is completed sequencing history, not permission to change requirements.

**Precedence:** original assignment PDF for explicit requirements > approved algorithm/architecture decisions recorded here > proposed defaults and roadmap. If these conflict, report the conflict and ask for a decision; do not silently reinterpret the PDF.
