# Nexus — System Architecture

| | |
|---|---|
| **Status** | **Approved as the Phase 1 baseline** by the project owner, 2026-12-24, as of commit `22452b7`. Items marked Open, Proposed or Deferred keep that status. Phase 1 is not authorized by this approval |
| **Last updated** | 2026-12-28 (state of the migration `lock_timeout`, §8); before that 2026-12-25 (**Phase 2 authorized** by the project owner, [DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md) §1.1); earlier the same day (Batches 1 to 5 and the design-decision closures, ADR-005 §6, points 9 and 10; Phase 2 not authorized); earlier the same day (`auth_consume_token` adoption, Celery task limits and the `OQ-11` clean-up restriction recorded); before that 2026-12-12 (revision 2.7 — see [REVISION_SUMMARY](REVISION_SUMMARY.md)) |
| **Related** | [ADR-001](decisions/ADR-001-TECHNOLOGY-SELECTION.md), [ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md), [ADR-004](decisions/ADR-004-TENANT-RESOLUTION.md), [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md), [ADR-007](decisions/ADR-007-GRAPHQL-CLIENT.md), [GRAPHQL_ARCHITECTURE](GRAPHQL_ARCHITECTURE.md), [TENANT_ISOLATION](TENANT_ISOLATION.md), [SECURITY](SECURITY.md), [DATABASE_DESIGN](DATABASE_DESIGN.md), [TESTING](TESTING.md) |

This document explains how the parts of Nexus fit together and how a request moves through them. Status labels (**Agreed**, **Agreed (review)**, **Proposed**, **Open**, **Deferred**) are defined in [PROJECT_REQUIREMENTS](PROJECT_REQUIREMENTS.md). Open questions refer to the register in [PROJECT_REQUIREMENTS](PROJECT_REQUIREMENTS.md) §6. Where an ADR covers a topic, the ADR is authoritative and this document summarizes it.

---

## 1. System Context

```mermaid
flowchart LR
    U[Tenant user<br/>browser] -->|HTTPS, one origin| RP[Reverse proxy<br/>Open: OQ-09]
    RP -->|/| FE[Nuxt SPA<br/>static assets]
    RP -->|/graphql, /auth/*| API[FastAPI application<br/>Strawberry GraphQL + REST]
    API --> PG[(PostgreSQL<br/>incl. sessions, outbox)]
    API --> R[(Redis)]
    W[Celery workers] -->|consume| R
    W --> PG
    B[Celery beat<br/>scheduler] -->|enqueue outbox relay| R
    W -.->|Open: OQ-08| MAIL[Email provider]
    U -.->|signed URLs<br/>Deferred: ADR-008| OBJ[Object storage]
    API -.->|signs URLs| OBJ
    IDP[External identity provider<br/>Deferred] -.-> API
```

**Same-origin deployment (Agreed (review), [ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md) §2.4).** The SPA, `/auth/*` and `/graphql` are served from one origin behind one reverse proxy. There is no application CORS. The reverse proxy product and the hosting are **Open** (`OQ-09`).

### Runtime containers

| Container | Responsibility | Scales by |
|---|---|---|
| **Reverse proxy** | TLS termination, path routing (`/`, `/auth/*`, `/graphql`, `/health/*`), security headers. Product **Open** (`OQ-09`). | Replicas |
| **Nuxt web app** | UI. Served as static assets (SPA, proposed) or by a Nitro server (SSR). See §2. | CDN / replicas |
| **API** (FastAPI + Strawberry) | GraphQL endpoint `/graphql`, REST infrastructure endpoints, authentication, authorization, business logic | Stateless replicas |
| **Celery worker(s)** | Asynchronous and long-running work: outbox relay, notifications, email, exports, clean-up | Worker count; separate queues |
| **Celery beat** | Scheduled jobs (exactly **one** instance). Only enqueues; does not access the database. | Not scaled |
| **PostgreSQL** | System of record, including **sessions** ([ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md)) and the **outbox** ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8) | Vertical scaling, then read replicas |
| **Redis** | Celery broker, cache, rate limits. **Not** the session store (revision 2). | Separate instances per role in production |

Local development runs all of these with Docker Compose. The production topology is **Open** (`OQ-09`).

---

## 2. Frontend Architecture

### 2.1 Rendering mode — Open (`OQ-04`), Proposed: SPA

