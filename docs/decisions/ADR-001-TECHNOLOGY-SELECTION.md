# ADR-001: Technology Selection

| | |
|---|---|
| **Status** | **Accepted** by the project owner, 2026-12-19, **strictly within the scope in §10.1**: the items included in §10.1 point 1 are Accepted; the items in §10.1 point 3 are excluded and stay with their own ADRs, gates or open questions; the §10.1 point 2 items remain open for Phase 1 (G1 verification part). Earlier separate decisions of the same date, now within that scope: (1) **Accepted** — the four runtime versions (§2.1); (2) **Accepted** — Psycopg 3 as the single PostgreSQL driver, minimum 3.2.10 (§2.1, §6.2); (3) **Approved** — `pydantic-settings` as an additional dependency for configuration and settings validation (§5.4). This acceptance did not pass gate G1; G1 was passed by a separate project-owner decision on 2026-12-22 ([DEVELOPMENT_ROADMAP](../DEVELOPMENT_ROADMAP.md) §1.1). |
| **Date** | 2026-12-12 |
| **Deciders** | **Project owner** (deciding party). Formal acceptance of this ADR, in whole or in part, is a project-owner decision; review comments from others are input to that decision, not approval. |
| **Supersedes** | — |
| **Related** | [PROJECT_REQUIREMENTS](../PROJECT_REQUIREMENTS.md), [SYSTEM_ARCHITECTURE](../SYSTEM_ARCHITECTURE.md). Follow-up ADRs: [ADR-002](ADR-002-FRONTEND-QUALITY-TOOLING.md) to [ADR-009](ADR-009-RICH-TEXT-FORMAT.md) (see §11). |
| **Revised** | 2026-12-12, revision 2: cross-references to follow-up ADRs only. Revision 2.1: runtime versions proposed (§2.1), file-transfer statement corrected (§3.3), §9 gap list updated. Revision 2.2: runtime facts verified with sources (§2.1); Redis licensing gate (§2.2, §7.1). 2026-12-19: the four §2.1 runtime versions accepted by the project owner (PostgreSQL with a minimum of 18.7); Psycopg 3 accepted by the project owner as the single PostgreSQL driver, minimum 3.2.10 (§2.1, §6.2); `pydantic-settings` approved by the project owner as an additional dependency for configuration and settings validation (§5.4, §11); §2.1 compatibility verification unchanged. 2026-12-19 (governance): project owner named as the deciding party (header, §10); proposed acceptance scope added (§10.1); status wording reconciled (§2.1, §7.1, §9, §11). No decision changed. 2026-12-19 (governance, follow-up): every amendment under the §2.1 amend-on-failure rule requires the project owner's approval, is recorded in §2.1 and does not require a new ADR (§2.1, §10 exception); §10.1 limited to the specific items listed in its point 1, with the §5.4 entry accepting only the Strawberry/Pydantic layering principle, not the mapping mechanism (§5.3, `C-02`) or Strawberry's experimental Pydantic integration (§5.3, `R-04`). 2026-12-19: **ADR-001 formally accepted by the project owner** within the §10.1 scope and exclusions (Status, §10, §10.1); G1 not passed. 2026-12-20 (documentation correction): UUIDv7 recorded as selected by the project owner on 2026-12-19, subject to ADR-006 §2.2, with ADR-006 still Proposed (§9, §10.1, §11); the project owner's SQLAlchemy `>=2.0,<2.1` restriction recorded as applying to G1 verification only (§2.1, §10.1); §2.1 verification status reconciled with the isolated G1 evidence; §6.2 decision record separated into its own paragraph. No decision, ADR status or gate status changed. 2026-12-24 (documentation reconciliation): status text aligned with the G1 and ADR-005 decisions of 2026-12-22, as confirmed and clarified by the project owner on 2026-12-24 (Status, §2.1, §5.4, §6.2, §8, §9, §10, §10.1, §11); acceptance scope unchanged. **No technology selection in the §2 table was changed.** 2026-12-24 (status): A5-3 of ADR-005 recorded as Closed by the project owner (§10.1, §11); nothing else changed. |

## 1. Context

Nexus is a multi-tenant B2B SaaS platform whose first product is a project management application (see [PROJECT_REQUIREMENTS](../PROJECT_REQUIREMENTS.md)). The project brief already proposed a technology stack and architectural style. This ADR records **why** each part was selected, the alternatives that were considered, and the consequences the team accepts by choosing it.

The stack itself is **agreed** in the brief. The rationale and trade-offs written here are this document's contribution and are open to review. Where the stack leaves a gap, this ADR names it and does **not** fill it: each gap becomes a future ADR.

## 2. Decision Summary

| Layer | Selected | Primary alternatives considered |
|---|---|---|
| Architecture style | Modular monolith | Microservices; traditional layered monolith |
| Tenancy model | Shared database, shared schema (`tenant_id` column) | Schema-per-tenant; database-per-tenant |
| Application API | GraphQL-first; REST for infrastructure and integrations | REST/OpenAPI-first; tRPC-style RPC |
| Frontend framework | Nuxt + Vue 3 | Next.js + React; SvelteKit; Vue 3 + Vite SPA |
| Frontend language | TypeScript | JavaScript |
| Styling | Tailwind CSS | CSS Modules; component library (Vuetify, PrimeVue) |
| Client state | Pinia | Vuex (legacy); composables only |
| Backend language | Python | TypeScript/Node.js; Go; Java/Kotlin |
| Web framework | FastAPI | Django (+ DRF / Graphene); Litestar; Flask |
| GraphQL server | Strawberry GraphQL | Graphene; Ariadne |
| Validation / settings | Pydantic (v2) | marshmallow; attrs + cattrs |
| Database | PostgreSQL | MySQL/MariaDB; MongoDB |
| ORM | SQLAlchemy 2.0 | Django ORM; SQLModel; Tortoise ORM; raw SQL |
| Migrations | Alembic | Django migrations; hand-written SQL migrations (e.g. dbmate) |
| Cache / broker | Redis | RabbitMQ; Memcached |
| Background jobs | Celery | RQ; Dramatiq; arq; Taskiq |
| Containers | Docker + Docker Compose | Local installs; Podman; Dev Containers |
| Python tests | Pytest | unittest |
| End-to-end tests | Playwright | Cypress; Selenium |
| Lint / format | Ruff | Flake8 + Black + isort |
| Type checking | Mypy | Pyright |
| Python packages | uv | Poetry; pip-tools; PDM |
| Frontend packages | pnpm | npm; Yarn |

