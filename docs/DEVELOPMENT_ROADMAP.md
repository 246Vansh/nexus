# Nexus — Development Roadmap

| | |
|---|---|
| **Status** | Draft — pending review |
| **Last updated** | 2026-12-19 (G2 **PASSED** by project-owner decision, §1.1; G1/G2 sequencing deviation accepted by the project owner, §1.1; ADR-001 §2.1 runtime versions accepted by the project owner — Python 3.14.11, Node.js 26 LTS, PostgreSQL 18.x (minimum 18.7), Redis 8.2.x, §1.1; Psycopg 3 accepted by the project owner as the single PostgreSQL driver, minimum 3.2.10, §1.1; `pydantic-settings` approved by the project owner as an additional dependency for configuration and settings validation, §1.1; ADR-001 accepted by the project owner within its §10.1 scope, §1.1; ADR-002 accepted by the project owner within its §6.1 scope, §1.1 — G1 NOT PASSED; Phase 1 not authorized); before that 2026-12-16 (conditions from the G2 prototype); before that 2026-12-12 (revision 2.7; G2 amended for the prototype plan — see [REVISION_SUMMARY](REVISION_SUMMARY.md)) |
| **Related** | [PROJECT_REQUIREMENTS](PROJECT_REQUIREMENTS.md) (open questions `OQ-xx` that gate each phase), [ADR-002](decisions/ADR-002-FRONTEND-QUALITY-TOOLING.md) to [ADR-009](decisions/ADR-009-RICH-TEXT-FORMAT.md), [TESTING](TESTING.md) |

The roadmap is organized into **phases with exit criteria**, not dates. Durations depend on team size, which has not been stated. A phase may start only when its **blocking** open questions are resolved and its **architecture gates** (§1) are passed. Each resolution is recorded in an ADR.

```mermaid
flowchart LR
    P0[Phase 0<br/>Documentation &<br/>decisions] --> G1{{G1}}
    G1 --> P1[Phase 1<br/>Repository &<br/>tooling foundation]
    P1 --> G2{{G2}}
    G2 --> P2[Phase 2<br/>Identity, tenancy,<br/>isolation & worker core]
    P2 --> G3{{G3}}
    G3 --> P3[Phase 3<br/>GraphQL<br/>foundation]
    P3 --> G4{{G4}}
    G4 --> P4[Phase 4<br/>Frontend shell]
    P3 --> G5{{G5}}
    P4 --> G5
    G5 --> P5[Phase 5<br/>Project management<br/>MVP]
    P5 --> P6[Phase 6<br/>Notifications &<br/>deferred features]
    P6 --> P7[Phase 7<br/>Hardening &<br/>observability]
    P7 --> G7{{G7}}
    G7 --> G8{{G8}}
    G8 --> P8[Phase 8<br/>Production<br/>readiness & beta]
```

---

## 1. Architecture Gates (new in revision 2)

A gate is a decision or a throw-away prototype with **pass criteria**. Prototype code is discarded and never merged. Results are recorded as ADR acceptances or amendments.