| Option | For | Against |
|---|---|---|
| **SPA (`ssr: false`)** — *proposed* | Static hosting. No Node.js server tier. Simpler authentication: the browser talks directly to the API with its cookie. Smaller attack surface. | Slower first paint. No SEO, which an authenticated app does not need. |
| **SSR** | Faster first paint. SEO for public pages. | Adds a Node.js tier, cookie forwarding from Nitro to the API, and server-side data-leak risk through shared state between requests (`R-08`). |

Public marketing pages, if any, can be a separate static site and do not have to drive the application's rendering mode.

### 2.2 Structure

```
frontend/
  app/
    pages/            # File-based routes, e.g. /[tenant]/projects/[projectKey]/tasks/[taskNumber]
    layouts/          # auth layout, tenant app layout
    components/       # Presentational components, grouped by domain (projects/, tasks/, shared/)
    composables/      # Reusable logic: useCurrentTenant(), usePermissions(), domain query hooks
    stores/           # Pinia — client and session state ONLY
    middleware/       # Route guards: authenticated, tenant-member, role-gated
    plugins/          # GraphQL client setup (Open: OQ-05), error handling
    graphql/          # .graphql operation documents + generated types (Open: OQ-05)
  tests/e2e/          # Playwright
```

*(Exact folder names depend on the Nuxt major version pinned in Phase 1.)*

### 2.3 State management rules (resolves `C-07`)

| Kind of state | Lives in | Examples |
|---|---|---|
| Server data | GraphQL client cache (urql + Graphcache proposed, conditional on a prototype: [ADR-007](decisions/ADR-007-GRAPHQL-CLIENT.md)) | Projects, tasks, comments |
| Session state | Pinia `useSessionStore` | Current user, active tenant, the user's role in it |
| UI state | Pinia or component-local | Sidebar collapsed, board filters, theme |
| URL state | Router | Active tenant slug, selected project, filters worth sharing |

**Rule:** server data is never copied into Pinia. A mutation updates or invalidates the GraphQL cache, not a store.

**Tenant switch (Agreed (review), [ADR-004](decisions/ADR-004-TENANT-RESOLUTION.md) §2.4):**

1. A **new GraphQL client with a new, empty cache** is created for the new tenant, and the previous client is discarded. An existing cache is never "cleared and reused", because late responses for the old tenant could be written into it.
2. **Every tenant-scoped Pinia store is reset** to its initial state. Tenant-scoped stores must provide an explicit reset (setup-syntax stores have no built-in `$reset()`).
3. The new tenant UUID is sent in `X-Nexus-Tenant` from then on.

Nothing tenant-scoped is persisted in `localStorage` or `sessionStorage` ([ADR-002](decisions/ADR-002-FRONTEND-QUALITY-TOOLING.md) §2.1).

### 2.4 Frontend security responsibilities

- The frontend **never decides authorization.** It hides UI the user cannot use, but only as a convenience. The API enforces every rule.
- Switching tenant **replaces** the GraphQL client and **resets** tenant-scoped stores (§2.3), so nothing from tenant A is shown under tenant B.
- Rich text written by users (task descriptions, comments) is stored as **structured content** and rendered through Vue components, never through `v-html` (Agreed (review); format **Deferred** to [ADR-009](decisions/ADR-009-RICH-TEXT-FORMAT.md)). See [SECURITY](SECURITY.md) §4.2.
- In production, the client sends only **trusted documents** (operation hashes from the build manifest, [ADR-007](decisions/ADR-007-GRAPHQL-CLIENT.md) §2.4).

---

## 3. Backend Architecture

### 3.1 Modules (modular monolith)

```
backend/src/nexus/
  platform/                 # Shared kernel and cross-cutting infrastructure
    config/                 # Settings (Pydantic)
    db/                     # Engines, session factories, tenant-scoping hooks, base models
    security/               # Authentication, password/session handling, permission primitives
    tenancy/                # Tenant context, resolution middleware
    graphql/                # Schema assembly, context, extensions, error mapping
    observability/          # Logging, request IDs
  modules/
    identity/               # Users, credentials, sessions
    organizations/          # Tenants, memberships, invitations, roles
    projects/               # Projects, project membership, workflow statuses, labels
    tasks/                  # Tasks, sub-tasks, ordering, activity history
    collaboration/          # Comments, watchers, (later) attachments
    notifications/          # In-app notifications, email dispatch
    audit/                  # Audit event recording
  workers/                  # Celery app and task registration
  api/                      # FastAPI app factory, REST routers (health, webhooks, auth callbacks)
```

