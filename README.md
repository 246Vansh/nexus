# Nexus

Nexus is a multi-tenant B2B software platform under development.

This repository is the central monorepo for Nexus architecture, documentation, prototypes, and future application modules.

## Repository Structure

- `backend/` — FastAPI, Strawberry GraphQL, Celery and Alembic (Python).
- `frontend/` — Nuxt single-page application (TypeScript).
- `infra/` — Dockerfiles. The local stack is `compose.yaml`.
- `docs/` — Requirements, architecture, security documentation, roadmap, and ADRs.
- `prototypes/` — Experimental and independently developed technical prototypes.

## Quick Start

```bash
cp .env.example .env   # then set the five passwords
docker compose up --build --wait
```

Open <http://localhost:3000>. Setup, checks and common surprises: [Developer Onboarding](docs/ONBOARDING.md).

## Current Prototypes

- `g2-db-security/` — Database security prototype.
- `g2-celery-engine/` — Celery worker and task execution prototype.

## Documentation

- [Developer Onboarding](docs/ONBOARDING.md)
- [Project Requirements](docs/PROJECT_REQUIREMENTS.md)
- [System Architecture](docs/SYSTEM_ARCHITECTURE.md)
- [Development Roadmap](docs/DEVELOPMENT_ROADMAP.md)
- [Phase 2 Plan and Status](docs/PHASE_2_PLAN.md)
- [Security](docs/SECURITY.md)
- [Architecture Decision Records](docs/decisions/)

## Development Status

Nexus is under active development. Phase 2 has started with the database bootstrap (roles, access and empty schemas) and is not complete. Database migrations are on hold; the only exemption, for CI disposable test clusters, is conditional ([roadmap](docs/DEVELOPMENT_ROADMAP.md) §1.1). The application has no features yet and is not ready for production.

## Repository Strategy

All future Nexus modules will be maintained in this repository.
Existing prototype Git history will be preserved when integrated.