| Gate | Before | Requires | Pass criteria |
|---|---|---|---|
| **G1 — Decisions and toolchain** | Phase 1 (decision part); end of Phase 1 setup (verification part) | ADR-001 (including the §2.1 runtime versions proposed in revision 2.1; *those runtime versions accepted by the project owner 2026-12-19, §1.1*) and ADR-002 accepted | **Decision part:** the proposed runtimes (Python 3.14.11, Node.js 26 LTS, PostgreSQL 18.x, Redis 8.2.x) are accepted or amended. *Met 2026-12-19 (§1.1): accepted by the project owner as Python 3.14.11, Node.js 26 LTS, PostgreSQL 18.x with a minimum of 18.7, Redis 8.2.x. ADR-001 accepted by the project owner 2026-12-19 within its §10.1 scope (§1.1); ADR-002 accepted by the project owner 2026-12-19 within its §6.1 scope (§1.1). The decision part is met; G1 is NOT PASSED until the verification part is complete.* *Revision 2.2: release facts already verified with official sources ([ADR-001](decisions/ADR-001-TECHNOLOGY-SELECTION.md) §2.1): Python 3.14.11 exists, Node.js 26 is Active LTS, PostgreSQL 18.7 exists, Redis 8.2 is an extended-support release (EOL 2030-09-01), Psycopg 3 supports Python 3.14 and PostgreSQL 18.* **Verification part — exit criteria**, done while the repository foundation is created: (a) every other selected library and tool supports these versions (SQLAlchemy, Strawberry, Pydantic, `pydantic-settings`, FastAPI, Celery and its Redis transport on Redis 8.2, Alembic, Mypy, Ruff, uv; Nuxt and the ADR-002 tools on Node.js 26); (b) the exact container patch tags exist and are pinned, PostgreSQL ≥ 18.7, Psycopg ≥ 3.2.10. The Redis **licence** is handled by gate G8, not G1. The project owner selected **UUIDv7** on 2026-12-19 under ADR-006 §2.2. Python 3.14.11 and PostgreSQL 18.7 UUIDv7 capabilities are verified; compatibility of the rest of the selected toolchain with Python 3.14.11 remains open at G1. The UUIDv4 fallback remains conditional on §2.2. |
| **G2 — Data-layer prototype** *(amended 2026-12-12)* — **PASSED 2026-12-19** (§1.1) | Phase 2 | **To run the prototype:** the G1 decision part only *(not met when the prototype ran; accepted as a deviation by the project owner, 2026-12-19, §1.1)*. **ADR-005 stays Proposed while the prototype runs**: the prototype produces the evidence for its acceptance. **To pass G2:** ADR-003 accepted for its established decisions (excluding the proposed §2.9); ADR-004 accepted if its review criteria are met; `OQ-13`, `OQ-19` (initial scope), `OQ-23` and `OQ-25` answered (all by the project owner, 2026-12-19); the database security prototype and the Celery companion item complete ([plan](superpowers/plans/2026-12-12-g2-security-prototype.md)); an independent SQL security review completed. **After G2:** ADR-005 (§2.1–§2.4, §2.6–§2.8) acceptance is a separate decision by the project owner, based on the reviewed SQL and the results, never on passing tests alone. It is taken before Phase 2 implements the ADR-005 mechanisms. | A prototype with the real roles (`nexus_app`, `nexus_migrator`, `nexus_invitation_lookup`) shows: the `after_begin` hook applies context on every transaction, including after a commit and a `pool_pre_ping` reconnect, through `AsyncSession`; `NULLIF` policies return zero rows with no error on reused connections; `member_self_read` and the invitation lookup work as specified; a forked Celery worker creates its own engine, inherits no live engine or pool, disposes its engine at shutdown, and initializes tenant context per task (separate companion item). *G2's PostgreSQL concurrency tests do **not** resolve SQLAlchemy `AsyncSession` concurrency under concurrent Strawberry resolvers and DataLoaders; that remains `OQ-22`, gate G3.* (ADR-005 §5, risks 2.) |
| **G3 — Session-concurrency prototype** | Phase 3 | G2 passed | ADR-005 §2.5.4 criteria met. An ADR-005 amendment selects the strategy and closes `OQ-22`. The chosen transaction-owner mechanism is proven to follow the lifecycle execute → serialize in memory → commit/rollback → send, including forced serialization and commit failures (ADR-005 §2.5.4 item 7, §5 risk 3). |
| **G4 — GraphQL client prototype** | Phase 4 | `OQ-04` (rendering mode) confirmed; G3 passed | ADR-007 §2.5 criteria met; ADR-007 accepted or amended. `OQ-24` (headless UI library) answered. |
| **G5 — Product and content** | Phase 5 | `OQ-01` (MVP scope) agreed | [ADR-009](decisions/ADR-009-RICH-TEXT-FORMAT.md) (rich text) completed and accepted |
| **G6 — Object storage** | Any attachment or export work; no later than Phase 6 | `OQ-07` answered | [ADR-008](decisions/ADR-008-OBJECT-STORAGE.md) completed and accepted |
| **G7 — Enterprise identity** | Public beta, or the first customer requirement for SSO/MFA (whichever comes first) | — | SSO/MFA ADR accepted (or an explicit, recorded decision to launch without it) |
| **G8 — Redis licensing** *(2.2)* | **Any commercial deployment** that uses Redis (private beta, or earlier if offered to paying customers) | `OQ-27`; qualified legal review | A recorded decision per [ADR-001](decisions/ADR-001-TECHNOLOGY-SELECTION.md) §2.2: the Redis 8 licence relied on (RSALv2, SSPLv1 or AGPLv3), or a managed service, or an ADR replacing Redis. The documents draw no legal conclusion. |

### 1.1 Gate decisions

This section is the authoritative project-level record of gate decisions. Where another document states a gate's status differently, this section applies.

#### G1 — Decisions and toolchain: **NOT PASSED** — runtime versions and Psycopg 3 driver accepted, `pydantic-settings` approved, ADR-001 accepted within its §10.1 scope (2026-12-19)

*Formal decision of the project owner, 2026-12-19.* The runtime versions proposed in [ADR-001](decisions/ADR-001-TECHNOLOGY-SELECTION.md) §2.1 are **Accepted**:

| Runtime | Accepted version |
|---|---|
| Python | 3.14.11 |
| Node.js | 26 LTS |
| PostgreSQL | 18.x, minimum 18.7 |
| Redis | 8.2.x |

This decision accepts these four runtime selections only. **G1 is not passed.** It did not by itself accept ADR-001 as a whole or ADR-002 (each accepted separately, below), and it does not authorize Phase 1.

