# Nexus Documentation — Revision Summary

## Revision 2.7 — Privileged function ownership and application grants (2026-12-12)

Documentation only. ADR-005 remains **Proposed** until the G2 prototype and SQL security review; ADR-003 §2.9 remains Proposed; `OQ-28` Agreed; `OQ-30` Open; no provider selected.

### Decisions and recommendations

- **`OQ-32` resolved:** three `NOLOGIN` owners, one per mail function (`nexus_mail_prepare_owner`, `nexus_mail_token_owner`, `nexus_mail_complete_owner`), with exact column grants, RLS policies, no `INSERT`/`DELETE`, and no runtime-role membership. The complete owner no longer reads token hashes.
- **Correction:** revision 2.3's RLS policies on `auth_tokens` were inert (global table without RLS) and are withdrawn; column grants govern.
- **Proposed:** `auth_consume_token(purpose, token_hash)` with owner `nexus_token_consume_owner`. Justified by correctness of consumption rules, **not** by protection against a compromised `nexus_app`.
- **Identity tables:** column-level `UPDATE` restrictions and no `DELETE`; RLS on `users`/`tenants` recommended but **Open** (`OQ-33`).
- **Final privilege matrix:** every role, attribute, membership, ownership and privilege made explicit (ADR-005 §2.8.8.4).

### Changes

| Document | Sections amended |
|---|---|
| [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) | Header; §2.1 roles table; §2.8.1 owner row; §2.8.2 f) note; §2.8.3, §2.8.5, §2.8.6 mapping notes; **§2.8.8 (new)**; §5 risks 26–28 |
| [DATABASE_DESIGN](DATABASE_DESIGN.md) | Header; §4.5; §4.7 identity-table grant summary; §4.8; §4.9 |
| [SECURITY](SECURITY.md) | Header; §4.8 |
| [TESTING](TESTING.md) | Header; §5.5 role names and seven new rows; §10 token-verification tests and role names |
| [PROJECT_REQUIREMENTS](PROJECT_REQUIREMENTS.md) | Header; OQ-32 resolved; **OQ-33, OQ-34, R-33 (new)** |
| [SYSTEM_ARCHITECTURE](SYSTEM_ARCHITECTURE.md) | Header; §8 Roles row |
| [DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md) | Header; Phase 2 roles bullet |

## Revision 2.6 — Database security boundary review (2026-12-12)

Documentation only. ADR-003 and ADR-005 remain **Proposed**; ADR-003 §2.9 remains Proposed pending real delivery-path testing. `OQ-28` Agreed; `OQ-30` Open; two-process architecture unchanged. These documents state design requirements; they do not demonstrate runtime security.

### Findings (ADR-005 §2.8.6.1)

High: D1 triggers bypassable via `session_replication_role` → `ENABLE ALWAYS`; D3 `nexus_app` could insert a token record with a chosen hash, and delete/re-insert rows → column-level insert grants, `BEFORE INSERT`/`BEFORE DELETE` guards; D4 `nexus_app` could set an arbitrary invitation hash → only NULL allowed. Medium: D2 trigger order; D7 one owner role for three functions (split recommended, `OQ-32`); D8 `PUBLIC` defaults; D9 no privilege matrix; D10 redispatch storm (missing `dispatched_at` reset); D11 implicit concurrency assumptions; D13 predefined roles. Low: D5 relay reads `payload`; D6 relay can delete pending email events; D12 §2.1 inconsistencies.

### Changes

| Document | Sections amended |
|---|---|
| [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) | Header; §2.1 `nexus_app`, relay and definer rows (D12); §2.8.1 relay row; §2.8.4.3 redispatch condition (D10); **§2.8.6 (new)**: findings, trigger security, complete guard rules, role-versus-operation matrix, concurrency requirements; **§2.8.7 (new)**: provider capabilities; §5 risks 22–25 |
| [ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md) | Header; **§2.9.1 (new)**: Phase 2 verification criteria; §5 row |
| [DATABASE_DESIGN](DATABASE_DESIGN.md) | Header; §4.5; §4.8; §4.9 |
| [SECURITY](SECURITY.md) | Header; **§4.8, §4.9 (new)** |
| [TESTING](TESTING.md) | Header; §5.5 seven catalog/privilege rows; §10 six concurrency rows; §12 manual-verification note |
| [PROJECT_REQUIREMENTS](PROJECT_REQUIREMENTS.md) | Header; OQ-08 (capabilities, Phase 2 trial-account dependency); OQ-31; **OQ-32, R-31, R-32 (new)** |
| [SYSTEM_ARCHITECTURE](SYSTEM_ARCHITECTURE.md) | Header; §9 rule 5 |
| [DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md) | Header; Phase 2 exit criterion 6 |

