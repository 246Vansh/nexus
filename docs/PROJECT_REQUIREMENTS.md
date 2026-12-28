# Nexus — Project Requirements

| | |
|---|---|
| **Status** | **Approved as the Phase 1 baseline** by the project owner, 2026-12-24, as of commit `22452b7`. Items marked Open, Proposed or Deferred keep that status. Phase 1 is not authorized by this approval |
| **Last updated** | 2026-12-28 (state of the ADR-004 §7.2 items corrected; no decision changed); before that 2026-12-25 (**Phase 2 authorized** by the project owner, [DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md) §1.1); earlier the same day (Batches 1 to 5 and the design-decision closures, ADR-005 §6, points 9 and 10; Phase 2 not authorized); earlier the same day (project-owner decisions recorded for `OQ-30`, `OQ-33` and `OQ-34`; all three stay Open); before that 2026-12-24 (`OQ-30` maximum attempts split into two separate limits by the project owner, the send-generation limit counted per outbox event, no value selected; `OQ-30` stays Open); earlier the same day (`OQ-30` timing decided by the project owner, no value selected; `OQ-30` stays Open); earlier the same day (`OQ-30` text extended with token retention and maximum delivery attempts, which ADR-005 already assigned to it; `OQ-30` stays Open); earlier the same day (`OQ-36` added, Open); earlier the same day (`OQ-19` visibility clarified by the project owner; `OQ-35` added, Open); earlier the same day (`OQ-08`, `OQ-31` and `OQ-33` text corrected or clarified, no status changed); earlier the same day (`OQ-11` timing aligned with the project-owner decision, [DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md) §1.1, C3; `OQ-11` stays Open); earlier the same day (ADR and `OQ` status text aligned with the project-owner decisions of 2026-12-19, 2026-12-22 and 2026-12-24; no requirement changed); before that 2026-12-12 (revision 2.7 — see [REVISION_SUMMARY](REVISION_SUMMARY.md)) |
| **Owners** | Nexus engineering |
| **Related** | [SYSTEM_ARCHITECTURE](SYSTEM_ARCHITECTURE.md), [ADR-001](decisions/ADR-001-TECHNOLOGY-SELECTION.md) to [ADR-009](decisions/ADR-009-RICH-TEXT-FORMAT.md), [DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md), [TESTING](TESTING.md) |

This document records what Nexus must do, what is already agreed, and what is still unknown. It is the **master register** of open questions (`OQ-xx`), risks (`R-xx`) and conflicts (`C-xx`). Other documents refer to these IDs instead of repeating them.

> **Reading convention.** In every Nexus document:
> **Agreed** means the item came from the project brief and is decided.
> **Agreed (review)** means the project leads decided the *direction* in the architecture review follow-up (2026-12-12). The ADR that records it stays **Proposed** until it is formally accepted, and its details may still change in review.
> **Proposed** means the author recommends it and it still needs approval. A **conditional** proposal names the condition or prototype that must succeed first (for example ADR-007). It must never be treated as approved before then.
> **Open** means it is undecided and must not be assumed during implementation.
> **Deferred** means the decision is intentionally postponed until a named **decision gate**. Nothing that depends on it may be implemented before the gate is passed.

---

## 1. Product Summary

Nexus is a **multi-tenant B2B SaaS platform**. Its first product is an **integrated project management application**.

- A **tenant** is one customer organization (a company or team that subscribes to Nexus).
- **Users** belong to one or more tenants through **memberships**, and each membership carries a role.
- One tenant's data must never be visible to, or changeable by, another tenant. This is the platform's most important property. See [TENANT_ISOLATION](TENANT_ISOLATION.md).
- "Platform" means capabilities shared by every Nexus product: identity, tenancy, access control, notifications and auditing. The project management application is the first product built on top of them. More products may follow, and that is why the architecture is a modular monolith.

## 2. Agreed Constraints (from project brief)

### 2.1 Technology (Agreed)

| Area | Technology |
|---|---|
| Frontend | Nuxt, Vue 3, TypeScript, Tailwind CSS, Pinia |
| Backend | Python, FastAPI, Strawberry GraphQL, Pydantic |
| Database | PostgreSQL, SQLAlchemy 2.0, Alembic |
| Infrastructure | Redis, Celery, Docker, Docker Compose |
| Testing / quality | Pytest, Playwright, Ruff, Mypy |
| Package management | uv (Python), pnpm (frontend) |

The rationale for each choice is in [ADR-001](decisions/ADR-001-TECHNOLOGY-SELECTION.md).

### 2.2 Architecture (Agreed)

1. **Modular monolith.** There is one deployable backend, split internally into modules with clear boundaries.
2. **Shared database, shared schema multi-tenancy.** All tenants share the same tables, and every tenant-owned row carries a `tenant_id`.
3. **GraphQL-first application API.** The Nuxt frontend talks to the backend through GraphQL.
4. **REST only for infrastructure and external integrations where appropriate.** Examples are health checks, webhooks, OAuth/OIDC callbacks and, if approved, file upload/download (see `C-01`).

### 2.3 Working Rules (Agreed)

- No application code, dependency installation or database migrations until the documentation is approved.
- Every architectural decision is documented together with its reasoning, as an ADR in `docs/decisions/`.
- No additional technology is introduced without written justification and approval.
- Conflicts, gaps and risks are surfaced. They are not resolved by silent assumption.

## 3. Functional Requirements

> ⚠️ **The brief does not define the project-management feature set (`OQ-01`).** The list below is a **proposed baseline** taken from common B2B project-management products. It is a starting point for discussion and is not an agreed scope.