**PostgreSQL driver** *(formal decision of the project owner, 2026-12-19)*. **Psycopg 3** is **Accepted** as the single PostgreSQL driver for async API and sync Celery code, with a minimum version of **3.2.10** ([ADR-001](decisions/ADR-001-TECHNOLOGY-SELECTION.md) §2.1, §6.2). This accepts the driver choice and its minimum version only. It does not accept the ADR-005 engine, session, transaction or concurrency design (ADR-005 stays Proposed), does not accept ADR-001 as a whole, and does not pass G1. Its compatibility verification and exact pin stay open in Phase 1 (verification part (b) below).

**`pydantic-settings`** *(formal decision of the project owner, 2026-12-19)*. `pydantic-settings` is **approved** as an additional dependency (working rule 3) for application configuration and settings validation ([ADR-001](decisions/ADR-001-TECHNOLOGY-SELECTION.md) §5.4, §11). This approves the dependency only. It does not accept ADR-001 as a whole and does not pass G1. Its exact version is pinned in Phase 1, and its Python 3.14.11 compatibility stays open as part of verification part (a) below.

**ADR-001 acceptance** *(formal decision of the project owner, 2026-12-19)*. [ADR-001](decisions/ADR-001-TECHNOLOGY-SELECTION.md) is **Accepted strictly within the scope of its §10.1**: the items in §10.1 point 1 (§2 technology selections; §2.1 runtime versions, pinning rule, PostgreSQL minimum 18.7, Psycopg minimum 3.2.10 and the amend-on-failure rule; §5.4 Pydantic v2, the Strawberry/Pydantic layering principle only, and `pydantic-settings`; §6.2 SQLAlchemy 2.0 and Psycopg 3 as the single driver) are Accepted. The §10.1 point 3 exclusions stay with their own ADRs, gates and open questions, including ADR-005 (Proposed), `OQ-04`/G4, `OQ-22`/G3, `OQ-27`/G8 (Redis licence), `OQ-09`, `OQ-24`, ADR-007, ADR-008/G6, ADR-002 and ADR-006. The §10.1 point 2 items (every ADR-001 §2.1 compatibility check, the exact pins and the ADR-006 outcome) remain open for Phase 1. Any version amendment under the amend-on-failure rule requires the project owner's approval, recorded in ADR-001 §2.1. **G1 is not passed:** at this decision, ADR-002 acceptance (since accepted, below) and the Phase 1 verification part remained outstanding, and Phase 1 is not authorized by this decision.

**ADR-002 acceptance** *(formal decision of the project owner, 2026-12-19)*. [ADR-002](decisions/ADR-002-FRONTEND-QUALITY-TOOLING.md) is **Accepted strictly within the scope of its §6.1**: the items in §6.1 point 1 (§2 tool selections — `@nuxt/eslint`, Prettier as the sole formatter, Nuxt type checking with `vue-tsc`, `strict: true` and `noUncheckedIndexedAccess: true`, Vitest with `@nuxt/test-utils` and `@vue/test-utils`, `@axe-core/playwright`; §2.1 mandatory lint intents and their governance; §2.2 the five ordered pull-request gates; §2.3 approved and conditional dependencies) are Accepted (ADR-002 §6.4). The §6.1 point 2 exclusions stay with their own ADRs, gates, open questions and phases, including Playwright selection (ADR-001 §2), `OQ-05`/ADR-007/G4, ADR-009, `OQ-24`/G4, `OQ-04`/G4, the CI platform (Open), Phase 4 and Phase 7 coverage, and `eslint-config-prettier` or any other unlisted dependency. The ADR-002 §6.2 verification items remain **Open** for Phase 1. **G1 is not passed:** the Phase 1 verification part remains outstanding, and Phase 1 is not authorized by this decision.

| G1 requirement | State |
|---|---|
| Decision part: runtime versions accepted or amended | **Met** — accepted by the project owner, 2026-12-19 (above) |
| ADR-001 PostgreSQL driver (Psycopg 3, minimum 3.2.10) | **Accepted** by the project owner, 2026-12-19 (above) |
| ADR-001 additional dependency `pydantic-settings` | **Approved** by the project owner, 2026-12-19 (above) |
| Decision part: ADR-001 accepted | **Met** — Accepted by the project owner, 2026-12-19, strictly within ADR-001 §10.1 scope and exclusions (above) |
| Decision part: ADR-002 accepted | **Met** — Accepted by the project owner, 2026-12-19, strictly within ADR-002 §6.1 scope and exclusions (above); ADR-002 §6.2 verification items remain Open |
| Verification part (a): toolchain compatibility with these versions (including `pydantic-settings` on Python 3.14.11) | **Open** — Phase 1 (G1 row of §1) |
| Verification part (b): exact container patch tags exist and are pinned, PostgreSQL ≥ 18.7, Psycopg ≥ 3.2.10 | **Open** — Phase 1 |
| ADR-006 UUIDv7 selection | **Owner decision made (2026-12-19)** — UUIDv7 selected subject to ADR-006 §2.2; Python and PostgreSQL UUIDv7 capability checks passed; full selected-toolchain compatibility remains open at G1 |