### 2.1 Runtime versions — Accepted by the project owner, 2026-12-19 (proposed in revision 2.1, answers `OQ-21`)

> **Decision (project owner, 2026-12-19):** the four runtime versions in the table below are **Accepted**. This acceptance covers only these four runtime selections. The Psycopg minimum version (3.2.10) in this section is a **separate** project-owner decision of the same date, recorded with the driver choice in §6.2 (see "Consequences for Phase 1 pinning" below). Neither decision accepts the rest of this ADR or ADR-002, and neither passes gate G1. The compatibility checks under "Still to verify" below that are not marked complete remain required (G1 verification part, Phase 1); if any check fails, the affected version is changed by amending this section.

| Runtime | Accepted version | Status | Notes |
|---|---|---|---|
| Python | **3.14.11** | Accepted (project owner, 2026-12-19) | Includes `uuid.uuid7()` in the standard library ([ADR-006](ADR-006-PRIMARY-KEYS.md)) |
| Node.js | **26 LTS** | Accepted (project owner, 2026-12-19) | Frontend build and tooling only (SPA mode proposed, so no Node.js server in production) |
| PostgreSQL | **18.x, minimum 18.7** | Accepted (project owner, 2026-12-19) | Includes native `uuidv7()`. Never below 18.7 (security fixes). The exact patch tag is pinned in Phase 1. |
| Redis | **8.2.x**, extended-support branch | Accepted (project owner, 2026-12-19) | The exact patch version is pinned in Phase 1. Licensing is gate G8 (§2.2), not part of this acceptance. |

**Pinning rule.** When the repository foundation is created (Phase 1), every container image is pinned to an **exact patch tag** (for example a full `18.x` minor and patch, never `latest` or a bare major tag). The same versions are used in local development, CI and production.

**Verified against official release information (revision 2.2, checked 2026-12-12):**