### 3.1 Platform capabilities

| ID | Requirement | Status |
|---|---|---|
| FR-P-01 | Create a tenant (organization) with a unique, URL-safe slug | Proposed |
| FR-P-02 | User registration (with email verification), sign-in, sign-out and password reset | Proposed — email/password MVP per [ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md) (Agreed (review)). SSO and MFA **Deferred**. |
| FR-P-03 | Invite users to a tenant by email, then accept or revoke the invitation | Proposed |
| FR-P-04 | A user can belong to several tenants and switch between them | Proposed — mechanism per [ADR-004](decisions/ADR-004-TENANT-RESOLUTION.md) (Agreed (review)) |
| FR-P-05 | Tenant-level roles: Owner, Admin, Member, Guest | Proposed |
| FR-P-06 | Tenant settings: name, branding basics. The slug is chosen at creation and is immutable in the MVP (A4, project owner, 2026-12-25) | Proposed |
| FR-P-07 | Deactivate or remove a member while keeping their historic authorship | Proposed |
| FR-P-08 | Audit trail of security-relevant actions | Proposed — initial MVP scope set by `OQ-19` (Answered, project owner, 2026-12-19); full functionality is implemented in Phase 2 |
| FR-P-09 | In-app notifications, plus email notifications | Proposed — email depends on `OQ-08` |
| FR-P-10 | Tenant offboarding: export and deletion of a tenant's data | Proposed — depends on `OQ-11` |

### 3.2 Project management capabilities (proposed MVP)

| ID | Requirement | Status |
|---|---|---|
| FR-PM-01 | Create, edit, archive and delete projects | Proposed |
| FR-PM-02 | Project membership with project-level roles (Manager, Contributor, Viewer) | Proposed |
| FR-PM-03 | Tasks with title, rich-text description, status, priority, assignee, reporter, due date | Proposed. The rich-text format is **Deferred** to [ADR-009](decisions/ADR-009-RICH-TEXT-FORMAT.md); structured content is Agreed (review). |
| FR-PM-04 | Human-readable task keys per project (e.g. `NEX-142`) | Proposed |
| FR-PM-05 | Configurable workflow statuses per project, each grouped into a category (To Do / In Progress / Done) | Proposed |
| FR-PM-06 | Sub-tasks (one level of parent/child) | Proposed |
| FR-PM-07 | Labels on tasks | Proposed |
| FR-PM-08 | Comments on tasks | Proposed |
| FR-PM-09 | Task activity history (who changed what, and when) | Proposed |
| FR-PM-10 | List and board (Kanban) views with filtering, sorting and manual ordering | Proposed |
| FR-PM-11 | Watch a task and receive notifications when it changes | Proposed |
| FR-PM-12 | File attachments on tasks | **Open** — needs object storage (`OQ-07`). The upload pattern is Agreed (review); the provider is **Deferred** to [ADR-008](decisions/ADR-008-OBJECT-STORAGE.md). |
| FR-PM-13 | Search across tasks within a tenant | Proposed — PostgreSQL full-text search at first |
| FR-PM-14 | Milestones and/or sprints | **Open** — `OQ-01` |
| FR-PM-15 | Real-time updates, such as a board refreshing when a teammate moves a card | **Open** — `OQ-06` |

## 4. Non-Functional Requirements

> ⚠️ The brief gives **no quantitative targets (`OQ-10`)**. The values below are placeholders. Their only purpose is to make the design concrete enough to review, and each one must be confirmed or replaced.

| ID | Category | Requirement (placeholder) |
|---|---|---|
| NFR-01 | Isolation | No path, whether API, background job, cache, file, log or export, may expose one tenant's data to another. **Non-negotiable.** |
| NFR-02 | Security | Follow the OWASP ASVS Level 2 controls that apply to the system (see [SECURITY](SECURITY.md)) |
| NFR-03 | Performance | p95 GraphQL latency < 300 ms for typical reads at the expected load *(placeholder)* |
| NFR-04 | Scale | Design for ~1,000 tenants, ~50,000 users and ~10M tasks before sharding is needed *(placeholder)* |
| NFR-05 | Availability | 99.9% monthly for the application API *(placeholder)* |
| NFR-06 | Durability | RPO ≤ 15 min, RTO ≤ 4 h *(placeholder)* |
| NFR-07 | Observability | Structured logs that carry request ID, tenant ID and user ID; metrics; error tracking (`OQ-14`) |
| NFR-08 | Maintainability | Python code passes Ruff and Mypy in strict mode. Module boundaries are documented and enforced. |
| NFR-09 | Testability | Every GraphQL operation has an automated cross-tenant isolation test |
| NFR-10 | Accessibility | WCAG 2.2 AA for the web UI *(placeholder)* |
| NFR-11 | Browser support | Latest two versions of Chrome, Edge, Firefox and Safari *(placeholder)* |
| NFR-12 | Internationalization | English only at launch. Text is not hard-coded in a way that blocks later i18n *(placeholder)* |

## 5. Out of Scope (until stated otherwise)

- Native mobile applications.
- An offline-first client.
- A public, customer-facing API and API keys (`OQ-20`).
- Database-per-tenant or schema-per-tenant isolation. This is excluded by the agreed architecture.
- Microservices. This is excluded by the agreed architecture.

---

## 6. Open Questions Register

Each question names what it blocks. **Blocking** means that phase cannot start without an answer.