## Revision 2.5 — Email delivery protocol security review (2026-12-12)

Documentation only. ADR-005 and ADR-003 remain **Proposed**; `OQ-28` Agreed; `OQ-30` Open; two-process architecture preserved. No unrelated decision changed.

### Findings (ADR-005 §2.8.5.1)

F1 (high) a stale `mail_mark_sent` could report success for a generation that never sent → completion only for send-authorized generations. F2 no storage for provider message ID; completion not write-once by construction → new columns, write-once. F3 immutability relied on function bodies only → guard triggers. F4 no purpose/key binding check in `mail_record_token` → required. F5 atomicity assumptions unstated → READ COMMITTED and locked redispatch required. F6, F7 hash-to-email correspondence and genuine provider success are trust boundaries → made explicit, narrowed.

### Changes

| Document | Sections amended |
|---|---|
| [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) | Header; §2.8.3 function table (`mail_record_token`, `mail_mark_sent`), owner `outbox_events` row; §2.8.4.3 redispatch sweep; §2.8.4.4 *Completion report* (superseded); **§2.8.5 (new)**; §5 risks 18–21 |
| [ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md) | Header; **§2.9 (new, proposed amendment)**: URL-fragment token transport; §5 row |
| [DATABASE_DESIGN](DATABASE_DESIGN.md) | Header; §4.5; §4.8; §4.9 |
| [SECURITY](SECURITY.md) | Header; §3 tokens row |
| [TESTING](TESTING.md) | Header; §10 security-review table (14 tests); §12 token-transport E2E |
| [PROJECT_REQUIREMENTS](PROJECT_REQUIREMENTS.md) | Header; OQ-31 (Proposed recommendation); **R-29, R-30 (new)** |
| [SYSTEM_ARCHITECTURE](SYSTEM_ARCHITECTURE.md) | Header; §9 rule 5 |
| [DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md) | Header; Phase 2 exit criterion 6 |

## Revision 2.4 — Mail delivery protocol clarification (2026-12-12)

Documentation only. ADR-005 remains **Proposed**; no ADR accepted. `OQ-28` remains Agreed; `OQ-30` remains **Open** (now also covering lease duration, redispatch interval, delivery window). No other architecture decision changed.

### Changes

| Document | Sections amended | Change |
|---|---|---|
| [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) | Header; §2.8 relay row; §2.8.1 `nexus_app`, relay and definer rows; §2.8.2 c) intro and steps 1, 3, 5; §2.8.3 message contents, function table, *Eligibility* (superseded), *Claim state*, controls 5 and 6, owner `outbox_events` row; **§2.8.4 (new)**: 2.8.4.1 sequence/owners/transactions and plaintext handling; 2.8.4.2 hash-persistence options (fenced function chosen); 2.8.4.3 relay claim verification with invariants I1–I6 and redispatch sweep; 2.8.4.4 lease and fencing; 2.8.4.5 crash matrix; §5 risks 16–17 | **Correction:** revision 2.3 eligibility did not require a relay dispatch. Now a lease requires the relay's committed dispatch with matching `dispatch_generation`; `nexus_app` cannot insert pre-dispatched events. For email events the relay commits the dispatch before publishing. Random `mail_lease_id` replaced by monotonic `mail_lease_generation` fencing. |
| [DATABASE_DESIGN](DATABASE_DESIGN.md) | Header; §4.8 columns and access; §4.9 | `dispatch_generation`, `mail_lease_generation`, `mail_lease_holder`; hash committed before sending |
| [SECURITY](SECURITY.md) | Header; §3 tokens row | Plaintext token lifetime; click tracking disabled; `OQ-31` |
| [TESTING](TESTING.md) | Header; §10 message-shape item; **mail delivery protocol table (new)** | Seven protocol tests, including the six requested |
| [PROJECT_REQUIREMENTS](PROJECT_REQUIREMENTS.md) | Header; OQ-30 extended; **OQ-31 (new)**; **R-28 (new)** | |
| [DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md) | Header; Phase 2 exit criterion 6 | Protocol tests required |
| [SYSTEM_ARCHITECTURE](SYSTEM_ARCHITECTURE.md) | Header; §9 rule 5 | Message contents; dispatch-based authorization |

