# AGENTS.md — Weather-Aware Truck Routing

**Project:** Spotter full-stack developer assessment  
**Status:** Planning baseline, revision 1 — 2026-12-29. No application or repository implementation has been completed yet.

## Read before implementing

1. [README.md](README.md) — scope and document map.
2. [docs/01-requirements.md](docs/01-requirements.md) — assignment and acceptance criteria.
3. [docs/02-core-algorithm.md](docs/02-core-algorithm.md) — normative business logic.
4. [docs/03-architecture-and-api.md](docs/03-architecture-and-api.md) — architecture, data and contracts.
5. [docs/04-frontend-and-design.md](docs/04-frontend-and-design.md) — original UI direction.
6. [docs/05-performance-and-testing.md](docs/05-performance-and-testing.md) — optimization and verification.
7. [docs/06-deployment-and-monorepo.md](docs/06-deployment-and-monorepo.md) — infrastructure and repository.
8. [docs/07-implementation-roadmap.md](docs/07-implementation-roadmap.md) — suggested work order and deliverables.
9. [docs/08-decisions-and-references.md](docs/08-decisions-and-references.md) — assumptions, unresolved items and research.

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

## Agent procedure

Before code: inspect repository state; read these docs; verify API entitlements/sample responses early; make a small plan mapping each task to requirements and tests. During code: use focused changes, run relevant tests, record decisions and limitations, preserve existing work. At handoff: report files changed, tests run and their outcomes, unresolved blockers, and the next dependency. The roadmap is a suggested sequencing plan, not permission to change requirements.

**Precedence:** original assignment PDF for explicit requirements > approved algorithm/architecture decisions recorded here > proposed defaults and roadmap. If these conflict, report the conflict and ask for a decision; do not silently reinterpret the PDF.