| ID | Question | Why it matters | Blocks |
|---|---|---|---|
| **OQ-01** | What is the MVP feature set of the project-management app? Are sprints, milestones, time tracking, custom fields or dependencies in scope? | Drives the data model and the roadmap | Phase 5 (blocking) |
| **OQ-02** | How do users authenticate: built-in email and password, an external identity provider (OIDC), or both? Are SSO (SAML/OIDC), SCIM provisioning or MFA required? | B2B buyers often require SSO. The answer may add a technology (an IdP or libraries). | Phase 2 (blocking) |
| **OQ-03** | How is the active tenant identified in requests: subdomain, URL path or header? Can one user belong to many tenants? | Affects routing, cookies, DNS/TLS, the frontend and isolation | Phase 2 (blocking) |
| **OQ-04** | Should Nuxt run with server-side rendering (SSR) or as a client-rendered SPA? | SSR adds a Node.js server tier and makes auth more complex | Phase 4 (blocking) |
| **OQ-05** | Which GraphQL client and TypeScript code generator will the frontend use? | Not in the agreed stack, yet needed for typed operations and caching | Phase 4 (blocking) |
| **OQ-06** | Are real-time updates (GraphQL subscriptions / WebSockets) required for the MVP? | Affects the infrastructure (WebSocket handling, Redis pub/sub) and the scaling model | Phase 5 |
| **OQ-07** | Are file attachments required? If so, which object storage (S3-compatible)? | Needs a technology outside the agreed stack | FR-PM-12 |
| **OQ-08** | Which provider sends email (invitations, notifications)? | Needs an external service | Phase 6 |
| **OQ-09** | Where does production run: cloud provider, container orchestration, managed PostgreSQL and Redis? | Docker Compose suits development, not production (`C-04`) | Phase 8 (blocking) |
| **OQ-10** | What are the real scale, latency and availability targets? | Validates or invalidates the shared-schema design and the sizing | Phase 7 |
| **OQ-11** | What compliance applies (GDPR, SOC 2, HIPAA)? Data residency? Retention and tenant-deletion SLAs? | Shared-schema tenancy makes per-tenant residency and deletion harder | Phase 8 (blocking) |
| **OQ-12** | Are billing, subscription plans and feature entitlements needed, and when? | Adds tenant state (plan, limits) and possibly a payment provider | Roadmap |
| **OQ-13** | Under what policy may platform operators (support staff) access tenant data? | Needs a controlled, audited way around isolation | Phase 2 |
| **OQ-14** | Which observability stack (logging, metrics, tracing, error tracking)? | Not in the agreed stack | Phase 7 |
| **OQ-15** | Should PostgreSQL Row-Level Security (RLS) be adopted as a defense-in-depth layer? | **Recommended.** Strongly reduces leak risk, at some operational cost (`R-07`). | Phase 2 (blocking) |
| **OQ-16** | Which primary key strategy: UUIDv7 or `bigint` identity? | Affects IDs exposed in the API, index locality and enumeration | Phase 2 (blocking) |
| **OQ-17** | How do Celery workers reach the database, given that Celery is synchronous and the API is async? | See `C-03` / `R-03` | Phase 2 (revision 2: the worker foundation moved from Phase 6; see §6.1) |
| **OQ-18** | Which frontend lint, type-check and unit-test tools (e.g. ESLint, `vue-tsc`, Vitest)? | The agreed quality tools cover only Python and end-to-end testing (`C-05`) | Phase 1 |
| **OQ-19** | What must the audit log record, and for how long? Is it visible to tenant admins? | Data model, storage growth, compliance | Phase 2. *Initial scope **Answered** (project owner, 2026-12-19; see §6.1); full audit-log implementation is Phase 2 work.* |
| **OQ-20** | Will customers need a public API, API keys or outbound webhooks? | Affects auth design and the REST surface | Roadmap |
| **OQ-21** | Which runtime versions: Python, Node.js, PostgreSQL, Redis? | Needed to pin the toolchain. **Also decides UUIDv7 vs. UUIDv4** ([ADR-006](decisions/ADR-006-PRIMARY-KEYS.md)). **Answered** (accepted by the project owner, 2026-12-19) — see §6.1. | Phase 1 (blocking) |

### 6.1 Status of open questions after revision 2