### New open question

`OQ-31` — whether the email link carries the token as a query parameter or a URL fragment.

## Revision 2.3 — Email worker architecture approval (2026-12-12)

Documentation only. No ADR was marked Accepted; no product scope or technology selection changed. Unchanged: `OQ-21` stays Proposed until G1 passes; UUIDv7 stays conditional on full dependency compatibility; Redis licensing stays at G8; AsyncSession concurrency (`OQ-22`) and the transaction-lifecycle mechanism stay **Open**.

### Changes

| Document | Sections amended | Change |
|---|---|---|
| [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) | Header; §2.1 `nexus_mail_definer` row; §2.8.1 definer row; §2.8.2 c) steps 1, 3–5, g) key states and **emergency invalidation**, **h) safeguard checklist (new)**; §2.8.3 title, **process split (new)**, **mail functions with eight mandatory controls, eligibility, claim lease, exhaustive owner privileges, final failure (rewritten)**; §5 risk 14 | `OQ-28` resolved: two processes. Relay holds no token keys; mailer has no table privileges; messages carry event IDs only. Correction: revision 2.2's non-existent `invitations.sent_at` grant removed. |
| [PROJECT_REQUIREMENTS](PROJECT_REQUIREMENTS.md) | Header; §6.1 OQ-28 row; R-27 | OQ-28 Resolved (Agreed); controls listed |
| [DATABASE_DESIGN](DATABASE_DESIGN.md) | Header; §4.8 | `mail_lease_id`, `mail_lease_until`, `mail_completed_at`, `mail_outcome`; definer access; retention rule |
| [DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md) | Header; Phase 2 Celery bullet; exit criterion 6 | Two processes; control and integration tests in exit criteria |
| [TESTING](TESTING.md) | Header; §5.5 mail-functions row; §10 | Control tests; simultaneous consumption; compromised-key invalidation; message-shape test |
| [SYSTEM_ARCHITECTURE](SYSTEM_ARCHITECTURE.md) | Header; §9 rule 5 | Process split |
| [SECURITY](SECURITY.md) | Header; §7 keys bullet | Relay holds no keys; key states; runbook |

### Resolved questions

`OQ-28` — Agreed: two separate processes (`nexus_outbox_relay`, `nexus_mailer`).

## Revision 2.2 — Final outbox and runtime clarifications (2026-12-12)

Documentation only. No ADR was marked Accepted; no product scope or technology selection changed. AsyncSession concurrency (`OQ-22`) and the transaction-lifecycle mechanism remain **Open**.

### Requested changes

| Document | Sections amended | Change |
|---|---|---|
| [ADR-001](decisions/ADR-001-TECHNOLOGY-SELECTION.md) | Header "Revised"; §2.1 (verification table, pinning consequences, "still to verify" list); **§2.2 Redis licensing (new)**; §7.1 Redis note | Python 3.14.11, Node.js 26 Active LTS, PostgreSQL 18.7, Redis 8.2 extended support and Psycopg 3 compatibility recorded with official sources. PostgreSQL ≥ 18.7, Psycopg ≥ 3.2.10. Redis 8 tri-licence (RSALv2 / SSPLv1 / AGPLv3) documented; licensing gate G8 before commercial deployment; no legal conclusion. |
| [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) | Header; §2.1 roles (`nexus_mailer`, `nexus_mail_definer`); §2.8 token rule; §2.8.1 table and operational rules; **§2.8.2 rewritten (a–g)**; **§2.8.3 (new)**; §5 risk 11 revised, **risks 13–15 (new)** | Canonical length-prefixed, domain-separated HMAC input binding key ID, purpose, event, tenant, user, subject and expiry; key rotation, retirement and compromise; atomic consumption; supersession table; lost-acknowledgement retry. Recipient resolution: database functions vs internal service compared; **functions recommended (Proposed)**; email-delivery worker with no table privileges. |
| [PROJECT_REQUIREMENTS](PROJECT_REQUIREMENTS.md) | Header; §6 and §6.1 OQ-21 rows; **OQ-27–OQ-30 (new)**; R-23, R-25 revised; **R-26, R-27 (new)** | Verified status; new open questions and risks |
| [DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md) | Header; diagram; §1 G1 row; **G8 (new)**; Phase 0 checklist; Phase 1 G1 bullet and exit criteria; Phase 2 roles, Celery bullet, exit criterion 6 | Dependency checks kept as G1 exit criteria; licence moved from G1 to G8; mailer in Phase 2 |