### 3.2 Layers inside a module

```
modules/tasks/
  graphql/      # Strawberry types, queries, mutations, DataLoaders  ← adapter (thin)
  service.py    # Application services: use cases, authorization, transactions ← the core
  models.py     # SQLAlchemy ORM models  ← persistence
  repository.py # Query helpers (always tenant-scoped)
  schemas.py    # Pydantic input/output models for services
  events.py     # Domain events emitted after commit (e.g. TaskAssigned)
  tasks.py      # Celery tasks owned by this module
  public.py     # The ONLY surface other modules may import
```

**Dependency rules:**

1. `graphql/` → `service` → `repository` / `models`. Never in the reverse direction.
2. A module may import another module **only through its `public.py`**. It never imports another module's ORM models or repositories.
3. `platform/` must not import from `modules/`.
4. Cross-module side effects (for example "task assigned → notify the user") use **domain events** dispatched after commit, not direct calls into the other module's internals.

Enforcement: code review now. An automated import-boundary checker is desirable, but adding one is a new tool and needs its own ADR.

---

## 4. GraphQL Request Lifecycle

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant M as FastAPI middleware
    participant C as Context builder
    participant S as Strawberry
    participant R as Resolver
    participant SV as Service
    participant DB as PostgreSQL

    B->>M: POST /graphql (cookie, X-Nexus-Client, X-Nexus-Tenant: <uuid>, X-Request-ID)
    M->>M: Request ID, CSRF checks (method, content type, custom header, Origin), body size limit, rate limit (Redis)
    M->>C: Build per-request context (no DB connection yet)
    C->>C: session.info = {user_id, claimed tenant_id}
    C->>S: context = {db session (lazy), loaders, actor (pending verification)}
    S->>S: Trusted-document check (prod) → parse → validate → limits, one top-level mutation
    S->>DB: First statement → autobegin → after_begin hook: set_config(app.tenant_id, app.user_id, local)
    S->>DB: Authenticate session (sessions table) → verify ACTIVE tenant + membership (no cache)
    S->>S: TenantContext verified (or TENANT_NOT_FOUND)
    S->>R: Execute resolvers (concurrency restricted: ADR-005 §2.5, Open)
    R->>SV: Call use case with typed input
    SV->>SV: Authorize (policy check) → validate (Pydantic)
    SV->>DB: Tenant-scoped queries (ORM auto-filter + RLS); outbox rows for events
    SV-->>R: Domain result, or DomainError
    R-->>S: Map to GraphQL type / payload union member (DomainError → mark rollback-only)
    S->>S: Construct and serialize the full response in memory
    S->>DB: Transaction owner: COMMIT (mutation success) or ROLLBACK (query / rollback-only / exception / serialization failure)
    S-->>B: Send response — or, if the commit failed, discard it and send an error