**Preserved:** every Phase 1 compatibility and verification requirement (G1 row of §1; Phase 1 "G1 verification" and exit criteria), including the ADR-002 §6.2 verification items, the `httpx` approval check and the reassessment of G2 evidence against these versions required by the G1/G2 sequencing deviation (below). If any compatibility check fails, the affected version is changed by amending ADR-001 §2.1; each such change requires the project owner's approval, recorded in ADR-001 §2.1 (ADR-001 §10). The Redis licence stays with gate G8 (`OQ-27`). The Celery Redis transport was verified in the isolated G1 scratchpad using Celery 5.7.0 and Redis 8.2.3; a worker task round-trip succeeded and evidence is preserved outside the repository. Production toolchain compatibility with Python 3.14.11 (OQ-21) remains open.

#### G2 — Data-layer prototype: **PASSED** (2026-12-19)

*Formal decision of the project owner, 2026-12-19.* This passes gate G2 only. It does not start Phase 2, accept ADR-005 or pass any other gate. G1 is not passed by this decision: ADR-001 and ADR-002 acceptance remained open at this decision (both since accepted, G1 record above; G1 remains NOT PASSED).

**G1/G2 sequencing deviation** *(accepted by the project owner, 2026-12-19)*. The G2 prototype was executed before the G1 decision part was satisfied, contrary to the "To run the prototype" condition in the G2 row of §1. The project owner explicitly accepts this deviation. This waiver does not accept ADR-001 or ADR-002, pass G1, or authorize Phase 1. G2 remains PASSED based on its separately defined acceptance criteria. Its evidence was produced against the prototype environment. Before relying on that evidence for the Phase 1/Phase 2 architecture, compatibility with the G1-approved runtime and infrastructure versions must be assessed. If relevant G1 decisions change those assumptions, affected G2 evidence must be reassessed.

| G2 requirement | State at the decision |
|---|---|
| ADR-003, established decisions | **Accepted** by the project owner 2026-12-17, within the scope of its §6: §2.1–§2.8, except the items marked Open there |
| ADR-004 | **Accepted** by the project owner 2026-12-19, within the scope of its §7.5: §2.1–§2.4 as submitted in §7.1 |
| `OQ-13`, `OQ-19` (initial scope), `OQ-23`, `OQ-25` | **Answered** by the project owner, 2026-12-19 ([PROJECT_REQUIREMENTS](PROJECT_REQUIREMENTS.md) §6) |
| Database security prototype and Celery companion item | **Complete**; prototype accepted by the project owner 2026-12-17 (prototype EVIDENCE §15) |
| Independent SQL security review | **Completed** (prototype EVIDENCE §11.1, §14.8) |

**Preserved — not closed or changed by this decision:**

- **ADR-005 remains Proposed**, including `auth_consume_token`. Its acceptance (§2.1–§2.4, §2.6–§2.8) is a separate project-owner decision, based on the reviewed SQL and the results, taken before Phase 2 implements the ADR-005 mechanisms; A5-1 to A5-5 (prototype EVIDENCE §14.5) are settled first. ADR-005 §2.5 stays Open (`OQ-22`, gate G3).
- **ADR-003 exceptions:** §2.9 and §2.9.1 (email-link token transport, `OQ-31`) stay **Proposed**; every item marked Open in §2.1–§2.8 or §5 stays Open, including `OQ-26` (session timeouts and `SameSite`, with a security review, before Phase 2 session implementation); SSO, SAML, SCIM and MFA stay **Deferred**.
- **ADR-004 exceptions:** the four gated exceptions in §7.2 stay **Open**, each decided by its stated gate; membership caching and SSO/MFA policy enforcement stay **Deferred**; the Group B criteria (§7.4) are not marked met; the dependency on ADR-005 §2.2, §2.3, §2.7 and §2.8.8.4 stands.
- **Prototype conditions and dispositions:** P2-1 to P2-12 (Phase 2, below) and A5-1 to A5-5 stay in force; the Low-finding dispositions (prototype EVIDENCE §14.4), the criterion 11 deviation and the accepted process deviation stand as documented (EVIDENCE §15.1).
- **Open questions:** `OQ-08` (email provider; blocks production sign-up), `OQ-09` (hosting; Argon2id parameter values), `OQ-22` (G3), `OQ-26`, `OQ-30` (before Phase 2 exit), `OQ-31`, `OQ-33`, `OQ-34` and all others stay at their documented gates.
- **Verification update:** the Celery Redis transport was verified in the isolated G1 scratchpad using Celery 5.7.0 and Redis 8.2.3; a worker task round-trip succeeded, with evidence preserved outside the repository. Production toolchain compatibility with Python 3.14.11 (`OQ-21`) remains open at G1.
- **Phase 2 is not started** by this decision.

