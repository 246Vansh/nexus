# Nexus

Nexus is a multi-tenant B2B software platform under development.

This repository is the central monorepo for Nexus architecture, documentation, prototypes, and future application modules.

## Repository Structure

- `docs/` — Requirements, architecture, security documentation, roadmap, and ADRs.
- `prototypes/` — Experimental and independently developed technical prototypes.

## Current Prototypes

- `g2-db-security/` — Database security prototype.
- `g2-celery-engine/` — Celery worker and task execution prototype.

## Documentation

- [Project Requirements](docs/PROJECT_REQUIREMENTS.md)
- [System Architecture](docs/SYSTEM_ARCHITECTURE.md)
- [Development Roadmap](docs/DEVELOPMENT_ROADMAP.md)
- [Security](docs/SECURITY.md)
- [Architecture Decision Records](docs/decisions/)

## Development Status

Nexus is under active development. The current repository contains documentation and prototypes, not a completed production application.

## Repository Strategy

All future Nexus modules will be maintained in this repository.
Existing prototype Git history will be preserved when integrated.