```

*The exact order of authentication and membership verification relative to parsing is settled in the Phase 2 and Phase 3 prototypes ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.5.4). The fixed requirements are: no connection is borrowed for requests rejected before execution where avoidable; the tenant claim is verified before any tenant-scoped resolver runs; the commit outcome is known before the response is sent.*

Key properties (details in [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md)):

- **One database transaction per GraphQL request, borrowed lazily.** The connection is acquired on the first statement, not when the context is built.
- **Tenant and user context are set on every transaction** by an `after_begin` hook with `set_config(..., true)`. Setting them once per request is not enough, because any later transaction in the request would run without them (`R-07`).
- **Transaction ownership and lifecycle (revision 2.1).** The operation boundary is the only code that commits or rolls back; services never commit. The required order is: **execute → construct and serialize the response in memory → commit or roll back → send**. A failed commit discards the serialized response and sends an error. **Which mechanism** implements this (a custom view or router, a direct-execution route, or a schema extension) is **Open** until the prototype proves it. No Strawberry mechanism is assumed to guarantee the order.
- **Rollback-only.** A `DomainError` returned to the client as a payload union member marks the transaction rollback-only. A payload error member is never returned with a committed transaction (`R-15`).
- **One top-level mutation field per operation** (Proposed; now a prerequisite for rollback-only semantics). Operations with more are rejected at validation.
- **AsyncSession concurrency.** Sibling query fields resolve concurrently in graphql-core, but one `AsyncSession` must never be used by several tasks at once. A simple lock is not an accepted solution. The strategy is **Open** until a prototype validates it (`R-14`, `OQ-22`).
- **Events use the transactional outbox.** They are written in the same transaction and dispatched after commit by a relay, so they are neither lost nor seen before commit.

---

## 5. Authentication Flow — Agreed (review), recorded in [ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md) (Accepted, §6 scope)

**MVP:** email and password with Argon2id, required email verification, and opaque server-side sessions stored in PostgreSQL. SSO and MFA are designed for but **Deferred**.

### 5.1 Server-side sessions with an opaque cookie

| Aspect | Decision | Reason |
|---|---|---|
| Token type | Opaque random session token (≥ 256 bits), stored as `sha256(token)` | Revocable immediately; carries no data in the browser |
| Transport | Cookie `__Host-nexus_session`: `Secure; HttpOnly; Path=/; SameSite=Lax`; no `Domain` | Not readable by JavaScript; cannot be set or overwritten by sibling subdomains. `Lax` selected by the project owner, 2026-12-25; review signed off, `OQ-26` closed. |
| Storage | **PostgreSQL `sessions` table** (global). A Redis cache is **Deferred** until measurements justify it. | No eviction risk; per-user listing for "log out everywhere" and a device list |
| Lifetime | Idle timeout plus absolute timeout (24 hours and 14 days, project owner, 2026-12-25; review signed off, `OQ-26` closed) | Limits the window in which a stolen session is useful |
| Rotation | New token on login, on password change and on any change in authentication strength | Prevents session fixation |
| Tenant binding | None. A session identifies a user. Tenant membership is verified on every request (§6). | Membership changes take effect immediately without touching sessions |
| CSRF | Nexus middleware on `/auth/*` and `/graphql`: POST only, JSON only, `X-Nexus-Client` header, `Origin` check | See [SECURITY](SECURITY.md) §4.1 |

**Why not JWT in the browser?** JWTs cannot be revoked before they expire without adding server-side state, and stored in `localStorage` they are exposed to XSS. For a first-party web application, opaque sessions are simpler and safer. JWTs can be reconsidered for a public API (`OQ-20`).

### 5.2 Login sequence

1. The browser POSTs credentials to **REST `/auth/login`** (all authentication flows are REST; GraphQL has no sign-in mutation).
2. The API applies a rate limit per IP and per account, then verifies the Argon2id hash. Unknown accounts and wrong passwords give the same response.
3. Users whose email is not verified can sign in but cannot create or join a tenant.
4. On success, the API creates a `sessions` row and sets the cookie.
5. The frontend loads `me` and `myTenants` through GraphQL. **No tenant is selected yet.**
6. The frontend chooses the active tenant (the last one used, or asks the user) and sends its UUID with each request (§6).

### 5.3 Future external identity providers (Deferred)

When SSO is added (its own ADR), the backend will run the OIDC Authorization Code flow with PKCE through REST (`/auth/oidc/login`, `/auth/oidc/callback`) and then **issue the same Nexus session cookie**. The binding rules are already agreed ([ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md) §2.8):

- External identities are keyed by the **immutable provider identity** `(identity_provider_id, subject)`, never by email.
- **No automatic linking by email address alone.**
- A session created through tenant A's identity provider can establish tenant context only for tenant A.
- Tenant-level "require SSO" or "require MFA" policies are checked during tenant resolution (§6 step 6).

---

## 6. Tenant Resolution — Agreed (review), recorded in [ADR-004](decisions/ADR-004-TENANT-RESOLUTION.md) (Accepted, §7.5 scope)

**Principle:** whatever identifier the client sends is only a *claim*. The server always **verifies membership** before it establishes the tenant context.

**Canonical mechanism:** the request header `X-Nexus-Tenant: <tenant UUID>`, carrying the tenant's **immutable ID**. The frontend URL `/{tenantSlug}/…` is for people only; the frontend maps slug → UUID from `myTenants`. The API never accepts a slug as the tenant claim, because slugs can be renamed and reused (FR-P-06). Subdomains and a session-stored active tenant were rejected ([ADR-004](decisions/ADR-004-TENANT-RESOLUTION.md) §3).

**Resolution steps:**

1. Authenticate the session → `user_id`. A tenant header without a valid session → `UNAUTHENTICATED`.
2. Parse `X-Nexus-Tenant` as a UUID. A malformed value is treated as an unknown tenant.
3. Store the claimed `tenant_id` and the `user_id` in `session.info`. The `after_begin` hook applies them to the transaction ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.2).
4. In the request transaction, **with no cache**, read the tenant and the user's membership in it.
5. Unknown tenant, tenant not `active`, or no active membership → **`TENANT_NOT_FOUND`** in every case, so tenant existence is not revealed (`R-11`).
6. Check the tenant's authentication policy against the session. In the MVP it always passes; it is the hook for future SSO/MFA enforcement.
7. Build an immutable, **verified** `TenantContext(tenant_id, membership_id, role)`. Tenant-scoped resolvers require it and fail closed otherwise.

Some operations need **no tenant context**: `me`, `myTenants`, `/auth/*`, accepting an invitation, creating a tenant. They are explicitly marked as tenant-less in the schema. Everything else **fails closed** if no tenant context exists. Under RLS, tenant-less operations work only through the two reviewed mechanisms in [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md): the `member_self_read` policy (for `myTenants`) and the secured invitation lookup function. `createTenant` and invitation acceptance switch the transaction's tenant context through one reviewed helper.

---

## 7. Authorization

Two levels of role-based access control, with checks enforced in the **service layer**.

| Level | Roles (proposed) | Granted by |
|---|---|---|
| Tenant | `OWNER`, `ADMIN`, `MEMBER`, `GUEST` | `tenant_memberships.role` |
| Project | `MANAGER`, `CONTRIBUTOR`, `VIEWER` | `project_members.role` (tenant `ADMIN`/`OWNER` implicitly have `MANAGER`) |

**Model:** permissions are named actions (`project.create`, `task.update`, `member.invite`, …). Each role maps to a fixed set of permissions defined in code. Custom, tenant-defined roles are out of scope until requested.

#### 7.1 Tenant permissions in Phase 2 (project owner, 2026-12-25)

| Action | Owner | Admin | Member | Guest |
|---|---|---|---|---|
| Invite, resend or revoke for the Member or Guest role | Yes | Yes | No | No |
| Invite, resend or revoke for the Owner or Admin role | Yes | No | No | No |
| Change a role between Member and Guest | Yes | Yes | No | No |
| Give or remove the Owner or Admin role | Yes | No | No | No |
| Deactivate an Owner or Admin | Yes | No | No | No |
| Deactivate a Member or Guest | Yes | Yes | No | No |
| Read the tenant's audit events | Yes | Yes | No | No |

- Any signed-in user with a verified email may create a tenant and becomes its Owner.
- Accepting an invitation never changes a membership that is already active.
- The last active Owner can be neither deactivated nor given a lower role.
- Everything not listed is denied. The permission map in code must match this table.

**Enforcement points:**

1. **Service layer (authoritative).** Every use case calls a policy, e.g. `authorize(ctx, "task.update", task)`. The default is deny.
2. **GraphQL permission classes (coarse).** For example `IsAuthenticated`, `HasTenantContext`, `HasTenantRole(ADMIN)`. They reject a request early and keep the schema readable. They are **never the only check** (`R-10`).
3. **Data visibility.** List queries are filtered by what the caller may see (for example, a `GUEST` sees only the projects they are a member of). This filtering happens in repository queries, not after loading. **DataLoader batch functions use the same visibility-filtered repository queries**, so nested fields and `node(id:)` cannot reach data that a top-level query would hide ([GRAPHQL_ARCHITECTURE](GRAPHQL_ARCHITECTURE.md) §8, `R-16`).

Authorization failures on a resource that exists in another tenant return `NOT_FOUND`, never `FORBIDDEN`, so that the resource's existence is not revealed.

---

## 8. Database Access

| Concern | Approach |
|---|---|
| Driver | **psycopg 3** (proposed, `C-03`) — one driver, with both async (API) and sync (Celery) APIs |
| Engines | `async_engine` for the API, created in the FastAPI lifespan. `sync_engine` for workers, created in `worker_process_init` **after the fork**. Never created at import time. ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.6) |
| Session factory | `expire_on_commit=False` for both |
| Session scope | One `AsyncSession` per request; the connection is borrowed lazily on the first statement and the session is closed in `finally` |
| **Concurrency** | **An `AsyncSession` must never be used by more than one asyncio task at a time.** graphql-core resolves sibling query fields concurrently, so the resolver and DataLoader design must prevent shared-session concurrency. A lock around `execute()` alone is **not** accepted. Strategy **Open** (`OQ-22`), chosen by a prototype before Phase 3 ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.5). |
| Transactions | *(A1, project owner, 2026-12-25)* Up to three per request, sequential and independent: authentication, tenant verification, then the operation's own transaction (§4), owned by the operation boundary. Services never commit or roll back; they may flush. Domain errors mark the transaction rollback-only ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.7). |
| Tenant context | `after_begin` hook sets `app.tenant_id` and `app.user_id` with `set_config(..., true)` on **every** transaction |
| Tenant scoping | A session-level hook (`do_orm_execute` + `with_loader_criteria`) adds `tenant_id = :ctx` to every query against tenant-scoped models. RLS acts as the backstop (Agreed (review)). See [TENANT_ISOLATION](TENANT_ISOLATION.md) §5. |
| Lazy loading | Disabled (`lazy="raise"`). Relationships load through explicit `selectinload` or DataLoader. |
| Timeouts | `statement_timeout`, `lock_timeout` and `idle_in_transaction_session_timeout` per role or connection (`R-05`, `R-06`). Values *(project owner, 2026-12-25)*: `statement_timeout` 5 seconds by default for `nexus_app` and the API, 30 seconds for ordinary worker transactions (transaction-local), the relay and the mailer; `lock_timeout` 3 seconds for the API and 5 seconds for ordinary workers (transaction-local), the relay and the mailer, and 2 seconds for migrations (transaction-local; implementation status: [DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md) §1.1); `idle_in_transaction_session_timeout` 60 seconds ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.6) |
| Pooling | The SQLAlchemy pool per process, `pool_pre_ping=True`, sized from the connection budget formula in [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.6 (values Open until `OQ-09`/`OQ-10`). An external pooler (PgBouncer) is **not** in the stack. Adding one requires an ADR amendment and re-running the pool-reuse tests (`R-07`). |
| Roles | `nexus_app` (DML only, owns nothing, `NOBYPASSRLS`); `nexus_migrator` (owns the schema, `NOBYPASSRLS`, used only by the migration pipeline); `nexus_invitation_lookup` (`NOLOGIN`, owns the invitation lookup function); `nexus_outbox_relay` (relay process only; the only role that can read the outbox); `nexus_mailer` (email-delivery worker only; no table privileges, executes the mail functions); three `NOLOGIN` owners, one per mail function (`nexus_mail_prepare_owner`, `nexus_mail_token_owner`, `nexus_mail_complete_owner`; revision 2.7), and `nexus_token_consume_owner` for `auth_consume_token` (adopted and contract approved 2026-12-25); *(2026-12-25)* `nexus_outbox_complete_owner`, `nexus_outbox_fail_owner`, `nexus_mail_fail_owner` and `nexus_security_event_owner`, one `NOLOGIN` owner per function. The login roles can connect to the application database only; `PUBLIC` access to `postgres`, `template1` and `template0` is revoked *(2026-12-25)*. See [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.1. |

---

## 9. Background Processing

### 9.1 Use cases

| Job | Trigger | Queue (proposed) |
|---|---|---|
| **Outbox relay** | Beat schedule (short interval) | `maintenance` |
| Send verification / password-reset email | `EmailVerificationRequested`, `PasswordResetRequested` events | `email` — consumed by the **email-delivery worker** (`nexus_mailer`), revision 2.2 |
| Send invitation email | `InvitationCreated` event | `email` — email-delivery worker, revision 2.2 |
| Fan out notifications to watchers | `TaskUpdated`, `CommentAdded` events | `notifications` |
| Notification digest email | Beat schedule | `email` |
| Tenant data export | User request | `long` |
| Tenant deletion / data purge | Operator action (`OQ-11`) | `long` |
| Expired invitation and session clean-up | Beat schedule; not before `OQ-11` is resolved *(project owner, 2026-12-25)* | `maintenance` |

### 9.2 Rules

1. **Explicit tenant.** Every tenant-related task takes `tenant_id` as its first argument. A shared task base class sets up the same `TenantContext` and DB-session scoping as an API request. A task with no tenant is a platform task and is explicitly marked as one. See [TENANT_ISOLATION](TENANT_ISOLATION.md) §7.
2. **IDs, not objects.** Tasks receive identifiers and reload the current state. Serialized ORM objects are never passed.
3. **Idempotent.** Each task can run more than once safely (at-least-once delivery, `R-12`). Uniqueness keys or status checks prevent duplicate effects such as a second email.
4. **Transactional outbox (Agreed (review); in Phase 2, confirmed by the project owner, 2026-12-24).** Services write domain events to the global `outbox_events` table **in the same transaction** as the business change. A dedicated standalone relay process *(2026-12-25: not a Celery worker; checks every 2 seconds)*, connecting as the restricted `nexus_outbox_relay` role (the API role can only insert events), claims pending rows with `FOR UPDATE SKIP LOCKED`, enqueues the matching Celery task and marks the row dispatched. Payloads contain **identifiers only**, never business content or secrets ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8). This replaces the earlier "enqueue after commit" rule, which could lose events.
5. **Token-bearing emails are sent by a restricted email-delivery worker (revision 2.2).** *Revision 2.3 (agreed, `OQ-28`):* the outbox relay and the email-delivery worker are **two separate processes**. The relay holds no token keys; relay-to-mailer messages carry identifiers only (event ID and, since revision 2.4, the dispatch generation). *Revision 2.4:* the mailer can claim only events the relay has committed as dispatched; leases are fenced by a monotonic generation; token hashes are committed before any email is sent (ADR-005 §2.8.4). *Revision 2.5:* completion is accepted only from a send-authorized lease generation and is write-once; guard triggers enforce token-record and outbox column transitions independently of function code (ADR-005 §2.8.5). *Revision 2.6:* guards also cover inserts and deletes, are `ENABLE ALWAYS`, and the full role-versus-operation matrix is in ADR-005 §2.8.6. The worker runs as `nexus_mailer`, a role with **no table privileges**. It resolves the recipient and minimal template data only through narrowly scoped `SECURITY DEFINER` functions, derives the token deterministically from the event (so retries reproduce the same link), and records only its hash. It alone holds the token keys and the email-provider credentials. Plaintext tokens never pass through the outbox, Celery messages, Redis or logs ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.2–§2.8.3). Notification and digest emails (Phase 6) are not covered by this design yet (`OQ-29`).
6. **Retries.** Exponential backoff with jitter and a bounded number of retries. Permanent failures are logged with the tenant ID and task ID.
7. **Settings (proposed):** `acks_late=True`, `task_reject_on_worker_lost=True`, a prefetch multiplier of 1 for long tasks, and a Redis visibility timeout longer than the longest task. Task time limits *(project owner, 2026-12-25)*: soft 120 seconds, hard 180 seconds; visibility timeout 240 seconds.
8. **Sync DB access (Agreed (review), `OQ-17`).** Workers use the **prefork** pool and a separate sync engine created in `worker_process_init`, after the fork. `gevent`/`eventlet` pools and asyncio inside tasks are **not allowed**. Each task run gets its own `Session`; the `TenantTask`/`PlatformTask` base class owns its transaction, and the same `after_begin` hook sets the tenant context.
9. **Result backend.** Disabled unless a use case needs it. Job status that users can see is stored in PostgreSQL.

**Phasing (confirmed by the project owner, 2026-12-24).** The worker foundation (engine after fork, task base classes, outbox relay, email-delivery worker) moves from Phase 6 to **Phase 2**, because Phase 2 already needs verification, reset and invitation emails. Notification fan-out and digests stay in Phase 6. See [DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md).

---

## 10. Cross-Cutting Concerns

| Concern | Approach | Status |
|---|---|---|
| Configuration | Environment variables → typed settings (Pydantic). No secrets in the repository. | Proposed |
| Logging | Structured JSON logs with `request_id`, `tenant_id`, `user_id`, `operation_name`. No PII or secrets in logs. | Proposed; tooling Open (`OQ-14`) |
| Health checks | REST `GET /health/live` and `GET /health/ready` (checks the DB and Redis). May be restricted to the internal network at the reverse proxy. | Proposed |
| File storage | GraphQL manages metadata and authorization; the browser uploads and downloads directly through short-lived signed URLs | Pattern Agreed (review); provider **Deferred** ([ADR-008](decisions/ADR-008-OBJECT-STORAGE.md)) |
| Rate limiting | Redis counters per IP, per user and per tenant | Proposed |
| Time | Stored and processed in UTC (`timestamptz`). The client renders it in the user's zone. | Proposed |
| IDs in the API | Opaque global IDs (see [GRAPHQL_ARCHITECTURE](GRAPHQL_ARCHITECTURE.md) §3) | Proposed |