---

## Phase 0 — Documentation and Decisions *(current)*

**Goal:** an agreed, reviewable foundation before any code is written.

- [x] Initial documentation set.
- [x] Architecture review and revision 2 of the documentation (this revision).
- [x] Review and accept ADR-001 and ADR-002 (→ G1 decision part). *Project-owner decisions of 2026-12-19 (§1.1): ADR-001 §2.1 runtime versions accepted; Psycopg 3 accepted as the single PostgreSQL driver, minimum 3.2.10 (ADR-001 §2.1, §6.2); `pydantic-settings` approved as an additional dependency (ADR-001 §5.4); ADR-001 accepted within its §10.1 scope; ADR-002 accepted within its §6.1 scope (ADR-002 §6.4). ADR-002 §6.2 verification items remain Open. G1 NOT PASSED (verification part outstanding); Phase 1 not authorized.*
- [x] Propose runtime versions for `OQ-21`: Python 3.14.11, Node.js 26 LTS, PostgreSQL 18.x, Redis 8.2.x (revision 2.1, [ADR-001](decisions/ADR-001-TECHNOLOGY-SELECTION.md) §2.1).
- [x] Evaluate the ADR-006 condition against them: UUIDv7 is the provisional outcome (revision 2.1).
- [x] Verify the runtime release facts and Psycopg compatibility against official sources (revision 2.2, ADR-001 §2.1).
- [x] Accept the runtime versions (→ G1 decision part). *Accepted by the project owner 2026-12-19: Python 3.14.11, Node.js 26 LTS, PostgreSQL 18.x (minimum 18.7), Redis 8.2.x ([ADR-001](decisions/ADR-001-TECHNOLOGY-SELECTION.md) §2.1; §1.1). G1 not passed.*
- [ ] Confirm the remaining toolchain compatibility with the accepted runtime versions (→ G1 verification part, done in Phase 1).
- [ ] Start the Redis licence review early enough to pass G8 before any commercial deployment (`OQ-27`).
- [x] Review and accept ADR-003 (established decisions, excluding proposed §2.9) and ADR-004 (→ G2). *ADR-003 accepted by the project owner 2026-12-17 (its §6); ADR-004 accepted 2026-12-19 for its established decisions (its §7.5), with the four §7.2 gated exceptions still Open. Neither acceptance passes G2; ADR-005 remains Proposed.*
- [ ] Run the G2 database security prototype and the Celery companion item while ADR-005 is Proposed; then decide on ADR-005 acceptance from the reviewed SQL and the results (→ after G2). Open points to settle first: A5-1 to A5-5 in the prototype's EVIDENCE §14.5. *Prototype and companion item accepted 2026-12-17; G2 passed 2026-12-19 (§1.1). The ADR-005 decision is still open; ADR-005 remains Proposed.*
- [x] Answer the G2 open questions (→ G2). *Answered by the project owner, 2026-12-19: `OQ-13`, `OQ-19` (initial scope), `OQ-23` (`argon2-cffi`; HIBP k-anonymity check, fail closed) and `OQ-25` (Mailpit, development and CI only).*
- [ ] Agree the MVP scope (`OQ-01`) before Phase 5 (→ G5).

**Exit criteria:** G1 passed; all required Phase 0 documents reviewed and approved within their defined scopes; ADR-001 §10.1 and ADR-002 §6.1 owner-accepted scopes formally recorded. Their exclusions and outstanding verification items remain open until separately resolved.

## Phase 1 — Repository and Tooling Foundation

**Gate:** G1.

**Goal:** an empty but production-shaped repository where every quality gate runs, with no business features.