### Consistency edits

| Document | Sections | Reason |
|---|---|---|
| [DATABASE_DESIGN](DATABASE_DESIGN.md) | Header; §4.5 (`token_key_id`, `token_expires_at`); §4.9 | Fixed derivation inputs for invitations; writes only through mail functions |
| [SYSTEM_ARCHITECTURE](SYSTEM_ARCHITECTURE.md) | Header; §8 Roles row; §9 email job rows and rule 5 | Email-delivery worker replaces "sending task" |
| [SECURITY](SECURITY.md) | Header; §3 tokens row; §7 key bullet | Key holder is the email-delivery worker; rotation/retirement/compromise |
| [TENANT_ISOLATION](TENANT_ISOLATION.md) | Header; §7 Email row | Minimal data exposure to the mailer; notification emails Open |
| [TESTING](TESTING.md) | Header; §5.5 mail-function row; §10 | HMAC vectors, lost acknowledgement, rotation, mismatch, token-leak scan |

### New open questions

`OQ-27` Redis licence choice (G8, legal review) · `OQ-28` relay and mailer as one or two processes · `OQ-29` delivery of notification and digest emails containing tenant content (before Phase 6) · `OQ-30` token lifetimes, resend limits, key-rotation cadence.

## Revision 2.1 — Targeted architecture corrections (2026-12-12)

Documentation only. No ADR was marked Accepted, no product scope changed, and no technology selection changed. The AsyncSession concurrency strategy remains **Open**.

### Requested changes

| Document | Sections amended | Change |
|---|---|---|
| [ADR-001](decisions/ADR-001-TECHNOLOGY-SELECTION.md) | Header "Revised"; **§2.1 (new)**; §3.3 Consequences; §6.1 Consequences; §9 item 5; §10 first bullet; §11 table | Runtime versions proposed (`OQ-21`) with an exact-patch-tag pinning rule and G1 verification list. Removed the outdated "(proposed) file transfer" REST statement; direct-to-object-storage pattern linked to ADR-008. §9 gap list now references ADR-002 to ADR-009. |
| [ADR-006](decisions/ADR-006-PRIMARY-KEYS.md) | Status; **§2.2.1 (new)**; §4 risks | Condition evaluated: Python and PostgreSQL conditions met, toolchain condition pending G1. UUIDv7 is the provisional outcome; UUIDv4 fallback retained. Still Proposed. |
| [ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md) | Header date; §2.8 rules 3–5 | Future SSO linking requires a verified provider email assertion, verified domain ownership where applicable, an explicit tenant-approved linking policy (default off), and user confirmation where required. Linking never extends a provider's reach. Nothing implemented. |
| [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) | Header date; §2.1 roles; §2.3 global-tables bullet; **§2.3.1 (new)**; §2.5.4 item 7 (new); §2.7 mechanism table, lifecycle, rule 2; §2.8 table rows; **§2.8.1, §2.8.2 (new)**; §4; §5 risk 3 and risks 9–12 | New `nexus_outbox_relay` role; `nexus_app` insert-only on the outbox with tenant-checked RLS. RLS documented as defence in depth against accidental omissions, not against arbitrary SQL. Required lifecycle: execute → serialize in memory → commit/rollback → send; no Strawberry mechanism assumed. Deterministic per-event email tokens with conditional writes, fixed expiry and supersession only in the API transaction. |
| [PROJECT_REQUIREMENTS](PROJECT_REQUIREMENTS.md) | Header; §6 OQ-21 row; §6.1 OQ-16 and OQ-21 rows; §8 R-22, R-23 (revised), **R-24, R-25 (new)**; §9 ADR-006 row | OQ-21 answered (Proposed); risks updated |
| [DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md) | Header; §1 G1 and G3 rows; Phase 0 checklist; Phase 1 bullets and exit criteria | G1 split into a decision part and a verification part; exact patch-tag pinning; G3 must prove the lifecycle |