| Fact | Status | Source |
|---|---|---|
| Python 3.14.11 exists (released 2026-12-08) | Confirmed | [python.org release page](https://www.python.org/downloads/release/python-31411/) |
| Node.js 26 is Active LTS (since 2026-10-28; Maintenance from 2027-10-20; end of life 2029-04-30) | Confirmed | [Node.js releases](https://nodejs.org/en/about/previous-releases), [nodejs/Release schedule](https://github.com/nodejs/release) |
| PostgreSQL 18.7 exists (released 2026-11-12). It fixes security vulnerabilities present in earlier 18.x releases. | Confirmed | [PostgreSQL 18.7 release notes](https://www.postgresql.org/docs/release/18.7/), [release announcement](https://www.postgresql.org/about/news/postgresql-187-1712-1616-1520-1425-and-19-rc-2-released-3442/) |
| Redis Open Source 8.2 is an **extended-support** release (end of life 2030-09-01) | Confirmed | [Redis Open Source version management](https://redis.io/docs/latest/operate/oss_and_stack/install/version-mgmt/) |
| Psycopg 3 supports Python 3.14 (added in 3.2.10) and PostgreSQL 18 (libpq support in 3.2.8). The project lists Python 3.10–3.14 and PostgreSQL 10–18. | Confirmed | [Psycopg 3 release notes](https://www.psycopg.org/psycopg3/docs/news.html), [psycopg.org](https://www.psycopg.org/) |

Consequences for Phase 1 pinning: PostgreSQL is pinned to **18.7 or a later 18.x patch**, never below 18.7 because of its security fixes (*Accepted* with the runtime versions, project owner, 2026-12-19). Psycopg is pinned to **3.2.10 or later** (*Accepted* by the project owner, 2026-12-19, with Psycopg 3 as the single PostgreSQL driver, §6.2). The exact Psycopg version is pinned in Phase 1, and its compatibility is verified there (G1 verification part).

**Still to verify (exit criteria of gate G1, [DEVELOPMENT_ROADMAP](../DEVELOPMENT_ROADMAP.md) §1).** Status after the isolated G1 verification checks of 2026-12-19 and the smoke run of 2026-12-22 (evidence preserved outside the repository). **G1 was passed by the project owner on 2026-12-22** at the threshold "install and one smoke test per library"; the evidence limitations are in DEVELOPMENT_ROADMAP §1.1. Checks marked complete are not repeated or re-run.

- **UUIDv7 capability ([ADR-006](ADR-006-PRIMARY-KEYS.md) §2.2) — complete.** Python 3.14.11 `uuid.uuid7()` and PostgreSQL 18.7 `uuidv7()` each returned version-7 UUIDs.
- **Celery's Redis transport on Redis 8.2 — complete.** A Celery 5.7.0 task round-trip succeeded on Redis server 8.2.3 with Python 3.14.11. The Redis image tag and digest were not recorded; they belong to the container-tag check below.
- **Every other selected library and tool on Python 3.14.11 — accepted at the G1 threshold (2026-12-22, confirmed 2026-12-24), except that the Mypy check did not pass.** FastAPI, Strawberry, Pydantic, `pydantic-settings`, SQLAlchemy 2.0.59, Psycopg 3.3.10, Alembic, Celery, Ruff, Pytest and uv each passed a smoke test. Mypy ran but reported 2 errors on the smoke code (logged as `FAIL mypy`); no clean Mypy run is preserved. ***Mypy check closed in Phase 1, 2026-12-24:** strict Mypy 2.5.0 passes on the backend with Python 3.14.11, locally and in CI ([DEVELOPMENT_ROADMAP](../DEVELOPMENT_ROADMAP.md) §1.1).* *Record of 2026-12-19:* the selected Python packages, including `pydantic-settings` (approved 2026-12-19, §5.4), resolved with uv for Python 3.14.11 and were installed in a Python 3.14.11 environment. SQLAlchemy was restricted by the project owner to `>=2.0,<2.1` for this G1 verification (resolved to 2.0.59; not a Phase 1 pin). Ruff and Mypy ran in that environment (one-file check, default configuration; results preserved), as did Celery (above). Import/load checks of FastAPI, Strawberry, Pydantic, `pydantic-settings` and Alembic were performed in the same Python 3.14.11 environment (G1 import/version check script, preserved); the script's output was not preserved, so no preserved record of those results exists. SQLAlchemy 2.0.59 with Psycopg 3.3.10 ran live against PostgreSQL 18.7 in the re-run of the 15 SQLAlchemy-dependent G2 tests, with the expected results. *(The import/load output was preserved by a re-run on 2026-12-21.)*
- **Nuxt and the ADR-002 tools on Node.js 26 — met at the G1 threshold (2026-12-22).** On Node.js 26.15.1, install, Prettier, ESLint, type check, Vitest and an SSR build passed; Playwright and axe were only loaded. On Node.js 26.13.1 (2026-12-21), browser and axe tests and an SPA build passed. TypeScript 7 fails with these tools; 6.0.3 passes. *Record of 2026-12-19:* The frontend scratch environment used Node.js 26.13.1. A scratch Nuxt project with the ADR-002 tools at exact versions was built there, and a Playwright run was recorded as passed. The build, type-check, Vitest, ESLint and Prettier runs have no preserved logs, and the only build used the SSR preset.
- **Exact container patch tags available at pin time — accepted for G1 (2026-12-22, confirmed 2026-12-24); nothing is pinned, and the pins stay open for Phase 1.** Exact Python and PostgreSQL tags were pulled; the exact Node.js and Mailpit tags were not resolved by name. ***Image-tag check closed in Phase 1, 2026-12-24:** `python:3.14.11-slim-trixie`, `node:26.15.1-trixie-slim`, `postgres:18.7-trixie` and `redis:8.2.13-bookworm` are pinned by exact patch tag in the repository. Mailpit `v1.35.1` resolves by name; it is not used yet. Pinning by digest stays Open.* The two PostgreSQL digests are rebuilds of the same tag, both 18.7 (registry check, 2026-12-21). *Record of 2026-12-19:* Two different PostgreSQL `18.7-trixie` digests appear in the evidence and are not reconciled; the Redis 8.2.x tag and digest were not recorded.

The 15-test SQLAlchemy re-run does not cover the rest of the G2 suite. On 2026-12-24 the full suite passed on Python 3.14.11 (850 passed), but the raw output was not archived. The written G2 reassessment required by the G1/G2 sequencing deviation ([DEVELOPMENT_ROADMAP](../DEVELOPMENT_ROADMAP.md) §1.1) remains open.

If any of these fails, the affected version is changed by amending this section. It is not worked around silently. Every amendment under this rule requires the project owner's approval and is recorded in this section (§2.1); such an amendment does not require a new ADR (§10).

### 2.2 Redis licensing — decision gate (revision 2.2)

**Fact.** From Redis 8 onwards, Redis Open Source is **tri-licensed**: users may choose **RSALv2**, **SSPLv1** or **AGPLv3** ([Redis licenses](https://redis.io/legal/licenses/)). Redis's own page states that RSALv2 and SSPLv1 are not open-source licences and that AGPLv3 is OSI-approved. Each licence imposes different conditions.

**This ADR draws no legal conclusion** about which licence Nexus should choose or what obligations follow from using Redis as an internal broker, cache and rate-limit store.

**Licensing gate (gate G8, [DEVELOPMENT_ROADMAP](../DEVELOPMENT_ROADMAP.md) §1).** Before Redis is used in **any commercial deployment** (the private beta, or earlier if Nexus is offered to paying customers):

1. Qualified legal review of the three licence options against Nexus's intended use and distribution model.
2. A recorded decision: which licence Nexus relies on, **or** use of a managed Redis service (its own commercial terms apply, decided with `OQ-09`), **or** a proposal to replace Redis. A replacement is a technology change and needs its own ADR superseding §7.1.
3. Confirmation that no Redis source modifications are made without re-review.

This gate is defined for commercial deployment. Whether the licence review should also cover development and CI use is a question for that review, not a conclusion of this ADR. The question is tracked as `OQ-27`.

---

## 3. Architectural Style Decisions

### 3.1 Modular monolith

**Why selected.** A new product with one team and unclear domain boundaries gains most from fast iteration, simple deployment and transactional consistency. A modular monolith gives all three. It also enforces the internal boundaries (platform, projects, tasks, collaboration, notifications) that would make a later split into services possible.

**Alternatives.**
- *Microservices.* Rejected for now. They bring distributed transactions, network failure modes, per-service deployment and duplicated tenancy enforcement across services, all before product-market fit.
- *Unstructured monolith.* Rejected. With no boundaries it tends to decay into tight coupling that is expensive to undo.

**Advantages.** One deployment. ACID transactions across modules. Simple local development. Refactoring stays cheap. Tenancy is enforced in one place.

**Disadvantages.** Boundaries are enforced by convention and tooling, not by the network, so discipline is required. The application scales as a single unit, and one bad module can affect the whole process.

**Consequences.** Module boundaries and allowed dependencies must be documented ([SYSTEM_ARCHITECTURE](../SYSTEM_ARCHITECTURE.md) §3). Modules call each other only through their public service interfaces and never through each other's ORM models. An automated import-boundary check is desirable, but the tool is **not yet selected** and needs its own ADR.

### 3.2 Shared database, shared schema multi-tenancy

**Why selected.** It has the lowest cost per tenant and the simplest operations: one schema to migrate, one connection pool. It makes cross-tenant platform features (such as a user belonging to several tenants) straightforward, and it suits B2B SaaS with many small-to-medium tenants.

**Alternatives.**
- *Schema-per-tenant.* Stronger logical isolation. However, migration time grows linearly with tenant count, PostgreSQL catalog bloat appears with thousands of schemas, and connection and search-path management gets more complex.
- *Database-per-tenant.* The strongest isolation, and per-tenant backup and residency become simple. It costs the most and is the hardest to operate, and it is usually reserved for enterprise tiers.

**Advantages.** Cheap tenant onboarding (insert a row). Simple migrations. Efficient use of resources. Cross-tenant analytics are possible for the platform operator.

**Disadvantages.** **Isolation depends entirely on correct software (`R-01`).** A missing filter leaks data. Noisy-neighbour effects (`R-06`). Per-tenant restore, residency and hard deletion are harder (`OQ-11`). A dedicated tier for large customers is harder to offer later.

**Consequences.** Every tenant-owned table carries `tenant_id NOT NULL`, and every index used by tenant queries starts with `tenant_id`. Isolation is enforced in several independent layers ([TENANT_ISOLATION](../TENANT_ISOLATION.md)). Adopting PostgreSQL Row-Level Security as a backstop is **recommended** (`OQ-15`).

### 3.3 GraphQL-first application API; REST for infrastructure and integrations

**Why selected.** A project-management UI shows deeply related data (project → tasks → assignees → comments) on many differently shaped screens. GraphQL lets the frontend ask for exactly the shape it needs from a single, strongly typed schema, which avoids building a REST endpoint for every screen. The schema also serves as a typed contract for TypeScript code generation.

**Alternatives.**
- *REST + OpenAPI-first.* Simpler HTTP caching, more familiar, and FastAPI's native strength. Many screens would need several round trips or bespoke endpoints.
- *RPC (e.g. tRPC).* Requires TypeScript on both sides, so it does not fit a Python backend.

**Advantages.** Flexible queries for the frontend. A single typed schema. A natural fit for nested PM data. Introspection-driven tooling.

**Disadvantages.** N+1 query risk (mitigated by DataLoader). Expensive or abusive queries (mitigated by complexity limits). No HTTP caching for POST requests. Field-level authorization is more complex. File uploads do not fit well (`C-01`).

**Consequences.** DataLoader, query complexity controls and a consistent error model are mandatory from the start ([GRAPHQL_ARCHITECTURE](../GRAPHQL_ARCHITECTURE.md)). REST is limited to health and readiness probes, webhooks, and the authentication endpoints under `/auth/*`, including future identity-provider callbacks ([ADR-003](ADR-003-AUTHENTICATION-AND-SESSIONS.md) §2.5).

**File transfer (revision 2.1 correction).** There are **no REST file-transfer endpoints**. GraphQL manages file metadata and authorization and issues short-lived signed URLs. The browser uploads to and downloads from private object storage **directly**, so file bytes never pass through the API. This resolves the upload disadvantage above (`C-01`). The pattern is Agreed (review); the provider and the remaining details are **Deferred** to [ADR-008](ADR-008-OBJECT-STORAGE.md).

---

## 4. Frontend

### 4.1 Nuxt + Vue 3

**Why selected.** Vue 3's Composition API with `<script setup>` is productive and approachable. Nuxt adds conventions on top of it: file-based routing, layouts, route middleware, auto-imports, a plugin system and an optional server (Nitro). These conventions reduce the number of architectural decisions the team has to make.

**Alternatives.** *Next.js + React* has the largest ecosystem and talent pool. *SvelteKit* is fast and simple but has a smaller ecosystem. *A plain Vue 3 + Vite SPA* has fewer moving parts, but the team would then have to assemble its own routing, layout and middleware conventions.

**Advantages.** Strong conventions, good TypeScript support, a choice of SSR or SPA, and a mature ecosystem.

**Disadvantages.** Framework "magic" (auto-imports) can hide where things come from. Nuxt major-version upgrades take real effort. In SSR mode it adds a Node.js server tier (`R-08`).

**Consequences.** The rendering mode (SSR vs. SPA) must be decided (`OQ-04`). An authenticated B2B application gains little from SEO-oriented SSR, so **SPA mode (`ssr: false`) is the proposed default**, with any public marketing pages handled separately.

### 4.2 TypeScript

**Why selected.** Type safety across a large UI codebase, and the ability to type GraphQL operations generated from the backend schema.
**Alternatives.** Plain JavaScript, which is faster to start and weaker at scale.
**Advantages.** Refactoring safety, better IDE support, contracts generated from the schema.
**Disadvantages.** A build step and some typing overhead.
**Consequences.** A GraphQL code generator is needed to get the full benefit (`OQ-05`, proposed in [ADR-007](ADR-007-GRAPHQL-CLIENT.md)), and Nuxt type checking (`vue-tsc`) belongs in CI (`OQ-18`, [ADR-002](ADR-002-FRONTEND-QUALITY-TOOLING.md)).

### 4.3 Tailwind CSS

**Why selected.** Utility-first styling with a constrained design-token system. It keeps the UI consistent without a growing pile of bespoke CSS.
**Alternatives.** *CSS Modules / SCSS* rely on more convention. *Component libraries (Vuetify, PrimeVue)* are faster to start but harder to give a distinctive brand.
**Advantages.** Consistency, small production CSS, fast iteration.
**Disadvantages.** Verbose templates. Accessible interactive components (dialogs, menus, comboboxes) are not included and must be built or sourced.
**Consequences.** A decision is needed on headless accessible primitives, either built in-house or taken from a library. Any library would be an additional technology and needs an ADR.

### 4.4 Pinia

**Why selected.** Pinia is the official Vue state management library. It is typed, modular and integrates with Vue devtools.
**Alternatives.** Vuex (legacy). Plain composables with `provide`/`inject`.
**Advantages.** Simple API, TypeScript inference, SSR support.
**Disadvantages.** It tempts developers to copy server data into stores, creating duplicate sources of truth (`C-07`).
**Consequences.** Pinia is limited to **client and session state**: the authenticated user, the active tenant and UI preferences. Server data lives in the GraphQL client cache. Tenant-scoped stores must be resettable, because a tenant switch resets them ([ADR-004](ADR-004-TENANT-RESOLUTION.md) §2.4).

---

## 5. Backend

### 5.1 Python

**Why selected.** A productive language with a mature ecosystem for web services, data work and background processing. It has a large hiring pool and strong typing tools (Mypy).
**Alternatives.** *TypeScript/Node.js* would give one language across the stack. *Go* has excellent performance but is more verbose for CRUD-heavy domains. *Java/Kotlin* is robust but heavier.
**Advantages.** Developer velocity and a rich ecosystem.
**Disadvantages.** Lower raw throughput per process than Go or the JVM. The GIL limits CPU-bound parallelism (this matters little for an I/O-bound API). Two languages across the stack.
**Consequences.** Throughput scales horizontally through processes and containers. CPU-heavy work goes to Celery.

### 5.2 FastAPI

**Why selected.** An async-native ASGI framework with first-class Pydantic integration, dependency injection and good performance. Strawberry mounts into it as a router.
**Alternatives.** *Django* has a batteries-included admin, auth and ORM, but it is less async-friendly, and its ORM would conflict with SQLAlchemy. *Litestar* is technically strong with a smaller community. *Flask* is synchronous-first.
**Advantages.** Async I/O, dependency injection, automatic OpenAPI documentation for the REST endpoints, performance.
**Disadvantages.** No built-in admin, auth or ORM, so the team must choose and assemble more pieces itself, which raises the importance of `OQ-02`.
**Consequences.** Authentication, sessions and the admin tooling must be designed explicitly (authentication and sessions: [ADR-003](ADR-003-AUTHENTICATION-AND-SESSIONS.md)). The FastAPI dependency-injection system is used to build the per-request context (user, tenant, DB session).

### 5.3 Strawberry GraphQL

**Why selected.** Code-first GraphQL built on Python type hints and dataclasses. It is well maintained, async-capable, integrates with FastAPI, and includes DataLoader, permission classes and validation extensions (depth, aliases, tokens).
**Alternatives.** *Graphene* is older and has a less type-safe API. *Ariadne* is schema-first (SDL), so the schema and Python types must be kept in sync by hand.
**Advantages.** The schema is generated from typed Python, which works well with Mypy. It has built-in tools against N+1 queries and abusive queries.
**Disadvantages.** Its Pydantic integration is experimental (`R-04`). Its documentation is thinner than REST frameworks'. Releases are frequent and may contain breaking changes.
**Consequences.** Pin the version. Map explicitly between Strawberry types and domain/Pydantic models (`C-02`).

### 5.4 Pydantic (v2)

**Why selected.** Fast, typed data validation. It validates service-layer inputs, application configuration and settings (through `pydantic-settings`) and REST payloads. *`pydantic-settings` is an additional dependency, approved by the project owner on 2026-12-19 under working rule 3 for application configuration and settings validation. Its exact version is pinned in Phase 1, and its Python 3.14.11 compatibility was smoke-checked on 2026-12-22 (§2.1).*
**Alternatives.** marshmallow; attrs + cattrs.
**Advantages.** Performance (Rust core), FastAPI integration, clear error messages.
**Disadvantages.** It overlaps with Strawberry's own type system (`C-02`).
**Consequences.** Clear rule: **Strawberry types are the API contract, and Pydantic models are the service-layer input contract.**

---

## 6. Data

### 6.1 PostgreSQL

**Why selected.** A robust relational database with strong integrity guarantees, plus features this design relies on: **Row-Level Security** (tenant isolation backstop), JSONB, full-text search, partial and composite indexes, transactional DDL, and native UUID support.
**Alternatives.** *MySQL/MariaDB* has no native row-level security. *MongoDB* is a poor fit for highly relational PM data and multi-entity transactions.
**Advantages.** RLS, rich indexing, full-text search (which delays the need for a dedicated search engine), maturity, and wide managed-hosting availability.
**Disadvantages.** Vertical scaling limits for a single primary, which matters only at large scale (`OQ-10`). Operational expertise is required (vacuum, bloat, locks).
**Consequences.** Version **18.x, minimum 18.7**, is accepted by the project owner, 2026-12-19 (§2.1, `OQ-21`); the exact patch tag is pinned in Phase 1. The design should use PostgreSQL features deliberately rather than aiming for database portability.

### 6.2 SQLAlchemy 2.0

**Why selected.** The most capable Python ORM. It offers typed 2.0-style queries, async support, a unit-of-work session, and **session-level hooks (`do_orm_execute` + `with_loader_criteria`)** that can add tenant filters to every query automatically.
**Alternatives.** *Django ORM* is tied to Django. *SQLModel* is a thin layer over SQLAlchemy and Pydantic and adds coupling. *Tortoise* is less mature. *Raw SQL* gives maximum control but no unit of work.
**Advantages.** Expressive queries, typing, async, hooks for automatic tenant filtering.
**Disadvantages.** Steep learning curve. Async sessions have pitfalls: lazy loading is not allowed, and relationships must be loaded explicitly.

**Consequences.** Relationship lazy-loading is disabled for async paths (`lazy="raise"`), and data is loaded through explicit queries or DataLoader. **Psycopg 3 is the single PostgreSQL driver** for both async (API) and sync (Celery) code (`C-03`), with a minimum version of **3.2.10** (§2.1). An `AsyncSession` must never be used concurrently by several asyncio tasks. The rules for engines, sessions, transactions and concurrency are in [ADR-005](ADR-005-RLS-AND-DATABASE-SESSIONS.md).

*Driver decision: accepted by the project owner, 2026-12-19.* This acceptance covers the driver choice and its minimum version only; it does not accept the engine, session, transaction or concurrency design in ADR-005, which has its own acceptance record (ADR-005 §6).

### 6.3 Alembic

**Why selected.** The standard migration tool for SQLAlchemy. It supports autogenerate and both online and offline (SQL script) migrations.
**Alternatives.** Hand-written SQL migration tools (dbmate, Flyway), which are language-agnostic but lose model integration.
**Advantages.** Integrated with the models, reviewable revision files, branch support.
**Disadvantages.** Autogenerate misses some changes (RLS policies, some constraints, enums) and must always be reviewed by hand.
**Consequences.** RLS policies, grants and similar objects are written by hand in migrations. Every migration is code-reviewed. Expand/contract discipline applies (`R-13`).

---

## 7. Infrastructure

### 7.1 Redis

**Why selected.** A fast in-memory store that serves several roles: Celery broker, cache, rate-limit counters and (if approved) pub/sub for real-time updates. *(Revision 2: Redis is **not** the session store. Sessions are stored in PostgreSQL, because cache eviction could otherwise log users out: [ADR-003](ADR-003-AUTHENTICATION-AND-SESSIONS.md) §2.2, Accepted by the project owner 2026-12-17 within its §6 scope; a Redis cache in front of the sessions table is Deferred there.)* *(Revision 2.2: Redis 8 is tri-licensed RSALv2 / SSPLv1 / AGPLv3; commercial deployment is subject to the licensing gate in §2.2.)*
**Alternatives.** *RabbitMQ* is a more durable broker but adds a service. *Memcached* is cache-only.
**Advantages.** One service covers several needs. It is simple and fast.
**Disadvantages.** As a broker it is less durable than RabbitMQ (`R-12`). Running several roles on one instance couples their failure modes.
**Consequences.** Every key carries a tenant prefix where it applies ([TENANT_ISOLATION](../TENANT_ISOLATION.md) §7). Use separate logical databases or instances per role in production. Enable AOF persistence for the broker.

### 7.2 Celery

**Why selected.** The most mature Python task queue: retries, scheduling (beat), routing, rate limits and a large operational knowledge base.
**Alternatives.** *RQ* is simpler with fewer features. *Dramatiq* is simpler and reliable. *arq / Taskiq* are async-native and would match FastAPI better, but they are less mature.
**Advantages.** Feature-complete and battle-tested.
**Disadvantages.** **Synchronous execution model** (`C-03`). Complex configuration. Known Redis-broker quirks (visibility timeout).
**Consequences.** Tasks use a synchronous DB engine, **created in each worker process after the fork**. Tasks must be idempotent and receive `tenant_id` explicitly. Tasks are never enqueued from inside an uncommitted transaction. Events are written to a transactional outbox and dispatched by a relay ([ADR-005](ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.6 and §2.8).

### 7.3 Docker + Docker Compose

**Why selected.** Reproducible local environments (PostgreSQL, Redis, API, worker, frontend) and production-like images.
**Alternatives.** Native local installs (they drift between machines). Dev Containers (complementary).
**Advantages.** Parity across environments and easy onboarding.
**Disadvantages.** Docker Desktop performance and licensing on some platforms. Compose is **not** a production orchestrator (`C-04`).
**Consequences.** The production deployment target needs its own ADR (`OQ-09`).

---

## 8. Quality and Tooling

| Tool | Why | Alternatives | Advantages | Disadvantages |
|---|---|---|---|---|
| **Pytest** | Fixture-based, expressive Python tests | unittest | Fixtures (DB, tenant contexts), plugins, parametrization | Fixture "magic" needs conventions |
| **Playwright** | Reliable cross-browser end-to-end testing | Cypress, Selenium | Multi-browser, auto-waits, parallelism, traces | Slower than unit tests; needs a running stack |
| **Ruff** | Linter and formatter in one, very fast | Flake8 + Black + isort | One tool, fast, broad rule set | Not every plugin rule is replicated |
| **Mypy** | The established static type checker | Pyright | Mature, SQLAlchemy 2.0 typing support | Slower than Pyright; strict mode needs effort |
| **uv** | Fast resolver and installer, lockfiles, Python version management | Poetry, pip-tools, PDM | Speed, a single tool, reproducible lockfile | Younger project, though now widely adopted |
| **pnpm** | Fast and disk-efficient, strict dependency resolution | npm, Yarn | Prevents phantom dependencies; good monorepo workspaces | Occasional incompatibility with tools that expect a flat `node_modules` |

**Consequences.** Python quality gates are complete. **The frontend has no lint, type-check or unit-test tooling in the agreed stack (`C-05`, `OQ-18`).** This is addressed by [ADR-002](ADR-002-FRONTEND-QUALITY-TOOLING.md) (Accepted 2026-12-19 within its §6.1 scope). The overall testing strategy is in [TESTING](../TESTING.md).

---

## 9. Overall Architectural Consequences

1. **Tenant isolation is a software responsibility.** Because the schema is shared, isolation must be built in from the first table and tested continuously. It cannot be added later.
2. **Two runtimes and two package managers.** CI, Docker images and developer onboarding must cover both Python and Node.js.
3. **There is an async/sync seam** between FastAPI and Celery. It is handled by a single driver and two engine factories. *The single driver, Psycopg 3 (minimum 3.2.10), is accepted by the project owner, 2026-12-19 (§6.2); the engine factories and session rules are decided in [ADR-005](ADR-005-RLS-AND-DATABASE-SESSIONS.md), accepted 2026-12-22 (scope clarified 2026-12-24) except §2.5 and the §2.7 mechanism, which stay Open.*
4. **GraphQL needs protective infrastructure from the start:** DataLoader, complexity limits, error masking and consistent authorization.
5. **Gaps that need their own decisions** before the phases they affect (list created in revision 2.1; statuses updated 2026-12-19; each entry states the status of the decision it tracks):
   - Frontend quality tooling (`OQ-18`) → [ADR-002](ADR-002-FRONTEND-QUALITY-TOOLING.md), Accepted 2026-12-19, §6.1 scope.
   - Authentication and identity (`OQ-02`) → [ADR-003](ADR-003-AUTHENTICATION-AND-SESSIONS.md), Accepted, §6 scope (§2.9 Proposed). SSO and MFA are Deferred.
   - Tenant resolution (`OQ-03`) → [ADR-004](ADR-004-TENANT-RESOLUTION.md), Accepted 2026-12-19, §7.5 scope (four §7.2 gated exceptions; current state there).
   - RLS adoption (`OQ-15`) and worker database access (`OQ-17`) → [ADR-005](ADR-005-RLS-AND-DATABASE-SESSIONS.md), Accepted 2026-12-22 for §2.1–§2.4 and §2.6–§2.8, excluding `auth_consume_token` (adoption and contract decided 2026-12-25); scope clarified 2026-12-24. A5-1 to A5-5 are Closed as design decisions (2026-12-24 and 2026-12-25, ADR-005 §6, points 7 and 10). The AsyncSession concurrency strategy (§2.5) and the §2.7 mechanism are Open.
   - Primary keys (`OQ-16`) → [ADR-006](ADR-006-PRIMARY-KEYS.md), Proposed (conditional). **UUIDv7 selected by the project owner, 2026-12-19**, subject to ADR-006 §2.2. The Python 3.14.11 and PostgreSQL 18.7 UUIDv7 capabilities are verified; the rest of the selected toolchain was smoke-checked on 2026-12-22 (§2.1). The ADR-006 §2.2 UUIDv4 fallback stays in force. The selection does not accept ADR-006 as a whole.
   - GraphQL client and codegen (`OQ-05`) → [ADR-007](ADR-007-GRAPHQL-CLIENT.md), Proposed, conditional on a prototype.
   - Object storage (`OQ-07`) → [ADR-008](ADR-008-OBJECT-STORAGE.md), Deferred.
   - Rich-text format → [ADR-009](ADR-009-RICH-TEXT-FORMAT.md), Deferred.
   - Runtime versions (`OQ-21`) → §2.1 of this ADR, Accepted by the project owner 2026-12-19 (the four runtime selections only); compatibility met at the G1 threshold, 2026-12-22.
   - PostgreSQL driver (`C-03`) → §6.2 and §2.1 of this ADR, Accepted by the project owner 2026-12-19: Psycopg 3, single driver for async API and sync Celery code, minimum 3.2.10. Exact pin in Phase 1; smoke-checked with 3.3.10 on 2026-12-22. The engine and session design is ADR-005.
   - Configuration and settings validation (additional dependency) → §5.4 of this ADR, `pydantic-settings` approved by the project owner 2026-12-19 (working rule 3). Exact pin and Python 3.14.11 compatibility verification in Phase 1.
   - **Still without an ADR (Open):** Nuxt rendering mode (`OQ-04`, SPA proposed), email provider (`OQ-08`), production hosting (`OQ-09`), observability (`OQ-14`).

## 10. Review Notes

- Runtime versions were proposed in §2.1 (revision 2.1) and are **Accepted** by the project owner, 2026-12-19. Exact container patch tags and library versions are pinned during the repository-foundation phase (Phase 1), after the compatibility checks listed in §2.1.
- This ADR is **Accepted** by formal decision of the **project owner**, 2026-12-19, for the scope in §10.1 only, recorded here and in the G1 record ([DEVELOPMENT_ROADMAP](../DEVELOPMENT_ROADMAP.md) §1.1). Acceptance of this ADR is a project-owner decision; no other approval is required or sufficient. The earlier §2.1 runtime acceptance, §6.2 driver acceptance and §5.4 `pydantic-settings` approval (all 2026-12-19) were separate decisions and did not themselves accept the ADR; they fall within the §10.1 scope. Accepting this ADR did not by itself pass gate G1, which was passed separately on 2026-12-22. Any later change to the stack requires a new ADR that supersedes the relevant section. **Exception:** a version change made under the §2.1 amend-on-failure rule, because a §2.1 compatibility check failed, is made by amending §2.1 and does not require a new ADR; each such amendment requires the project owner's approval, recorded in §2.1.

### 10.1 Acceptance scope (for the project owner's formal acceptance)

*Approved by the project owner on 2026-12-19 for exactly the scope below. Within that scope, this approval supersedes the "Proposed" labels elsewhere in this ADR; outside it (point 3, and point 4 context), nothing is accepted. It does not pass gate G1.*

1. **Included:**
   - **§2** — the technology selections in the Decision Summary table.
   - **§2.1** — the runtime versions (already Accepted 2026-12-19), the pinning rule (exact patch tags; the same versions locally, in CI and in production), PostgreSQL minimum 18.7, Psycopg minimum 3.2.10 (already Accepted 2026-12-19), and the amend-on-failure rule.
   - **§5.4** — Pydantic v2 for validation; the layering principle that Strawberry types are the API contract and Pydantic models the service-layer input contract (only the principle: the mapping mechanism between the two (§5.3, `C-02`) and any use of Strawberry's experimental Pydantic integration (§5.3, `R-04`) are not decided by this acceptance); and `pydantic-settings` for configuration and settings validation (already Approved 2026-12-19).
   - **§6.2** — SQLAlchemy 2.0 as the selected ORM (the selection only), and Psycopg 3 as the single PostgreSQL driver for async API and sync Celery code (the driver, already Accepted 2026-12-19). The project owner's SQLAlchemy restriction `>=2.0,<2.1` applies to G1 verification only (§2.1); it is not a Phase 1 pin. Neither entry accepts the engine, session, transaction or concurrency design of ADR-005 (point 3).
2. **Remains open after acceptance (Phase 1, G1 verification part):** every check under "Still to verify" in §2.1 that is not marked complete there; the exact pins of the container images, Psycopg and `pydantic-settings` (no Phase 1 SQLAlchemy pin is approved by this acceptance; the point 1 SQLAlchemy restriction is for G1 verification only); the remaining ADR-006 §2.2 toolchain-compatibility condition (UUIDv7 itself was selected by the project owner on 2026-12-19; ADR-006 stayed Proposed until 2026-12-25). If a check fails, the amend-on-failure rule accepted in point 1 applies (see also §10). *State on 2026-12-24: G1 was passed at the smoke-test threshold on 2026-12-22. Closed in Phase 1 the same day: the clean Mypy run and the exact container image patch tags (§2.1). **Exact dependency pins approved** by the project owner the same day, separately from this acceptance: the versions of the 2026-12-22 smoke run, including SQLAlchemy 2.0.59, for the Phase 1 foundation ([DEVELOPMENT_ROADMAP](../DEVELOPMENT_ROADMAP.md) §1.1). This approves those exact versions only. It does not approve future upgrades, other versions or new dependencies; each needs the project owner's approval. Still open: the ADR-006 outcome.*
3. **Excluded — decided elsewhere, not accepted by this ADR:**
   - Nuxt rendering mode, SPA as the proposed default (§4.1, §2.1 Node.js note) → `OQ-04`, gate G4.
   - PostgreSQL Row-Level Security as a backstop (§3.2) → `OQ-15`, [ADR-005](ADR-005-RLS-AND-DATABASE-SESSIONS.md).
   - Engine factories, session, transaction and concurrency rules, the transactional outbox and relay (§6.2 consequences beyond the driver choice, §7.2, §9 item 3) → ADR-005 (accepted separately 2026-12-22, scope clarified 2026-12-24; except §2.5, the §2.7 mechanism and `auth_consume_token`); `AsyncSession` concurrency strategy → `OQ-22`, gate G3.
   - Redis licensing (§2.2, §7.1) → `OQ-27`, gate G8.
   - Production Redis topology and AOF persistence (§7.1) and the production deployment target (§7.3) → `OQ-09`.
   - Redis pub/sub for real-time updates (§7.1, "if approved") → not decided.
   - Automated import-boundary tool (§3.1) → its own ADR, Open.
   - Headless accessible UI primitives (§4.3) → its own ADR, before Phase 4 (`OQ-24`, gate G4).
   - Object-storage provider and remaining file-transfer details (§3.3) → [ADR-008](ADR-008-OBJECT-STORAGE.md), Deferred (gate G6).
   - GraphQL client and code generation (§4.2) → `OQ-05`, [ADR-007](ADR-007-GRAPHQL-CLIENT.md), gate G4.
   - Frontend quality tooling (§4.2, §8) → `OQ-18`, [ADR-002](ADR-002-FRONTEND-QUALITY-TOOLING.md), gate G1.
   - Primary-key format (§2.1 Python note) → `OQ-16`, [ADR-006](ADR-006-PRIMARY-KEYS.md), Proposed (conditional). UUIDv7 was selected by the project owner on 2026-12-19, subject to ADR-006 §2.2, as a separate decision outside this acceptance. *Update, 2026-12-25: ADR-006 is accepted within its verified §2.2 scope.*
   - Email provider (`OQ-08`) and observability (`OQ-14`) → no ADR yet (§9 item 5).
4. **Context only:** the rationale, alternatives, advantages, disadvantages and consequences in §3–§9 explain the selections. Apart from the specific items listed in point 1, they are not accepted as separate decisions by this scope.

## 11. Follow-up ADRs (revision 2)

The gaps listed in §9 item 5 are now tracked as follows. None of these ADRs replaces a technology selected in §2. ADR-002 and ADR-007 propose **additional** tools that need approval under working rule 3. ADR-003's password hashing library is no longer Open: `argon2-cffi` with Argon2id was approved by the project owner on 2026-12-19 (`OQ-23`); its parameter values are still tuned against the production hardware (`OQ-09`). This ADR's own additional dependency, `pydantic-settings` (§5.4), was approved under working rule 3 by the project owner on 2026-12-19 for application configuration and settings validation; its Python 3.14.11 compatibility was smoke-checked on 2026-12-22.

| Gap | ADR | Status |
|---|---|---|
| Frontend quality tooling (`OQ-18`) | [ADR-002](ADR-002-FRONTEND-QUALITY-TOOLING.md) | Accepted 2026-12-19, §6.1 scope |
| Authentication and identity (`OQ-02`) | [ADR-003](ADR-003-AUTHENTICATION-AND-SESSIONS.md) | Accepted, §6 scope (§2.9 Proposed); SSO/MFA Deferred |
| Tenant resolution (`OQ-03`) | [ADR-004](ADR-004-TENANT-RESOLUTION.md) | Accepted 2026-12-19, §7.5 scope (four §7.2 gated exceptions; current state there) |
| RLS adoption (`OQ-15`), worker DB access (`OQ-17`) | [ADR-005](ADR-005-RLS-AND-DATABASE-SESSIONS.md) | Accepted 2026-12-22 for §2.1–§2.4, §2.6–§2.8, excluding `auth_consume_token` (adoption and contract decided 2026-12-25); scope clarified 2026-12-24; §2.5 and the §2.7 mechanism stay Open; A5-1 to A5-5 Closed as design decisions (2026-12-24, 2026-12-25) |
| Primary keys (`OQ-16`) | [ADR-006](ADR-006-PRIMARY-KEYS.md) | Proposed (conditional); UUIDv7 selected by the project owner 2026-12-19, subject to ADR-006 §2.2; Python 3.14.11 and PostgreSQL 18.7 UUIDv7 capabilities verified; rest of the toolchain smoke-checked 2026-12-22; ADR-006 accepted 2026-12-25 within its verified §2.2 scope; UUIDv4 fallback per §2.2 |
| GraphQL client and codegen (`OQ-05`) | [ADR-007](ADR-007-GRAPHQL-CLIENT.md) | Proposed, conditional on a prototype |
| Object storage (`OQ-07`) | [ADR-008](ADR-008-OBJECT-STORAGE.md) | Deferred |
| Rich-text format (new gap) | [ADR-009](ADR-009-RICH-TEXT-FORMAT.md) | Deferred |
| Runtime versions (`OQ-21`) | §2.1 of this ADR | Accepted by the project owner 2026-12-19 (proposed in revision 2.1); compatibility met at the G1 threshold, 2026-12-22; exact pins in Phase 1 |
| PostgreSQL driver (`C-03`) | §6.2 and §2.1 of this ADR | Accepted by the project owner 2026-12-19: Psycopg 3, single driver for async API and sync Celery code, minimum 3.2.10; smoke-checked with 3.3.10 on 2026-12-22; exact pin in Phase 1; engine/session design in ADR-005 |
| Configuration and settings validation (additional dependency) | §5.4 of this ADR | `pydantic-settings` approved by the project owner 2026-12-19 (working rule 3); smoke-checked on Python 3.14.11 on 2026-12-22; exact pin in Phase 1 |
| Nuxt rendering mode (`OQ-04`), email (`OQ-08`), hosting (`OQ-09`), observability (`OQ-14`) | Not yet written | Open |