- Monorepo layout: `backend/`, `frontend/`, `docs/`, `infra/`.
- Python project managed by uv; Ruff and Mypy (strict) configured; Pytest with the AnyIO plugin.
- Nuxt project managed by pnpm (SPA mode, as proposed); TypeScript `strict: true` and `noUncheckedIndexedAccess: true`; Tailwind; Pinia; **@nuxt/eslint, Prettier (sole formatter), Nuxt type checking (`vue-tsc`), Vitest with `@nuxt/test-utils` and `@vue/test-utils`, Playwright with `@axe-core/playwright`** — only the dependencies approved in [ADR-002](decisions/ADR-002-FRONTEND-QUALITY-TOOLING.md) §2.3, within the scope accepted by the project owner under ADR-002 §6.1; exclusions and outstanding verification items remain subject to their existing approvals.
- **Pin runtimes exactly:** Python 3.14.11, Node.js 26 LTS, PostgreSQL 18.x (minimum 18.7, never below) and Redis 8.2.x (the runtime versions accepted by the project owner 2026-12-19, §1.1), each container image pinned to an **exact patch tag** (never `latest` or a bare major tag). The same tags are used locally, in CI and later in production. Pinning by image digest as well is **Open**.
- Docker Compose: PostgreSQL, Redis, API, worker, beat, frontend (all on the pinned tags), and a **same-origin local setup** (reverse proxy or Nuxt dev proxy serving `/`, `/auth/*`, `/graphql` on one origin). Health checks.
- A minimal FastAPI app exposing `/health/live` and `/health/ready`, and a minimal Strawberry schema (`ping`) to prove the wiring.
- Alembic initialized with an empty baseline. **No domain tables.**
- **CSP compatibility check** of the built SPA ([SECURITY](SECURITY.md) §4.2).
- **G1 verification:** confirm the remaining toolchain support for Python 3.14.11, Node.js 26 and Redis 8.2 (G1 exit criteria; release facts already verified in revision 2.2); record the final ADR-006 outcome; confirm whether `httpx` needs approval ([TESTING](TESTING.md) §14).
  - [ ] Reassess the G2 database security prototype and Celery companion item evidence against the G1-approved runtime and infrastructure versions before relying on it for the Phase 1/Phase 2 architecture; reassess affected evidence if G1 decisions change the prototype's assumptions (G1/G2 sequencing deviation, §1.1).
- CI pipeline: lint, format check, type check (Python and frontend), unit tests, frontend Playwright with axe (the five ADR-002 §2.2 pull-request gates run before merge), build images. The CI platform is **Open**.
- `README` and developer onboarding guide (including why ad-hoc SQL sees no rows without `app.tenant_id`).

**Exit criteria:** `docker compose up` gives a healthy stack on one origin, with every image on an exact patch tag; G1 verification recorded (toolchain compatibility, ADR-006 outcome); CI is green on an empty project with all five ADR-002 pull-request gates (Prettier → ESLint → type check → Vitest → Playwright with axe; ADR-002 §2.2) configured and operational, every failure blocking the merge; the CSP check passes or its required hashes are documented.

## Phase 2 — Identity, Tenancy, Isolation and Worker Core

**Gate:** G2 — **passed 2026-12-19** by project-owner decision (§1.1); Phase 2 has not started. ADR-005 acceptance is still required before Phase 2 implements the ADR-005 mechanisms. **Blocked by (G2 open questions):** none remain. *This refers only to the open questions gating G2. Separate dependencies still apply within this phase: `OQ-26` blocks session implementation, `OQ-09` governs the Argon2id parameter values, and `OQ-08` blocks production sign-up and email (see below).* *`OQ-25` answered by the project owner, 2026-12-19: Mailpit as the development and CI mail sink ([TESTING](TESTING.md) §14); the production provider stays `OQ-08`.* *`OQ-23` answered by the project owner, 2026-12-19 ([SECURITY](SECURITY.md) §3); Argon2id parameter values are still tuned against the production hardware (`OQ-09`).* *`OQ-19` (initial scope) answered by the project owner, 2026-12-19; the full audit-log functionality for that scope ([SECURITY](SECURITY.md) §9) is built in this phase.* **Session implementation is also blocked by** `OQ-26` (timeouts and `SameSite`, with a security review).