### Consistency edits required by the amendments

| Document | Sections | Reason |
|---|---|---|
| [TENANT_ISOLATION](TENANT_ISOLATION.md) | Header; §2 L5 row; §5.2 intro; §7 Outbox row | Removed "the database is the final authority"; RLS boundary; outbox privileges |
| [SYSTEM_ARCHITECTURE](SYSTEM_ARCHITECTURE.md) | Header; §4 diagram (last steps) and "Transaction ownership" property; §8 Roles row; §9 rule 4 | Lifecycle order; no schema-extension claim; relay role |
| [GRAPHQL_ARCHITECTURE](GRAPHQL_ARCHITECTURE.md) | Header; §6.1 | Lifecycle order |
| [DATABASE_DESIGN](DATABASE_DESIGN.md) | Header; §2; §4.5; §4.8; **§4.9 (new)** | `auth_tokens` table; `invitations.current_send_event_id`; outbox access |
| [DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md) | Phase 2 tables, roles, exit criteria 5–7; Phase 3 transaction bullet | Relay role, `auth_tokens`, email-retry exit criterion, lifecycle |
| [SECURITY](SECURITY.md) | Header; §7 | Relay credentials; token-derivation key |
| [TESTING](TESTING.md) | Header; §5.5; §7; §10 | Outbox privilege tests; RLS boundary note; serialization-failure test; email-retry tests |
| This file | §5 risk 3 (revision 2 table) | Wording corrected |

### OQ-21 status after 2.1

**Proposed, no longer Open.** Python 3.14.11, Node.js 26 LTS, PostgreSQL 18.x, Redis 8.2.x (extended-support branch). Exact container patch tags are pinned in Phase 1. It becomes final when ADR-001 is accepted and the G1 verification passes.

### Unresolved after 2.1

- Toolchain compatibility with the proposed runtimes; existence of exact patch tags; the Redis extended-support window and Redis 8 licence terms (G1, R-23).
- AsyncSession concurrency strategy (`OQ-22`, G3).
- Which transaction-owner mechanism meets the lifecycle (G3, ADR-005 risk 3).
- `after_begin` through the AsyncSession bridge (G2).
- Relay process shape (ADR-005 risk 10); token-derivation key storage, which depends on `OQ-09` (risk 11); token lifetimes and resend limits (with `OQ-26`).
- Accepted limitation: RLS does not stop arbitrary SQL executed as `nexus_app` (R-24).
- All revision 2 items below that are not listed here remain as they were.

---

# Revision 2

| | |
|---|---|
| **Date** | 2026-12-12 |
| **Trigger** | Architecture review and the review follow-up decisions |
| **Scope** | Documentation only. No application code, dependencies, migrations or tests were created or run. |

## 1. What did not change

- Product scope (`OQ-01` is still Open; no requirement was added or removed).
- The agreed architecture: modular monolith, Nuxt frontend, FastAPI backend, GraphQL-first API, shared-schema multi-tenancy.
- Every technology selected in ADR-001 §2. Revision 2 proposes **additional** tools (ADR-002, ADR-007), which still need approval under working rule 3.

## 2. Status convention (extended)

[PROJECT_REQUIREMENTS](PROJECT_REQUIREMENTS.md) now defines five labels:

| Label | Meaning |
|---|---|
| **Agreed** | From the project brief |
| **Agreed (review)** | Direction decided by the project leads in the review follow-up. The ADR that records it is still **Proposed** until formally accepted. |
| **Proposed** | Recommended, needs approval. **Conditional** proposals (ADR-006, ADR-007) must not be treated as approved before their condition or prototype succeeds. |
| **Open** | Undecided; must not be assumed |
| **Deferred** | Intentionally postponed until a named decision gate |

## 3. New documents