| ID | Status | Where |
|---|---|---|
| OQ-01 | **Open** | — |
| OQ-02 | MVP: **Agreed (review)** — email/password, Argon2id, verification, PostgreSQL sessions. SSO, SAML, SCIM, MFA: **Deferred** (gate: first customer requirement or before public beta). | [ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md) (Accepted, §6 scope) |
| OQ-03 | **Agreed (review)** — `X-Nexus-Tenant` with tenant UUID, verified every request | [ADR-004](decisions/ADR-004-TENANT-RESOLUTION.md) (Accepted, §7.5 scope; one §7.2 item Open for Phase 3; user disabling is not part of Phase 2) |
| OQ-04 | **Proposed** — SPA (unchanged) | [SYSTEM_ARCHITECTURE](SYSTEM_ARCHITECTURE.md) §2.1 |
| OQ-05 | **Proposed, conditional** on a prototype — urql + Graphcache + GraphQL Code Generator | [ADR-007](decisions/ADR-007-GRAPHQL-CLIENT.md) |
| OQ-06 | **Open** | — |
| OQ-07 | **Open** (scope). Storage pattern Agreed (review); provider **Deferred**. | [ADR-008](decisions/ADR-008-OBJECT-STORAGE.md) (Deferred) |
| OQ-08 | **Open — no provider chosen.** *Revision 2.6:* required capabilities defined (idempotency keys, message IDs, definitive success signal, signed delivery-event webhooks, duplicate/delayed webhook handling, retry behaviour, per-message link-tracking control, body retention) in [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.7. Blocks production sign-up; Phase 2 uses a development mail sink (**Mailpit**, `OQ-25`, Answered 2026-12-19; development and CI only). **Dependency:** verifying `OQ-31` needs trial accounts of candidate providers during Phase 2 (evaluation, not selection). | [ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md) §5, [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.7 |
| OQ-09 | **Open**. Same-origin deployment is now a requirement on the chosen hosting. | [ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md) §2.4 |
| OQ-10 | **Open** | — |
| OQ-11 | **Open** until Phase 8 (project owner, 2026-12-24). Until it is decided, Phase 2 must not make unsupported compliance claims or establish irreversible retention policies. | [DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md) §1.1 (C3) |
| OQ-12 | **Open** | — |
| OQ-13 | **Answered** (project owner, 2026-12-19). In Phase 2 and the MVP there is **no** platform-operator access to tenant data: no operator read or write access, and no exceptional or second-approval workflow. `nexus_platform_admin` stays **Deferred** and is not created. Any future operator access needs a separate, documented, security-reviewed approval by the owner. | [TENANT_ISOLATION](TENANT_ISOLATION.md) §8, [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.1 |
| OQ-14 | **Open** | — |
| OQ-15 | **Agreed (review)** — adopt RLS with the controls in ADR-005 | [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) (Accepted 2026-12-22, §6 scope as clarified 2026-12-24) |
| OQ-16 | **UUIDv7 selected** by the project owner, 2026-12-19, subject to ADR-006 §2.2. ADR-006 is **Accepted within the verified scope of §2.2** (project owner, 2026-12-25), also for `tenants.id`. Toolchain smoke-checked 2026-12-22; the fallback is UUIDv4. | [ADR-006](decisions/ADR-006-PRIMARY-KEYS.md) §2.2.1 |
| OQ-17 | **Agreed (review)** — separate sync engine created after fork | [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.6 |
| OQ-18 | **Agreed (review)** — @nuxt/eslint, Prettier, Nuxt type checking, Vitest, Nuxt test utilities, Playwright + axe | [ADR-002](decisions/ADR-002-FRONTEND-QUALITY-TOOLING.md) (Accepted, §6.1 scope) |
| OQ-19 | **Answered — initial scope** (project owner, 2026-12-19). Full audit-log implementation is Phase 2 work. **Recorded events:** successful and failed sign-ins; sign-outs and session revocations; password changes and resets; email verification; invitation creation, acceptance and revocation; membership activation, deactivation and removal; tenant role changes; important tenant settings changes; data exports; tenant deletion requests. **Visibility:** tenant Owners and Admins can view their own tenant's audit events only; no cross-tenant visibility and no platform-operator access (consistent with `OQ-13`). *Clarified by the project owner, 2026-12-24:* this visibility covers `audit_events` only; tenant Owners and Admins cannot read account-wide events in `global_security_events` ([DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md) §1.1, C14). **Integrity:** append-only. **Retention:** 12 months, provisional, for `audit_events`; also 12 months, provisional, for `global_security_events` (project owner, 2026-12-25); subject to `OQ-11` and future compliance or customer requirements. This answer settles the initial scope for G2; building the full audit-log functionality remains Phase 2 work. | [SECURITY](SECURITY.md) §9, [DATABASE_DESIGN](DATABASE_DESIGN.md) §4.6 |
| OQ-20 | **Open** | — |
| OQ-21 | **Answered** — accepted by the project owner, 2026-12-19. Python 3.14.11, Node.js 26 LTS, PostgreSQL 18.x (18.7 or later), Redis 8.2.x. Official release information confirms: Python 3.14.11 exists; Node.js 26 is Active LTS; PostgreSQL 18.7 exists; Redis 8.2 is an extended-support release; Psycopg 3 supports Python 3.14 and PostgreSQL 18. Dependency compatibility was met at the G1 smoke-test threshold, 2026-12-22 (limitations: [DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md) §1.1). Exact container patch tags are pinned in Phase 1. | [ADR-001](decisions/ADR-001-TECHNOLOGY-SELECTION.md) §2.1 (with sources); IDs: [ADR-006](decisions/ADR-006-PRIMARY-KEYS.md) §2.2.1 |
| **OQ-22** *(new)* | Which AsyncSession concurrency strategy (serial field execution or gated loaders)? | [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.5 — **Open**, prototype required before Phase 3 |
| **OQ-23** *(new)* | Which password hashing library, and how are breached passwords checked? | [ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md) §2.1, §5 — **Answered** (project owner, 2026-12-19). **Library:** `argon2-cffi`, algorithm Argon2id; parameters tuned against the production hardware (still depends on `OQ-09`). **Breached-password check:** Have I Been Pwned Pwned Passwords API using k-anonymity, on registration, password change and password reset. Only the first five characters of the locally computed SHA-1 hash are sent; returned suffixes are compared locally; the password and full hash are never sent. **Fail closed:** if HIBP is unavailable, the password-setting operation is rejected. Outbound requests are permitted only to the fixed, approved HIBP endpoint, for this purpose. Details in [SECURITY](SECURITY.md) §3. |
| **OQ-24** *(new)* | Which headless accessible UI-primitive library? | ADR-001 §4.3, [ADR-002](decisions/ADR-002-FRONTEND-QUALITY-TOOLING.md) §4 — **Open**, before Phase 4 |
| **OQ-25** *(new)* | Which development mail sink for local and CI email tests? | [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8 — **Answered** (project owner, 2026-12-19): **Mailpit**, development and CI only, never production; SMTP with STARTTLS required; automated tests retrieve captured messages through Mailpit's API; run from an exact pinned Docker image; no external forwarding or delivery to real users. The separate relay and mailer processes and the token-hash-before-send rule are unchanged. The production provider (`OQ-08`) and any SMTP or HTTP client library approvals remain **Open**. Details in [TESTING](TESTING.md) §14. |
| **OQ-26** *(new)* | Session idle and absolute timeouts; `SameSite=Lax` or `Strict`? | [ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md) §5 — **Closed** (project owner, 2026-12-25; not implemented or tested). Idle 24 hours, absolute 14 days, `SameSite=Lax` (§2.10). The project owner signed off the security review for the MVP, with the remaining risks accepted in §2.11 |
| **OQ-27** *(2.2)* | Under which Redis 8 licence (RSALv2, SSPLv1 or AGPLv3) will Nexus use Redis commercially? Or will it use a managed service, or a replacement? | [ADR-001](decisions/ADR-001-TECHNOLOGY-SELECTION.md) §2.2 — **Open**; licensing gate G8 before any commercial deployment; needs legal review |
| **OQ-28** *(2.2; resolved 2.3)* | Do the outbox relay and the email-delivery worker run as separate processes and roles (proposed) or as one? **Agreed (revision 2.3): two separate processes**, `nexus_outbox_relay` and `nexus_mailer`; relay holds no token keys; messages carry event IDs only. | [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.3 — **Resolved (Agreed)**; accepted with ADR-005 §2.8, 2026-12-22 |
| **OQ-29** *(2.2)* | How are notification and digest emails (which contain tenant business content) delivered without giving the email-delivery worker broad tenant-data access? | [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.3 covers only token-bearing emails — **Open**, before Phase 6 |
| **OQ-30** *(2.2, extended 2.4 and 2026-12-24)* | Token lifetimes, resend rate limits and key-rotation cadence; *(2.4)* delivery lease duration, redispatch interval and delivery window; *(2026-12-24)* `auth_tokens` retention period; and two separate limits, decided independently of each other *(project owner, 2026-12-24)*: the **authorized send-generation limit** (maximum number of send generations **per outbox event**, not per invitation; for invitation, email-verification and password-reset emails; each invitation resend creates a new event and starts a new count, and resend frequency is governed separately by the resend rate limits) and the **relay redispatch limit** (maximum number of delivery retries for an existing outbox event). The retention period and the delivery window are set in fixed hours. *(2026-12-25)* Also part of this question: outbox-event retention, the redispatch backoff, and the provider, Celery and PostgreSQL timeouts that ADR-005 assigns to it (§2.6, §2.8.4.4, §2.8.6.4) | [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.2, §2.8.4, §2.8.5.2, §2.8.6.2 — **Closed** as a design decision (project owner, 2026-12-25; not implemented or tested). *Timing (project owner, 2026-12-24):* each value is decided before the first migration or database constraint that depends on it, and all remaining values before Phase 2 exit. No provisional placeholder values are authorized. Retention decisions respect C3 ([DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md) §1.1): no irreversible retention policy before `OQ-11` is resolved. *Values (project owner, 2026-12-25):* listed in [DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md) §1.1, including 3 send generations and 8 redispatch retries (not counting the initial dispatch) per outbox event. Every listed value is decided. The recording mechanisms are tracked separately in `OQ-37`. No automated deletion of Phase 2 data runs before `OQ-11` is resolved and retention is authorized |
| **OQ-31** *(2.4; recommendation 2.5)* | Does the email link carry the token as a query parameter or as a URL fragment read by the frontend and POSTed to `/auth/*`? (Exposure through `Referer`, proxy and server logs, browser history.) | **Proposed: URL fragment** ([ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md) §2.9, proposed amendment). Not accepted before real delivery-path testing against the §2.9.1 criteria (revision 2.6); fallback specified. Stays Proposed until all required evidence is complete, including the Phase 3 check of an actual invitation link ([DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md) §1.1, C7). |
| **OQ-32** *(2.6; resolved 2.7)* | Split the single mail-function owner role into three per-function owner roles (recommended), or keep one owner mitigated by guard triggers? | **Resolved (revision 2.7): three owners** (`nexus_mail_prepare_owner`, `nexus_mail_token_owner`, `nexus_mail_complete_owner`), fully specified in [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.8.1; accepted with ADR-005 §2.8, 2026-12-22. |
| **OQ-33** *(2.7)* | Add RLS to `users` and `tenants` (visible only to the current user, members of the current tenant, and the user's own tenants), with a narrow sign-in lookup function? | [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.8.3 — **Open** for later phases. *(Project owner, 2026-12-25)* Not adopted in Phase 2: grants and the existing security controls apply. The G2 prototype is complete (G2 passed 2026-12-19), but its optional experiment for this question (E1) was not run, so evidence for sign-in and tenant resolution under such policies is still needed before adoption |
| **OQ-34** *(2.7)* | Move invitation-token consumption into a narrow function as well, removing `nexus_app`'s read of `invitations.token_hash`? | [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.8.2 — **Open**. *(Project owner, 2026-12-25)* In Phase 2, acceptance stays in the application service |
| **OQ-35** *(2026-12-24)* | What is the event catalogue for `global_security_events`, what are the remaining classification details, and should a reader ever be approved? The classification rule and the account-wide events are decided (C13, C14). *Decided 2026-12-25:* the catalogue, the fields, the writer and the key-compromise event. **Only the possibility of a future reader is still open.** No runtime reader is approved (C16). *2026-12-25:* the only writer is a dedicated privileged function; no runtime role has a privilege on the table. The no-reader policy is sufficient for that migration and for Phase 2 exit criterion 8, so a reader decision is not required for either. | [DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md) §1.1, [DATABASE_DESIGN](DATABASE_DESIGN.md) §4.6.1 — **Open** |
| **OQ-36** *(2026-12-24)* | Invitation acceptance checks the tenant's status, the user's enabled status and the user's verified email. Each may change after the check and before the acceptance commits. Is that outcome acceptable, or must acceptance be protected against it? *Decided by the project owner, 2026-12-25:* acceptable, without additional locks on the user or tenant row; every later request must enforce the current user and tenant status. This is separate from the lock-wait limitation in A5-5. | [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.4, §2.8.6.4 — **Closed** as a design decision (project owner, 2026-12-25; not implemented or tested) |
| **OQ-37** *(2026-12-25)* | What is the remaining specification of the functions that record the outbox terminal states: names, signatures and results, owner roles, reason codes and where they are stored, and the exact column privileges and RLS policies, including read access to `failed_at` for the existing mail-function owners? *Four mechanism questions were separated from `OQ-30` by the project owner:* (1) recording a permanent failure and (2) reporting a definitive provider rejection: decided 2026-12-25; (3) the tenant comparison of A5-2b and (4) excluding the completion timestamps from `nexus_app`'s `INSERT`: decided 2026-12-25. All four must be in place in the dependent migrations. | [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.3, §2.8.8.1 — **Closed** as a design decision (project owner, 2026-12-25; not implemented or tested). The `outbox_events` and mail-function migrations must follow it |

## 7. Conflicts Register

| ID | Conflict | Proposed resolution (needs approval) |
|---|---|---|
| **C-01** | "GraphQL-first" vs. **file uploads**. GraphQL has no standard upload mechanism, and the community multipart spec is a known CSRF vector. | **Revised (Agreed (review)):** GraphQL manages file metadata and authorization, and returns short-lived signed URLs. The browser uploads to and downloads from private object storage directly. File bytes never pass through the API, and **no REST file endpoints are needed**. (Previous proposal: REST upload/download endpoints.) Details **Deferred** to [ADR-008](decisions/ADR-008-OBJECT-STORAGE.md). |
| **C-02** | **Pydantic and Strawberry** can both define schemas, which risks duplicate definitions. Strawberry's Pydantic integration is marked experimental. | Strawberry types define the API contract. Pydantic models define validated service-layer inputs and settings. They are mapped explicitly, without the experimental integration. See [GRAPHQL_ARCHITECTURE](GRAPHQL_ARCHITECTURE.md). |
| **C-03** | **Celery is synchronous**, while FastAPI and SQLAlchemy run async. | Use **psycopg 3**, which offers both sync and async APIs, as the single PostgreSQL driver. Celery tasks use a sync engine and FastAPI uses an async one, sharing the same models. **Agreed (review):** the worker engine is created after fork ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.6). |
| **C-04** | **Docker Compose** is listed under infrastructure, but it is a local and single-host tool, not a production orchestrator. | Use Docker Compose for local development and CI. The production target is decided under `OQ-09`. |
| **C-05** | The quality toolchain (Ruff, Mypy) covers **only Python**. Nothing lints or unit-tests the frontend. | **Agreed (review):** see [ADR-002](decisions/ADR-002-FRONTEND-QUALITY-TOOLING.md). |
| **C-06** | "No additional technologies" vs. needs that a B2B PM SaaS almost always has: object storage, email, an identity provider, a GraphQL client, observability. | Treat each as an explicit decision with its own ADR. Nothing is added implicitly. |
| **C-07** | **Pinia plus a GraphQL client cache** gives server data two possible sources of truth. | Pinia holds client and session state only (current user, active tenant, UI preferences). Server data stays in the GraphQL client cache. See [SYSTEM_ARCHITECTURE](SYSTEM_ARCHITECTURE.md) §2. |

## 8. Risk Register

Severity: 🔴 Critical · 🟠 High · 🟡 Medium

| ID | Risk | Sev. | Mitigation | Owner doc |
|---|---|---|---|---|
| **R-01** | A query without a tenant filter leaks another tenant's data. This is the inherent risk of shared-schema tenancy. | 🔴 | Five-layer enforcement: context → service → ORM auto-filter → composite foreign keys → RLS. Automated isolation tests. | [TENANT_ISOLATION](TENANT_ISOLATION.md) |
| **R-02** | Tenant context is lost or wrong in background jobs, caches, file paths or logs | 🔴 | Tenant ID passed explicitly to every job. Tenant-prefixed cache keys. Job wrapper that re-establishes the context. | [TENANT_ISOLATION](TENANT_ISOLATION.md) §7 |
| **R-03** | The async/sync split (FastAPI vs. Celery) leads to duplicated DB setup or event-loop misuse | 🟠 | One driver (psycopg 3), shared models, separate engine factories | [SYSTEM_ARCHITECTURE](SYSTEM_ARCHITECTURE.md) §9 |
| **R-04** | Strawberry's Pydantic integration is experimental and may change or break | 🟡 | Do not depend on it; map explicitly (`C-02`) | [GRAPHQL_ARCHITECTURE](GRAPHQL_ARCHITECTURE.md) |
| **R-05** | GraphQL N+1 queries and abusive or expensive queries cause denial of service | 🟠 | DataLoader, depth/alias/token limits, pagination caps, statement timeouts, rate limits | [GRAPHQL_ARCHITECTURE](GRAPHQL_ARCHITECTURE.md) §8 |
| **R-06** | Noisy neighbour: one large tenant degrades service for everyone | 🟡 | Per-tenant rate limits, query timeouts, tenant-leading indexes, monitoring by tenant | [TENANT_ISOLATION](TENANT_ISOLATION.md) §10 |
| **R-07** | RLS relies on a per-transaction session variable. A misconfigured connection pooler, or a value set outside a transaction, could leak context between requests. A context set only once per request is missing from later transactions, and a reused connection returns `''` instead of NULL. | 🟠 | Only `set_config(..., true)`, applied by an `after_begin` hook on **every** transaction; `NULLIF`-safe policies; `nexus_app` is `NOBYPASSRLS` and owns no tables; pool-reuse tests | [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.2–§2.3 |
| **R-08** | Nuxt SSR adds a server tier, cookie forwarding and more CSRF/XSS surface | 🟡 | Decide `OQ-04`. The default recommendation is SPA mode for the authenticated app. | [SYSTEM_ARCHITECTURE](SYSTEM_ARCHITECTURE.md) §2 |
| **R-09** | Under-specified requirements (`OQ-01`, `OQ-10`) cause data-model rework | 🟠 | Lock the MVP scope before Phase 5. Keep the domain schema minimal and additive. | This document |
| **R-10** | An authorization check is skipped because checks are spread across resolvers | 🟠 | Authorization enforced in the service layer, which is the single source of truth. Resolvers stay thin. Deny by default. | [GRAPHQL_ARCHITECTURE](GRAPHQL_ARCHITECTURE.md) §7 |
| **R-11** | Global identifiers (tenant slugs, emails) let outsiders enumerate tenants or users | 🟡 | Uniform error responses. Rate-limited lookups. `NOT_FOUND` instead of `FORBIDDEN` for cross-tenant IDs. | [SECURITY](SECURITY.md) |
| **R-12** | Redis as the Celery broker can lose queued tasks on failure unless it persists data | 🟡 | Enable Redis AOF persistence. Make tasks idempotent. Recover critical work through an outbox (future). | [SYSTEM_ARCHITECTURE](SYSTEM_ARCHITECTURE.md) §9 |
| **R-13** | A schema migration on a shared table locks or affects every tenant at once | 🟡 | Expand/contract migration discipline, lock timeouts, concurrent index builds | [DATABASE_DESIGN](DATABASE_DESIGN.md) §8 |
| **R-14** *(new)* | Concurrent resolvers or DataLoaders use one `AsyncSession` at the same time, causing errors or corrupted session state. A simple lock around `execute()` does not prevent this. | 🔴 | Strategy **Open** (`OQ-22`); prototype and validation required before Phase 3 | [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.5 |
| **R-15** *(new)* | A mutation returns a domain error as data while its partial writes are committed | 🟠 | Rollback-only rule; one top-level mutation per operation; transaction tests | [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.7 |
| **R-16** *(new)* | DataLoaders apply the tenant filter but skip visibility rules, so guests reach private-project data through edges | 🟠 | Visibility-aware loaders; `node(id:)` uses the same loaders; edge-based authorization tests | [GRAPHQL_ARCHITECTURE](GRAPHQL_ARCHITECTURE.md) §8 |
| **R-17** *(new)* | Per-tenant SSO linked by email lets one tenant's identity provider sign in as another tenant's user | 🔴 | Link by immutable provider identity only; no email-only linking; SSO sessions bound to their tenant | [ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md) §2.8 |
| **R-18** *(new)* | Tests run as a superuser or table owner and pass without exercising RLS | 🔴 | Tests run as `nexus_app`; a fixture asserts the role; catalog checks | [TESTING](TESTING.md) §4 |
| **R-19** *(new)* | The `SECURITY DEFINER` invitation lookup is misconfigured (search path, grants, over-broad results) | 🟠 | Controls in ADR-005 §2.4; security review of any change; dedicated tests | [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.4 |
| **R-20** *(new)* | Events are lost between commit and enqueue | 🟡 | Transactional outbox in Phase 2 | [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8 |
| **R-21** *(new)* | Trusted documents couple frontend and API deployments; a mismatch rejects valid requests | 🟡 | Deploy the manifest with the API; overlap window; settle with `OQ-09` | [ADR-007](decisions/ADR-007-GRAPHQL-CLIENT.md) §2.4 |
| **R-22** *(new)* | Library behaviour assumed by the design is unproven: `after_begin` SQL through the AsyncSession bridge; a Strawberry transaction-owner mechanism that follows the order execute → serialize in memory → commit/rollback → send (revision 2.1); Graphcache with payload unions | 🟠 | Prototypes with explicit exit criteria before Phases 2–4 | [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §5, [ADR-007](decisions/ADR-007-GRAPHQL-CLIENT.md) §5 |
| **R-23** *(new; revised 2.1, 2.2)* | A proposed runtime is not yet supported by every library or tool. *Revision 2.2:* the release facts and Psycopg compatibility are verified; the risk now covers the remaining libraries (SQLAlchemy, Strawberry, Pydantic, FastAPI, Celery/Redis transport, Alembic, Mypy, Ruff, uv, Nuxt and ADR-002 tools). *2026-12-22:* smoke-checked at G1; the remaining risk is behaviour that a smoke test does not reach. | 🟡 | Exact pins and full checks in Phase 1; amend ADR-001 §2.1 if any check fails; UUIDv4 fallback for IDs | [ADR-001](decisions/ADR-001-TECHNOLOGY-SELECTION.md) §2.1, [ADR-006](decisions/ADR-006-PRIMARY-KEYS.md) |
| **R-24** *(2.1)* | RLS relies on an application-set context, so arbitrary SQL executed as `nexus_app` (injection, process compromise, leaked credentials) can read any tenant. RLS guards only against accidental omissions. | 🟠 | Accepted limitation, documented. Parameterized SQL only (static check), least-privilege grants, credential protection; stronger designs kept as options | [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.3.1 |
| **R-25** *(2.1, revised 2.2)* | New privileged credentials: the relay role, the `nexus_mailer` role, the token-derivation keys and the email-provider credentials | 🟡 | Separate processes and credentials; keys and provider credentials held only by the email-delivery worker, which has no table access; versioned keys with rotation, retirement and compromise procedures; short token lifetimes | [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.1–§2.8.3 |
| **R-26** *(2.2)* | Redis 8 licence obligations for commercial use are not yet determined (tri-licensed RSALv2 / SSPLv1 / AGPLv3) | 🟠 | Licensing gate G8 with legal review before any commercial deployment; no legal conclusion is drawn in the documents | [ADR-001](decisions/ADR-001-TECHNOLOGY-SELECTION.md) §2.2 |
| **R-27** *(2.2, revised 2.3)* | The mail `SECURITY DEFINER` functions are a second privileged database surface | 🟡 | Eight mandatory controls (fixed `search_path`, `PUBLIC` revoked, grant only to `nexus_mailer`, allow-listed returns, eligibility and lease checks, no enumeration, no tenant-table grants to the mailer, exhaustive owner privileges); security review; catalog tests | [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.3 |
| **R-28** *(2.4)* | A paused, stale mail worker can still complete an email send after losing its lease (fencing covers database writes only) | 🟢 | Deterministic token makes it at most a duplicate with the identical link; send-deadline rule; provider idempotency key | [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.4.4 |
| **R-29** *(2.5)* | Two properties of email delivery cannot be enforced by the database: that a stored hash matches the emailed token, and that a reported provider success is genuine | 🟢 | Explicit trust boundary on the email-delivery worker; send-authorized generations only; rendered-body self-check; recommended provider reconciliation (`OQ-08`) | [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.5.2–§2.8.5.3 |
| **R-30** *(2.5)* | Some email clients or link-rewriting gateways may drop URL fragments, breaking links | 🟡 | Verified in Phase 2; specified fallback (query string with mandatory redaction and `no-referrer`) | [ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md) §2.9 |
| **R-31** *(2.6)* | Trigger-based guards can be bypassed by `session_replication_role`, owner-role membership, predefined roles, `TRUNCATE`, or a future unreviewed `SECURITY DEFINER` function | 🟡 | `ENABLE ALWAYS`, trigger ordering, no `TRUNCATE`/`TRIGGER` grants, catalog and privilege tests, `prosecdef` allow-list | [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.6.2 |
| **R-32** *(2.6)* | The documented concurrency requirements are not yet demonstrated at runtime | 🟡 | Interleaving tests and the G2 prototype; configuration tests for isolation level and timeouts | [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.6.4 |
| **R-33** *(2.7)* | `nexus_app` can read every user's email (no RLS on `users`); a resolver bug could disclose users across tenants | 🟡 | Membership checks in resolvers; tenant-isolation tests; candidate RLS refinement `OQ-33` | [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.8.3 |

## 9. Decision Index

| ADR | Topic | Status |
|---|---|---|
| [ADR-001](decisions/ADR-001-TECHNOLOGY-SELECTION.md) | Technology selection | **Accepted** (2026-12-19) for its §10.1 scope |
| [ADR-002](decisions/ADR-002-FRONTEND-QUALITY-TOOLING.md) | Frontend quality tooling | **Accepted** (2026-12-19) for its §6.1 scope |
| [ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md) | Authentication, sessions, same-origin deployment | **Accepted** (2026-12-17) for its §6 scope; §2.9 Proposed |
| [ADR-004](decisions/ADR-004-TENANT-RESOLUTION.md) | Tenant resolution | **Accepted** (2026-12-19) for its §7.5 scope; of the four §7.2 items, two decided 2026-12-25, one **Open** for Phase 3, and user disabling not part of Phase 2 |
| [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) | RLS, DB sessions, transactions, outbox | **Accepted** (2026-12-22) for §2.1–§2.4, §2.6–§2.8, excluding `auth_consume_token` (adoption and contract decided 2026-12-25); scope clarified 2026-12-24; §2.5 and the §2.7 mechanism **Open**; A5-1 to A5-5 **Closed** as design decisions (2026-12-24 and 2026-12-25) |
| [ADR-006](decisions/ADR-006-PRIMARY-KEYS.md) | Primary keys | **Accepted within the verified scope of §2.2** (project owner, 2026-12-25), also for `tenants.id`; fallback conditions in force. UUIDv7 selected by the project owner 2026-12-19; toolchain smoke-checked 2026-12-22 |
| [ADR-007](decisions/ADR-007-GRAPHQL-CLIENT.md) | GraphQL client, codegen, trusted documents | Proposed — **conditional** on a prototype |
| [ADR-008](decisions/ADR-008-OBJECT-STORAGE.md) | Object storage | **Deferred** (gate: before attachment/export work, no later than Phase 6) |
| [ADR-009](decisions/ADR-009-RICH-TEXT-FORMAT.md) | Rich-text format | **Deferred** (gate: before Phase 5) |