- Tables: `tenants`, `users`, `user_credentials`, `sessions`, `auth_tokens`, `tenant_memberships`, `invitations`, `audit_events`, `outbox_events`.
- Database roles and grants (`nexus_app`, `nexus_migrator`, `nexus_invitation_lookup`, `nexus_outbox_relay`, `nexus_mailer`, `nexus_mail_prepare_owner`, `nexus_mail_token_owner`, `nexus_mail_complete_owner`, and `nexus_token_consume_owner` if `auth_consume_token` is adopted), with the outbox least-privilege policies, the mail functions and the [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.8.4 privilege matrix; RLS with `NULLIF`-safe policies and `FORCE`; `member_self_read`; the secured invitation lookup function ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md)).
- Engines and sessions: API engine in lifespan; `after_begin` context hook; lazy connection; timeouts per role; connection budget documented.
- Tenant resolution with `X-Nexus-Tenant` UUID and per-request membership verification ([ADR-004](decisions/ADR-004-TENANT-RESOLUTION.md)); ORM tenant filter.
- Authentication through REST `/auth/*`: register, verify email, login, logout, logout-all, password reset; Argon2id; PostgreSQL sessions; `__Host-` cookie; CSRF middleware ([ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md)).
- Transaction ownership for REST handlers and jobs ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.7).
- **Moved from Phase 6 (Proposed):** Celery foundation — worker engine created after fork, `TenantTask`/`PlatformTask`, **transactional outbox and relay**, and the **email-delivery worker** (`nexus_mailer` role, mail `SECURITY DEFINER` functions, token keys) sending verification, reset and invitation emails to the development mail sink (Mailpit, `OQ-25`; SMTP with STARTTLS required) ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.2–§2.8.3). Relay and email-delivery worker are **two separate processes** (`OQ-28`, agreed in revision 2.3). `OQ-30` (token lifetimes, delivery window, rotation cadence) decided here.
- **Conditions from the G2 prototype** (2026-12-16; IDs from the prototype's EVIDENCE §14.5):
  - **P2-1:** compare the list of objects, privileges, owners, `SECURITY DEFINER` flags, role attributes, RLS flags, policies and triggers with the specification inside the migration transaction, **before commit**, and roll back on any difference; any tool that transfers ownership has an equivalent of the prototype's SEC-L4 gate; decide whether that gate's default-privilege rule applies to roles that cannot create a schema, and whether to refuse indexes and statistics that depend on user-defined functions.
  - **P2-2:** tests that plant hostile objects never run against a shared database.
  - **P2-3:** before the mailer is deployed: `track_functions = 'pl'` with its call-count monitoring and alert ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.3, control 6); an alert on a purpose mismatch; a length limit on the worker ID; the message ID rule checked against the chosen provider.
  - **P2-4:** the operator cancellation runs as a role that is not a superuser.
  - **P2-5:** invitation acceptance is tested end to end, with two callers at once; it checks `token_expires_at` and repeats every check; the client gets one uniform response.
  - **P2-6:** timeouts for `nexus_app`; role settings checked at application start; default rights such as large objects reviewed; the reserved-slug list enforced, which the database does not do.
  - **P2-7:** the new test suite covers the gaps that the prototype's reviews found: context carry-over of `app.user_id`, failed transactions and savepoints; `pg_parameter_acl`; supersession and resend during each mail and consumption call; lock order of `mail_mark_sent` and `auth_consume_token`; every purpose; both sides of each limit; an event and its token record always committed together; deletion of a session past its absolute limit only; writes through `member_self_read`; the table owner under RLS with rows present; an absent context set to an empty string; no override of the role by connection arguments; redelivery of a completed event after its lease ended; a contended claim under REPEATABLE READ; a resend that does not renew its expiry; expiry tests that first prove the record is still valid; a check that every new column of a guarded table has a guard decision; inserts without a tenant context, and concurrent requests of two tenants on a small pool; context after a worker task that fails; the invitation lookup with several hashes stored and inside another tenant's context.
  - **P2-8:** every `DELETE` grant on a tenant table states its reason in the migration.
  - **P2-9:** before password reset is public, an unknown reset hash must not read all of `auth_tokens`, with a query plan as proof.
  - **P2-10:** the relay's initial dispatch is tested with `FOR UPDATE SKIP LOCKED` and two relays.
  - **P2-11:** the `after_begin` hook is tested on a synchronous worker `Session`.
  - **P2-12:** each task has a fresh implementer and two reviewers, or that rule is changed in advance.
- Tenant RBAC (tenant level).
- **The isolation test harness is built here, before any domain feature exists**, running as `nexus_app`: catalog checks, RLS-without-ORM, connection-pool reuse, invitation lookup, job isolation ([TESTING](TESTING.md) §5).

**Exit criteria:**

1. The isolation suite is green and **runs as `nexus_app`** (the role-assertion fixture is active).
2. Pool-reuse tests pass on a single-connection pool, including commit-then-continue and reconnect.
3. Through the API and REST: a user can register, verify email (via the mail sink), sign in, create a tenant, invite a member who accepts, and switch tenants; sign-out and "log out everywhere" revoke sessions.
4. A deactivated membership is refused on the next request.
5. Outbox events are written in the business transaction and dispatched by the relay running as `nexus_outbox_relay`; `nexus_app` cannot read them; payloads contain no tokens.
6. Retrying an invitation, verification or reset email (including after a lost provider acknowledgement and across a key rotation) produces the same token and no extra valid token; HMAC test vectors pass; `nexus_mailer` has no table privileges; the eight mail-function controls are verified; simultaneous-consumption and compromised-key-invalidation integration tests pass; *(2.4)* the mail delivery protocol tests pass ([TESTING](TESTING.md) §10); *(2.5)* the delivery-protocol security-review tests pass, and email-client/gateway preservation of URL fragments is verified for `OQ-31` (or the fallback is adopted by amendment); *(2.6)* the role-versus-operation catalog and privilege tests pass, and the ADR-003 §2.9.1 verification report (real delivery path, using candidate-provider trial accounts from the `OQ-08` evaluation) is recorded ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.2–§2.8.3).
7. `EXPLAIN` confirms the RLS predicate uses tenant-leading indexes.

## Phase 3 — GraphQL Foundation

**Gate:** G3 (no resolver code before the concurrency strategy is chosen).