| Document | Status | Content |
|---|---|---|
| [ADR-002](decisions/ADR-002-FRONTEND-QUALITY-TOOLING.md) | Proposed (direction Agreed (review)) | @nuxt/eslint, Prettier, Nuxt type checking, Vitest, Nuxt test utilities, Playwright + axe; mandatory lint rules |
| [ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md) | Proposed (direction Agreed (review)) | Email/password MVP, Argon2id, verification, PostgreSQL sessions, `__Host-` cookie, same-origin deployment, REST `/auth/*`, CSRF, SSO/MFA hooks, identity-linking rule |
| [ADR-004](decisions/ADR-004-TENANT-RESOLUTION.md) | Proposed (direction Agreed (review)) | `X-Nexus-Tenant` tenant UUID, per-request membership verification without cache, tenant switch behaviour |
| [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) | Proposed (direction Agreed (review)); §2.5 **Open** | DB roles, `after_begin` context hook, `NULLIF` policies, `member_self_read`, secured invitation lookup, AsyncSession concurrency restrictions + prototype requirement, engines/pools, transaction ownership and rollback-only, transactional outbox (Phase 2) |
| [ADR-006](decisions/ADR-006-PRIMARY-KEYS.md) | Proposed, **conditional** on `OQ-21` | UUIDv7 if Python 3.14+ / PostgreSQL 18+; otherwise UUIDv4; app-side generation |
| [ADR-007](decisions/ADR-007-GRAPHQL-CLIENT.md) | Proposed, **conditional** on a prototype | urql + Graphcache + GraphQL Code Generator; fresh client per tenant; trusted documents |
| [ADR-008](decisions/ADR-008-OBJECT-STORAGE.md) | **Deferred** (gate G6) | Signed-URL direct upload pattern recorded; provider and details pending |
| [ADR-009](decisions/ADR-009-RICH-TEXT-FORMAT.md) | **Deferred** (gate G5) | Structured rich text recorded; schema and editor pending |
| [TESTING](TESTING.md) | Draft | Test layers, `nexus_app` test role, isolation matrix, pool-reuse, authorization, transaction, worker and frontend tests, CI gates |
| REVISION_SUMMARY (this file) | — | Change summary |

## 4. Changes to existing documents

### [PROJECT_REQUIREMENTS](PROJECT_REQUIREMENTS.md)

| Section | Change |
|---|---|
| Header | Revision note; links to ADR-002 to ADR-009 and TESTING |
| Reading convention | Added **Agreed (review)**, **Deferred** and conditional proposals |
| §3.1 FR-P-02, FR-P-04 | Linked to ADR-003 / ADR-004; SSO and MFA marked Deferred |
| §3.2 FR-PM-03, FR-PM-12 | Linked to ADR-009 / ADR-008 (Deferred) |
| §6 OQ-17, OQ-21 rows | OQ-17 now blocks Phase 2; OQ-21 now also decides UUIDv7 vs. v4 |
| §6.1 *(new)* | Status of every open question after revision 2; new `OQ-22` to `OQ-26` |
| §7 C-01, C-03, C-05 | C-01 **revised** (no REST file endpoints); C-03, C-05 point to ADR-005 / ADR-002 |
| §8 R-07 | Expanded (later transactions, `''` vs NULL); mitigations updated |
| §8 R-14 to R-23 *(new)* | New risks (see §5 below) |
| §9 *(new)* | Decision index |

### [ADR-001](decisions/ADR-001-TECHNOLOGY-SELECTION.md)

| Section | Change |
|---|---|
| Header | Revision note: cross-references only; no technology changed |
| §4.2, §4.4, §5.2, §6.2, §8 | Links to ADR-002, ADR-003, ADR-004, ADR-005, TESTING; AsyncSession concurrency note; Pinia stores must be resettable |
| §7.1 Redis | Redis is **no longer** a candidate session store (ADR-003) |
| §7.2 Celery | Engine created after fork; outbox replaces plain enqueue-after-commit |
| §11 *(new)* | Mapping of every §9 gap to its follow-up ADR and status |

### [SYSTEM_ARCHITECTURE](SYSTEM_ARCHITECTURE.md)

| Section | Change |
|---|---|
| Header / intro | Revision note; five status labels; ADRs authoritative |
| §1 | Same-origin reverse proxy in the context diagram; reverse-proxy container; sessions and outbox in PostgreSQL; Redis not a session store; beat does not access the DB |
| §2.3 | Tenant switch: new GraphQL client and cache, reset tenant-scoped Pinia stores, no tenant data in browser storage |
| §2.4 | Structured rich text instead of a sanitizing pipeline; trusted documents |
| §4 | **Rewritten** lifecycle: CSRF middleware, lazy connection, `after_begin` hook, transaction owner, rollback-only, commit before response, concurrency restriction, outbox |
| §5 | **Rewritten**: Agreed (review) auth design; PostgreSQL sessions; `__Host-` cookie; REST login; Deferred SSO with linking rules |
| §6 | **Rewritten**: canonical `X-Nexus-Tenant` UUID; no cache; uniform `TENANT_NOT_FOUND`; tenant-less operations under RLS |
| §7 | Visibility-aware DataLoaders |
| §8 | Engines created in lifespan / after fork; `expire_on_commit=False`; **AsyncSession concurrency rule**; transaction ownership; timeouts; connection budget; roles |
| §9 | Outbox relay job; outbox replaces enqueue-after-commit; tokens generated by sending task; prefork-only workers; worker foundation moved to Phase 2 |
| §10 | Health-check exposure note; file storage row |

### [TENANT_ISOLATION](TENANT_ISOLATION.md)

| Section | Change |
|---|---|
| Header | Revision note; links to ADR-004, ADR-005, TESTING |
| §1 | New threats T11 (identity linking), T12 (missing context in later transaction), T13 (shared-session concurrency) |
| §2 | L5 status Agreed (review); threats mapped to layers; T13 note |
| §3 | Rule 1: UUID-only claim. Rule 5: per-request verification replaces session invalidation |
| §5.1 | The single reviewed ORM-filter exception (`myTenants`) |
| §5.2 | **Rewritten**: `NULLIF` policies, `after_begin`, `member_self_read`, invitation lookup, role attributes, migration handling, risks |
| §7 | Celery, outbox, Redis, visibility-aware DataLoaders, object storage rows updated |
| §8 | `nexus_platform_admin` Deferred |
| §9 | Tests run as `nexus_app`; expanded verification table |
| §11 | Tenant deletion also removes pending outbox rows |

### [DATABASE_DESIGN](DATABASE_DESIGN.md)

| Section | Change |
|---|---|
| Header | Revision note; ADR links |
| §1 | Primary keys: conditional UUIDv7 / UUIDv4 fallback, app-generated |
| §2 | `sessions` and `outbox_events` are global tables |
| §4.3 | `user_credentials` columns, reserved kinds, `(identity_provider_id, subject)` linking key |
| §4.5 | `token_hash` set by the sending task; lookup through the secured function |
| §4.7, §4.8 *(new)* | `sessions` and `outbox_events` tables |
| §5.4, §5.6 | `description` / `body` as structured documents (Deferred to ADR-009) |
| §5.10 | `attachments.status`, storage key; `tenant_identity_providers` Deferred; outbox removed from the deferred list |
| §6 | **Rewritten** policy SQL with `NULLIF`; additional policies |
| §7 | Member deactivation no longer touches sessions |
| §8 | Migrator `NOBYPASSRLS`, per-tenant data migrations, security review of policies and functions |
| §9 | Open points 1 and 2 updated |

### [GRAPHQL_ARCHITECTURE](GRAPHQL_ARCHITECTURE.md)

| Section | Change |
|---|---|
| Header | Revision note; links |
| §1 | Principles 7 (auth is REST) and 8 (no shared-session concurrency); trusted documents |
| §4 | `node(id:)` uses visibility-aware loaders; `myTenants` exception |
| §5 | One top-level mutation is a prerequisite for rollback-only; attachment mutations (Deferred) |
| §6.1 | **Rollback-only rule** |
| §6.2 | `TENANT_REQUIRED` clarified; `TENANT_NOT_FOUND` and `PERSISTED_QUERY_NOT_FOUND` added |
| §8 | **Visibility-aware DataLoaders**; loader updates after mutations |
| §8.1 *(new)* | DataLoaders and AsyncSession concurrency (Open, prototype gate) |
| §9 | Nested-connection cap; field suggestions off; introspection off; transport rules enforced by Nexus middleware |
| §9.1 *(new)* | Trusted documents |
| §11 | Expanded test summary, pointing to TESTING |

### [SECURITY](SECURITY.md)