- Schema assembly by module, context builder, per-request DataLoader registry following the **chosen concurrency strategy**.
- **Transaction owner** (operation boundary) using the mechanism proven at G3, following execute → serialize in memory → commit/rollback → send; **rollback-only** for domain errors; one top-level mutation field per operation; no incremental delivery on transactional operations.
- **Visibility-aware DataLoaders**; `node(id:)` through the same loaders; loader cache updates after mutations.
- Error model (payload unions plus masked errors, `TENANT_NOT_FOUND`), permission classes.
- Complexity limits, nested-connection cap, field suggestions off, POST/JSON/custom-header enforcement, rate limiting.
- **Trusted-documents check** (server side; raw documents allowed only in development).
- Relay `Node`, global IDs, connection pagination helpers.
- Schema snapshot test; generated isolation and authorization matrices that fail on uncovered operations.

**Exit criteria:** Phase 2 platform operations exposed through GraphQL; transaction tests prove no committed writes with error payloads and no success after a failed commit; concurrency tests for the chosen strategy pass; operation and authorization matrices complete; query-count tests in place.

## Phase 4 — Frontend Shell

**Gate:** G4. **Blocked by:** `OQ-04` (rendering mode), `OQ-24` (headless UI library).

- Authentication pages (calling REST `/auth/*`), the tenant switcher, the application layout, route guards.
- GraphQL client per [ADR-007](decisions/ADR-007-GRAPHQL-CLIENT.md): one factory, typed operations, trusted-documents manifest.
- **Tenant switch creates a fresh GraphQL client and cache and resets every tenant-scoped Pinia store.**
- Session store; error handling.
- Vitest unit and component tests; Playwright: sign in, switch tenant (two tenants in two browser contexts), sign out; axe checks.

**Exit criteria:** Playwright and axe green; no tenant A data visible after switching to tenant B (including late responses); production build sends only trusted documents and the API rejects unknown hashes.

## Phase 5 — Project Management MVP

**Gate:** G5. **Blocked by:** `OQ-01` (agreed scope).

- Projects, project members, workflow statuses, labels.
- Tasks: create, edit, assign, sub-tasks, keys, ordering, optimistic locking.
- Rich text per [ADR-009](decisions/ADR-009-RICH-TEXT-FORMAT.md): structured documents, server-side schema validation, component rendering, plain-text derivation for search.
- List and board views, filters, search.
- Comments, watchers, activity history.
- An isolation and an authorization (including edge-visibility) case for every new operation — blocking CI gates.

**Exit criteria:** all MVP operations covered by the matrices; no `v-html` on user content; board moves work with optimistic updates and roll back on error.

## Phase 6 — Notifications and Deferred Features

**Blocked by:** `OQ-08` (production email provider).

- In-app notifications, notification fan-out to watchers, email notifications and digests (on the Phase 2 worker and outbox foundation).
- Maintenance jobs (expired invitations, sessions and dispatched outbox rows).
- Decision on real-time updates (`OQ-06`).
- Attachments and exports only after **G6** ([ADR-008](decisions/ADR-008-OBJECT-STORAGE.md)).

## Phase 7 — Hardening and Observability

**Blocked by:** `OQ-10` (NFR targets), `OQ-14` (observability stack).

- Load testing against the NFR targets; index tuning; noisy-neighbour checks.
- Measure the costs accepted in revision 2: session lookup per request, membership verification per request, RLS predicates at scale, outbox relay latency, the chosen session-concurrency strategy's latency.
- Logging, metrics, tracing, error tracking, alerting.
- Security review against [SECURITY](SECURITY.md); dependency and secret scanning; manual accessibility review.
- Backup and restore drill.

## Phase 8 — Production Readiness and Beta

**Gate:** G7. **Blocked by:** `OQ-09` (hosting target, including the same-origin reverse proxy), `OQ-11` (compliance).

- Production infrastructure with same-origin routing, deployment pipeline (API and trusted-documents manifest deployed together), migration runbook (including per-tenant data migrations).
- External penetration test focused on tenant escape, IDOR, CSRF and session handling.
- Incident response plan, on-call, status page (**Open**).
- Private beta with selected tenants.

---

## Cross-Phase Definition of Done (proposed)

A feature is done only when:

1. Its service-layer authorization and tenant scoping are implemented and tested, **including visibility through every DataLoader edge**.
2. A cross-tenant isolation case and an authorization case exist for each new GraphQL operation (the generated matrices fail otherwise).
3. Database tests ran as **`nexus_app`**.
4. Domain errors leave no committed writes (rollback-only), and no code outside a transaction owner commits.
5. Ruff, Mypy (strict), Prettier, ESLint, Nuxt type checking, Vitest, Playwright with axe and all backend tests pass in CI.
6. Schema changes are reviewed (SDL snapshot diff); migrations, RLS policies, grants and `SECURITY DEFINER` functions are reviewed by hand.
7. Documentation and ADRs are updated where behaviour or architecture changed.