| Section | Change |
|---|---|
| Header | Revision note; links |
| §3 | **Rewritten** per ADR-003: Argon2id, PostgreSQL sessions, `__Host-` cookie, token generation, MFA/SSO Deferred, identity-linking rule |
| §4.1 | **Rewritten**: same origin, no CORS, Nexus CSRF middleware on `/auth/*` and `/graphql`, `Origin` check, login CSRF |
| §4.2 | Structured rich text replaces HTML sanitization; `vue/no-v-html`; CSP `connect-src 'self'`; CSP compatibility check |
| §4.3 | Headers at the same-origin reverse proxy |
| §4.5 | Trusted documents; visibility-aware DataLoaders |
| §4.7 *(new)* | File storage controls |
| §5 | Visibility-aware loaders; per-request membership verification |
| §11 | New test activities |
| §12 | Gap list updated; new gaps 7 and 8 |

### [DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md)

| Section | Change |
|---|---|
| Whole document | **Rewritten** structure, same phases |
| §1 *(new)* | Architecture gates G1–G7 with pass criteria |
| Phase 0 | Updated checklist |
| Phase 1 | ADR-002 tools, same-origin local setup, CSP check, toolchain checks |
| Phase 2 | Adds `sessions`, `outbox_events`, roles and policies, auth flows, **Celery foundation and outbox moved from Phase 6** (Proposed), six exit criteria |
| Phase 3 | Gated by the concurrency prototype; transaction owner; visibility-aware loaders; trusted documents |
| Phase 4 | Gated by the client prototype; fresh client per tenant; Pinia reset; axe |
| Phase 5 | Gated by ADR-009 |
| Phase 6 | Renamed "Notifications and Deferred Features"; attachments only after G6 |
| Phase 7 | Measure the costs accepted in revision 2 |
| Phase 8 | Gated by G7; same-origin production routing; manifest deployment |
| Definition of Done | Edge visibility, `nexus_app` tests, rollback-only, frontend gates, review of policies and functions |

## 5. Unresolved technical risks (not assumed away)

| # | Risk | Where | Resolved by |
|---|---|---|---|
| 1 | No AsyncSession concurrency strategy is proven; a simple lock is not accepted | ADR-005 §2.5, R-14, OQ-22 | Gate G3 prototype |
| 2 | `set_config` inside `after_begin` through the AsyncSession greenlet bridge, including after commit and reconnect | ADR-005 §5, R-22 | Gate G2 prototype |
| 3 | No transaction-owner mechanism is yet proven to follow execute → serialize in memory → commit/rollback → send *(wording corrected in 2.1)* | ADR-005 §5, R-22 | Gate G3 prototype |
| 4 | Graphcache with payload unions, optimistic rollback and late responses after tenant switch | ADR-007 §5, R-22 | Gate G4 prototype |
| 5 | Python 3.14 support across the toolchain (decides UUIDv7 vs. v4) | ADR-006, R-23, OQ-21 | Gate G1 |
| 6 | `SECURITY DEFINER` invitation lookup misconfiguration | ADR-005 §2.4, R-19 | Security review + tests |
| 7 | RLS predicate cost and per-tenant data-migration speed at scale | ADR-005 §5 | Phase 2 `EXPLAIN`, Phase 7 load tests |
| 8 | Per-request session and membership lookups at scale | ADR-003 §5, ADR-004 §6 | Phase 7 measurements (caches Deferred) |
| 9 | Trusted documents couple frontend and API deployments | ADR-007 §5, R-21 | `OQ-09` deployment design |
| 10 | Moving the worker foundation and outbox into Phase 2 enlarges that phase | DEVELOPMENT_ROADMAP Phase 2 | Approval of the roadmap change (Proposed) |
| 11 | Production email provider undecided; production sign-up blocked | OQ-08 | Before beta |
| 12 | A headless UI library is a new dependency still needing approval; `httpx` still needs approval for any use other than the HIBP check. *2026-12-19: `OQ-23` answered by the project owner — `argon2-cffi` approved, and `httpx` approved only for the HIBP breach-check integration against the fixed HIBP endpoint and its local and CI tests (no arbitrary outbound HTTP). Not yet installed.* *2026-12-19: `OQ-25` answered by the project owner — Mailpit approved as the development mail sink, for development and CI only, never production. Any SMTP client library and any HTTP client for the Mailpit API still need approval.* | OQ-23 (answered), OQ-24, OQ-25 (answered), TESTING §14 | Before the phases that need them |
