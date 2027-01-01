# Nexus — Development Roadmap

| | |
|---|---|
| **Status** | **Approved as the Phase 1 baseline** by the project owner, 2026-12-24, as of commit `22452b7`. Items marked Open, Proposed or Deferred keep that status. Phase 1 is not authorized by this approval |
| **Last updated** | 2026-12-30 (design for stored initial privileges, N3-1 to N3-8, P2-1 in Phase 2); before that 2026-12-29 (provenance of a cluster, P-1 to P-5, and scope of package BP, §1.1; D-22b decided before Stage 1 acceptance, §1.1; version-table states L-1 and evidence policy L-4, §1.1; rules for the PostgreSQL image digest, D-28a to D-28g, §1.1); before that 2026-12-28 (D-11a and D-11b decided, §1.1 and P2-1); earlier the same day (merge and CI state of Q1 Step 1, P2-1 owner decisions linked, §1.1 and Phase 2); earlier the same day (formal acceptance of Q1 Step 1 with limitations, §1.1); earlier the same day (merge state of SOLO-1 and of the CI exemption, Q1 Step 1, plan linked, §1.1 and Phase 2); earlier the same day (project-wide solo review, SOLO-1, §1.1 and P2-12); before that 2026-12-25 (conditional exemption for migration execution in CI, §1.1; prerequisites outstanding); earlier the same day (**Phase 2 authorized** by the project owner, §1.1); earlier the same day (Batches 1 to 5 and the design-decision closures, ADR-005 §6, points 9 and 10; Phase 2 not authorized); earlier the same day (project-owner decisions for Phase 2 mechanisms and `OQ-30` values recorded, §1.1; `OQ-30` and all A5 points except A5-3 stay Open; Phase 2 not authorized); before that 2026-12-24 (`OQ-30` timing and the split of maximum attempts into two limits decided by the project owner, §1.1; `OQ-30` stays Open); earlier the same day (project-owner decisions for A5-4 recorded, §1.1 and ADR-005 §6, point 8; A5-4 stays Open; Phase 2 not authorized); earlier the same day (**A5-3 Closed** by the project owner, documentation only, ADR-005 §6, point 7; Phase 2 not authorized); earlier the same day (P2-5 and P2-7 aligned with the project-owner decisions on invitations, ADR-005 §6, point 6; A5-3 and A5-4 stay Open; Phase 2 not authorized); earlier the same day (**Phase 2 readiness decisions** by the project owner, §1.1; Phase 2 not authorized); earlier the same day (**Phase 1 closed** by the project owner, §1.1); earlier the same day (**Phase 1 authorized** by the project owner, §1.1; ADR-006 outcome moved to before the first Phase 2 migration); earlier the same day (documentation reconciliation: stale G1 and ADR status text aligned with the 2026-12-22 decisions, G1 evidence limitations recorded, §1.1; project-owner confirmation of G1 and clarification of the ADR-005 scope recorded, §1.1 and ADR-005 §6; `auth_consume_token` stays Proposed; Phase 1 not authorized); before that 2026-12-22 (G1 **PASSED** by project-owner decision after the isolated verification run, §1.1; `OD-5` proof threshold decided; ADR-005 §2.1–§2.4, §2.6–§2.8 accepted, ADR-005 §6; Phase 1 not yet authorized); before that 2026-12-19 (G2 **PASSED** by project-owner decision, §1.1; G1/G2 sequencing deviation accepted by the project owner, §1.1; ADR-001 §2.1 runtime versions accepted by the project owner — Python 3.14.11, Node.js 26 LTS, PostgreSQL 18.x (minimum 18.7), Redis 8.2.x, §1.1; Psycopg 3 accepted by the project owner as the single PostgreSQL driver, minimum 3.2.10, §1.1; `pydantic-settings` approved by the project owner as an additional dependency for configuration and settings validation, §1.1; ADR-001 accepted by the project owner within its §10.1 scope, §1.1; ADR-002 accepted by the project owner within its §6.1 scope, §1.1 — G1 NOT PASSED; Phase 1 not authorized); before that 2026-12-16 (conditions from the G2 prototype); before that 2026-12-12 (revision 2.7; G2 amended for the prototype plan — see [REVISION_SUMMARY](REVISION_SUMMARY.md)) |
| **Related** | [PROJECT_REQUIREMENTS](PROJECT_REQUIREMENTS.md) (open questions `OQ-xx` that gate each phase), [ADR-002](decisions/ADR-002-FRONTEND-QUALITY-TOOLING.md) to [ADR-009](decisions/ADR-009-RICH-TEXT-FORMAT.md), [TESTING](TESTING.md), [PHASE_2_PLAN](PHASE_2_PLAN.md) (status, work packages and open owner decisions of Phase 2) |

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
| **G1 — Decisions and toolchain** — **PASSED 2026-12-22** (§1.1) | Phase 1 (decision part); end of Phase 1 setup (verification part) | ADR-001 (including the §2.1 runtime versions proposed in revision 2.1; *those runtime versions accepted by the project owner 2026-12-19, §1.1*) and ADR-002 accepted | **Decision part:** the proposed runtimes (Python 3.14.11, Node.js 26 LTS, PostgreSQL 18.x, Redis 8.2.x) are accepted or amended. *Met 2026-12-19 (§1.1): accepted by the project owner as Python 3.14.11, Node.js 26 LTS, PostgreSQL 18.x with a minimum of 18.7, Redis 8.2.x. ADR-001 accepted by the project owner 2026-12-19 within its §10.1 scope (§1.1); ADR-002 accepted by the project owner 2026-12-19 within its §6.1 scope (§1.1). The decision part is met.* *Verification part accepted 2026-12-22 after an isolated smoke run; G1 PASSED by project-owner decision, confirmed 2026-12-24 with known limitations: the Mypy check did not pass, and no image is pinned (§1.1).* *Revision 2.2: release facts already verified with official sources ([ADR-001](decisions/ADR-001-TECHNOLOGY-SELECTION.md) §2.1): Python 3.14.11 exists, Node.js 26 is Active LTS, PostgreSQL 18.7 exists, Redis 8.2 is an extended-support release (EOL 2030-09-01), Psycopg 3 supports Python 3.14 and PostgreSQL 18.* **Verification part — exit criteria**, done while the repository foundation is created: (a) every other selected library and tool supports these versions (SQLAlchemy, Strawberry, Pydantic, `pydantic-settings`, FastAPI, Celery and its Redis transport on Redis 8.2, Alembic, Mypy, Ruff, uv; Nuxt and the ADR-002 tools on Node.js 26); (b) the exact container patch tags exist and are pinned, PostgreSQL ≥ 18.7, Psycopg ≥ 3.2.10. The Redis **licence** is handled by gate G8, not G1. The project owner selected **UUIDv7** on 2026-12-19 under ADR-006 §2.2. Python 3.14.11 and PostgreSQL 18.7 UUIDv7 capabilities are verified; the rest of the selected toolchain was smoke-checked on Python 3.14.11 on 2026-12-22 (limitations in §1.1). ADR-006 stayed Proposed until 2026-12-25. The UUIDv4 fallback remains conditional on §2.2. |
| **G2 — Data-layer prototype** *(amended 2026-12-12)* — **PASSED 2026-12-19** (§1.1) | Phase 2 | **To run the prototype:** the G1 decision part only *(not met when the prototype ran; accepted as a deviation by the project owner, 2026-12-19, §1.1)*. **ADR-005 stays Proposed while the prototype runs**: the prototype produces the evidence for its acceptance. **To pass G2:** ADR-003 accepted for its established decisions (excluding the proposed §2.9); ADR-004 accepted if its review criteria are met; `OQ-13`, `OQ-19` (initial scope), `OQ-23` and `OQ-25` answered (all by the project owner, 2026-12-19); the database security prototype and the Celery companion item complete ([plan](superpowers/plans/2026-12-12-g2-security-prototype.md)); an independent SQL security review completed. **After G2:** ADR-005 (§2.1–§2.4, §2.6–§2.8) acceptance is a separate decision by the project owner, based on the reviewed SQL and the results, never on passing tests alone. It is taken before Phase 2 implements the ADR-005 mechanisms. | A prototype with the real roles (`nexus_app`, `nexus_migrator`, `nexus_invitation_lookup`) shows: the `after_begin` hook applies context on every transaction, including after a commit and a `pool_pre_ping` reconnect, through `AsyncSession`; `NULLIF` policies return zero rows with no error on reused connections; `member_self_read` and the invitation lookup work as specified; a forked Celery worker creates its own engine, inherits no live engine or pool, disposes its engine at shutdown, and initializes tenant context per task (separate companion item). *G2's PostgreSQL concurrency tests do **not** resolve SQLAlchemy `AsyncSession` concurrency under concurrent Strawberry resolvers and DataLoaders; that remains `OQ-22`, gate G3.* (ADR-005 §5, risks 2.) |
| **G3 — Session-concurrency prototype** | Phase 3 | G2 passed | ADR-005 §2.5.4 criteria met. An ADR-005 amendment selects the strategy and closes `OQ-22`. The chosen transaction-owner mechanism is proven to follow the lifecycle execute → serialize in memory → commit/rollback → send, including forced serialization and commit failures (ADR-005 §2.5.4 item 7, §5 risk 3). |
| **G4 — GraphQL client prototype** | Phase 4 | `OQ-04` (rendering mode) confirmed; G3 passed | ADR-007 §2.5 criteria met; ADR-007 accepted or amended. `OQ-24` (headless UI library) answered. |
| **G5 — Product and content** | Phase 5 | `OQ-01` (MVP scope) agreed | [ADR-009](decisions/ADR-009-RICH-TEXT-FORMAT.md) (rich text) completed and accepted |
| **G6 — Object storage** | Any attachment or export work; no later than Phase 6 | `OQ-07` answered | [ADR-008](decisions/ADR-008-OBJECT-STORAGE.md) completed and accepted |
| **G7 — Enterprise identity** | Public beta, or the first customer requirement for SSO/MFA (whichever comes first) | — | SSO/MFA ADR accepted (or an explicit, recorded decision to launch without it) |
| **G8 — Redis licensing** *(2.2)* | **Any commercial deployment** that uses Redis (private beta, or earlier if offered to paying customers) | `OQ-27`; qualified legal review | A recorded decision per [ADR-001](decisions/ADR-001-TECHNOLOGY-SELECTION.md) §2.2: the Redis 8 licence relied on (RSALv2, SSPLv1 or AGPLv3), or a managed service, or an ADR replacing Redis. The documents draw no legal conclusion. |

### 1.1 Gate decisions

This section is the authoritative project-level record of gate decisions. Where another document states a gate's status differently, this section applies.

#### Project-wide solo review (SOLO-1, 2026-12-26)

*Formal decision of the project owner, 2026-12-26; point 7 and the authorization to record it here, 2026-12-28.* It takes effect when merged into `main`. Until then, the previous review rules apply. *Update, 2026-12-28: merged with pull request #7 (`97fe9e1`). **SOLO-1 is in force.***

1. The project owner personally reviews implementation changes, code, test results and verification evidence.
2. The owner retains final approval authority for project decisions and acceptance gates.
3. Fresh Claude sessions or other AI-assisted reviews may give supplemental scrutiny. They are not independent human approval.
4. No second human reviewer is required anywhere in Nexus.
5. The policy applies project-wide: design, implementation and verification reviews, and all future phases.
6. Technical verification requirements, evidence requirements, security holds, migration restrictions and explicit owner-authorization boundaries are unchanged.
7. Owner review and owner acceptance are separate recorded steps wherever an acceptance gate requires both. A review alone does not imply acceptance.

**How existing wording is read**

- **Superseded:** the number of reviewers in P2-12 (Phase 2 below).
- **"Independent review" as a requirement still to be met** (Stage 1 below; ADR-005 §6, point 11): the owner's personal review.
- **"Independently verified"** (migration execution below; ADR-005 §6, point 12; [TESTING](TESTING.md) §9): the technical verification and its evidence stay required in full. The owner reviews the evidence.
- **Historical:** records of past reviews, and the reviewer rules in the plans and evidence of the G2 prototype (`docs/superpowers/plans/`, `prototypes/g2-db-security/`). They stay unchanged and are not active rules.

This decision passes no gate and authorizes no implementation. Stage 1 of the migration verification has **not passed**, and migration execution stays **NOT AUTHORIZED**, including `0001`, under the conditions below.

#### Q1 Step 1 (2026-12-28): **ACCEPTED WITH LIMITATIONS**; Stage 1 has **NOT PASSED**

*Formal decision of the project owner, 2026-12-28*, after the owner's review (SOLO-1, above) and the check of its consistency with the CI exemption (below). It accepts the migration `lock_timeout` and the refusal of migration commands, with these limitations:

1. `default_transaction_read_only` is a default protection, not a write barrier that cannot be bypassed. Code can switch it off, and it does not prevent every possible database write operation.
2. Alembic's `autocommit_block()` does not receive the transaction-local `lock_timeout` of 2 seconds. It remains unsuitable for migration execution under the current implementation.
3. `upgrade`, `downgrade` and `stamp` remain refused in every environment, including CI. The conditional CI exemption (below) is not yet usable.
4. Step 1 does not implement the disposable-cluster safeguard that the CI exemption requires (its technical prerequisite 1).

**Still required**

- **Before Stage 2 permits migration execution:** the unbounded lock wait inside `autocommit_block()` must be resolved. Independently of that, `autocommit_block()` remains refused unless separately approved (project owner, 2026-12-25; rule A-13 in [P2-1-CONSOLIDATED-OWNER-DECISIONS](decisions/P2-1-CONSOLIDATED-OWNER-DECISIONS.md)). This is a requirement: the current `env.py` does not yet implement a specific refusal for it.
- **For the CI-only execution path:** package 3 of the [PHASE_2_PLAN](PHASE_2_PLAN.md), which needs its own authorization. It is neither authorized nor implemented. The approval of the CI exemption does not itself authorize migration execution.

**Merged** into `main` on 2026-12-28 with pull request #9 (`9310e08`), after the acceptance. The acceptance was based on the author's own test output. CI then ran the database tests, including the 20 tests of Step 1, on the pull request and on `main`: all passed (CI runs [52285037634](https://github.com/246Vansh/nexus/actions/runs/52285037634) (pull request) and [52285393065](https://github.com/246Vansh/nexus/actions/runs/52285393065) (`main`)). This is not a Stage 1 verification.

The acceptance passes no part of Stage 1 and no Phase 2 exit criterion. The P2-1 comparison is outstanding, risks 29 and 30 (ADR-005 §5) stay **Open**, and migration execution stays **NOT AUTHORIZED**, including `0001`.

#### P2-1: cluster roles and bootstrap boundary, D-11 (2026-12-28): **decided, not implemented**

*Formal decision of the project owner, 2026-12-28.* The complete text is in [P2-1-CONSOLIDATED-OWNER-DECISIONS](decisions/P2-1-CONSOLIDATED-OWNER-DECISIONS.md) §5.7.

- **D-11a, required before package 1** of the [PHASE_2_PLAN](PHASE_2_PLAN.md): every role of the cluster is classified, and any that is not expected is refused, unknown superusers included. The bootstrap enforces this on every invocation, and the P2-1 comparison independently. The administrator is the role with OID 10, but only in a PostgreSQL 18.7 cluster with an approved Docker/CI origin. A kept local volume qualifies if it is demonstrably the same cluster; if the origin cannot be established, the check fails. The design for demonstrating the origin is the next record; it is not verified, and the facts behind this rule are not yet verified on a project cluster.
- **D-11b, required before the first Phase 2 migration:** P2-1 keeps its entire scope. Once a valid version table contains exactly one valid, known revision other than `0001`, the bootstrap hands the application-object state of `nexus` to P2-1, even if no such objects exist, and keeps its other checks. An empty version table is accepted only while `nexus` is empty. Malformed tables, invalid row counts and unknown revisions are refused *(L-1, project owner, 2026-12-29)*. The bootstrap, not a migration, sets one global default-privilege entry, `{nexus_migrator=X/nexus_migrator}` for functions. Later runs verify it and never repair it; P2-1 compares it independently.

This decision passes no gate and authorizes no package, no other implementation and no migration. Stage 1 has **not passed**, risks 29 and 30 (ADR-005 §5) stay **Open**, and migration execution stays **NOT AUTHORIZED** in any environment, including CI and `0001`.

#### Provenance of a cluster, P-1 to P-5 (2026-12-29): **decided, not implemented**

*Formal decision of the project owner, 2026-12-29.* The complete text, the recommended design and its unresolved details are in [P2-1-CONSOLIDATED-OWNER-DECISIONS](decisions/P2-1-CONSOLIDATED-OWNER-DECISIONS.md) §5.7.4.

- **P-1:** protects against accidental copying, restoration and replacement of local PostgreSQL volumes. It does not protect against deliberate forgery by whoever controls the Docker host or a PostgreSQL superuser, or against a rollback of the whole Docker storage.
- **P-2:** P2-1 may rely on the bootstrap's verified record for provenance only, and compares everything else itself.
- **P-3:** the bootstrap may update the external record only after all checks succeed. A missing or faulty record fails closed.
- **P-4:** the PostgreSQL image digest (D-28) is pinned and verified before the provenance implementation is complete. The preparation gate of D-28 satisfies this once it has passed (D-28g, below).
- **P-5:** a separate prerequisite package, **BP** in the [PHASE_2_PLAN](PHASE_2_PLAN.md) §3, for the complete bootstrap part of D-11a and D-11b: provenance, role inventory, the exact default-privilege entry, the boundary with P2-1 inside `nexus`, later runs after migrations, and the refusal of an old `public.alembic_version`. It contains no Phase 2 tables or services and no migration execution. It is **NOT AUTHORIZED**.

**Order:** (1) D-28 digest design and preparation gate, passed before the implementation of package BP starts; (2) the ctime experiment and the P2-1 interface resolved; (3) package BP complete; (4) OID 10, the administrator's attributes, the predefined roles and the catalog access of `nexus_migrator` verified on a fresh project cluster; (5) formal P2-1 comparison evidence, in the qualifying Stage 1 CI run. Steps 1 and 4 are preparation, not formal Stage 1 evidence. S1-18 (digest and manifest) and S1-19 (catalog access) stay complete Stage 1 tests and run in full in step 5. The implementation of P2-1 may be authorized separately and earlier.

**D-28, PostgreSQL image digest** *(project owner, 2026-12-29, 13:30 UTC; design and policy only)*: D-28a to D-28f set the trusted source, the notation, refusal without fallback to the tag, two separate verifications, and the handling of digest changes ([P2-1-CONSOLIDATED-OWNER-DECISIONS](decisions/P2-1-CONSOLIDATED-OWNER-DECISIONS.md) §5.8). The preparation gate of D-28 must pass before the implementation of package BP starts. Full verification follows package BP: D-28 is fully verified only after the S1-18 evidence passes. Passing the gate does not mean that S1-18 or Stage 1 has passed. D-28 stays approved in principle, verification pending, **not carried out**. No digest value is approved, and obtaining, verifying or pinning one is **NOT AUTHORIZED**.

**D-28g, preparation-time verification** *(project owner, 2026-12-29, recorded in the owner's message of 14:07 UTC; design only, nothing performed)*: defines the pass criteria of the preparation gate (same document, §5.8.1).

- **Before the owner approves the exact values:** two independent retrievals of both digests from `docker.io/library/postgres:18.7-trixie`, and PostgreSQL 18.7 verified from the image addressed by digest.
- **After that approval and the separately authorized pinning:** the post-pinning checks, including a CI pass on the same recorded commit that contains the pins.
- **Result:** the owner reviews the retained evidence and separately records whether the gate passed. Any missing, ambiguous, unobtainable or mismatched result means that it has not passed.
- **Not included:** the observer experiment, the running Compose image, the digest tests of package BP, and S1-18. The gate depends on none of them, and it is only one prerequisite of package BP.

This decision authorizes documentation only: no experiment, digest pin, code, test, CI change, package or migration. It passes no gate. Stage 1 has **not passed**, risks 29 and 30 (ADR-005 §5) stay **Open**, and migration execution stays **NOT AUTHORIZED** in any environment, including CI and `0001`.

#### Phase 2: **AUTHORIZED** (2026-12-25)

*Formal decision of the project owner, 2026-12-25.* Phase 2 is explicitly authorized, only within its approved scope, exclusions, dependencies and hard stops, as recorded in this roadmap, the accepted ADR scopes and the project documentation. Implementation starts after this documentation baseline is committed and verified, and follows the order of this roadmap.

This decision changes no technical decision and closes no open question. It does not mean that anything is implemented, tested or migrated. Earlier dated records below that say Phase 2 is not authorized were correct on their date and are kept unchanged.

#### Phase 2 readiness decisions (2026-12-24): Phase 2 is **NOT AUTHORIZED**

*Formal decisions of the project owner, 2026-12-24*, after the Phase 2 readiness audit. They settle scope and sequencing. C12 to C14 and C16 also settle limited decisions on security-event storage, classification, visibility and access.

| # | Decision |
|---|---|
| C1 | **Tenant operations API:** REST stays limited to `/auth/*`. The GraphQL tenant-management mutations (such as `createTenant`, `inviteMember` and `acceptInvitation`) are deferred to Phase 3. The Phase 2 exit criteria test the REST identity flow and exclude these mutations |
| C2 | **`OQ-31` verification pages:** the landing-page security checks for email links use minimal test-only HTML fixtures or a dedicated test harness. Production authentication pages are not built in Phase 2; they stay in Phase 4 |
| C3 | **Compliance:** `OQ-11` stays **Open** until Phase 8. Before it is decided, Phase 2 must not make unsupported compliance claims or establish irreversible retention policies |
| C4 | **Celery and outbox:** the Celery foundation, outbox, relay and email-delivery worker belong in Phase 2. Product notifications, attachments and exports stay in Phase 6 |
| C5 | **Testing split:** Phase 2 proves tenant operations (tenant creation, invitation and acceptance, membership checks, tenant switching) with service-level integration tests on real PostgreSQL with RLS, running as `nexus_app`. Phase 3 verifies the GraphQL tenant-management API |
| C6 | **`OQ-31` on production pages:** the C2 fixtures do not prove the production pages. Phase 4 repeats the landing-page checks on the production authentication pages, for the token transport then in force |
| C7 | **Invitation links:** Phase 2 verifies that the URL fragment of an invitation link survives email delivery, and that an invitation token is consumed exactly once at the service level. Phase 3 verifies consumption of an actual invitation link through the GraphQL invitation-acceptance mutation. **Phase 2 does not claim complete end-to-end invitation-link verification.** `OQ-31` stays **Proposed** until all required evidence is complete, including the Phase 3 evidence |
| C8 | **Tenant resolution (ADR-004 §7.4):** Phase 2 verifies tenant-context and service-level behaviour. Phase 3 verifies the GraphQL client-facing responses, including missing-header handling and tenant-less field marking. No security requirement and no ADR-004 decision changes |
| C9 | **Invitation page:** Phase 3 may use test-only fixtures or a dedicated harness as the landing page when it verifies invitation-link acceptance through GraphQL. Phase 4 builds the production invitation-acceptance page and includes it in the C6 checks. The split in C2, C6 and C7 stands |
| C10 | **Mail provider:** the provider-specific message ID check (P2-3) is required before production deployment. Development and CI may use Mailpit without a production provider being selected. No provider is selected and no dependency is approved (`OQ-08` stays **Open**) |
| C11 | **Audit logging and tenant RBAC:** both have explicit Phase 2 exit criteria (8 and 9). No event type, retention period, permission or role is added. GraphQL audit queries are not part of Phase 2 |
| C12 | **Security events before a tenant is known:** a separate `global_security_events` table is approved for them. The tenant-owned `audit_events` design does not change, and its `tenant_id` stays mandatory. **Who may read `global_security_events` is unresolved** and needs a separate project-owner decision; no platform-admin role, operator access or other privileged reader is approved or implied. **Not approved by this decision:** the table's complete schema, retention, event catalogue, grants, RLS policy, transaction mechanism and implementation ([DATABASE_DESIGN](DATABASE_DESIGN.md) §4.6.1) |
| C13 | **Event classification:** a security event is classified by verified tenant context at the time of the event. With it, the event belongs in `audit_events`; without it, in `global_security_events`. A tenant that is only claimed, for example in a request header, does not count. This defines "before a tenant is known" in C12. It decides where an event is stored, not whether it is recorded; the event catalogue is not approved (`OQ-35`) |
| C14 | **Account-wide events are global:** successful and failed sign-ins, sign-outs, session revocations, password changes and resets, and email verification belong in `global_security_events`. Tenant Owners and Admins cannot read global security events; `OQ-19` is clarified accordingly |
| C16 | **No runtime reader and no runtime writer** of `global_security_events` is approved until a separate project-owner approval. This includes `SELECT` and `INSERT` for `nexus_app` |

*C15 is not an approved decision.* It was proposed for recording password-reset **requests**, which stayed unresolved until 2026-12-25. *Update, 2026-12-25:* the project owner decided that requests are recorded (Batch 3, 3.1). C14 covers completed resets only.

**These decisions do not authorize Phase 2** and close no other decision. ADR-006, `auth_consume_token` and `OQ-31` stay **Proposed**. A5-1 to A5-5, `OQ-11`, `OQ-26`, `OQ-30`, `OQ-35` and the ADR-004 §7.2 exceptions stay **Open**. *Update, later the same day: the project owner **Closed** A5-3; its decisions and documentation are complete, not its implementation or testing (ADR-005 §6, point 7). A5-1, A5-2, A5-4 and A5-5 stay **Open**. Update, 2026-12-25: they are now Closed as design decisions, as is `OQ-30`; see below.*

#### A5-4 decisions (2026-12-24): A5-4 is **Closed** as a design decision since 2026-12-25

*Formal decisions of the project owner, 2026-12-24.* The complete list is in [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §6, point 8. In summary:

- **Migration version table:** Alembic's version table is in a dedicated `nexus_meta` schema, created by the cluster administrator and owned by `nexus_migrator`; runtime roles have no privileges on it.
- **Clock:** the primary database clock is authoritative. The database generates the protected timestamps of eight Phase 2 tables, and `nexus_app` cannot supply them.
- **`updated_at`:** `users` has none; each other platform table is decided separately.
- **Guards and grants:** the guard table is complete for nine tables; `nexus_app` cannot insert `outbox_events.attempts` or `last_error`, and updates only `role` and `status` on `tenant_memberships`.
- **RLS:** `member_self_read` applies only to `nexus_app`; `tenant_isolation` still applies to all roles.

These are documentation decisions. They are not implemented; the G2 prototype covers them only in part (ADR-005 §2.8.6.2). They do not close A5-4 or any other open point, and **Phase 2 stays NOT AUTHORIZED**.

#### `OQ-30` timing and limits (2026-12-24): `OQ-30` is **Closed** as a design decision since 2026-12-25

*Formal decisions of the project owner, 2026-12-24.*

- Each `OQ-30` value must be decided **before the first migration or database constraint that depends on it**.
- All remaining `OQ-30` values must be resolved before Phase 2 exit.
- No provisional placeholder values are authorized.
- Retention decisions must respect C3: no irreversible retention policy before `OQ-11` is resolved.
- "Maximum attempts" is **two separate values**, decided independently:
  1. **Authorized send-generation limit:** the maximum number of send generations **per outbox event**, not per invitation.
     - The `CHECK` on `outbox_events.mail_send_generations` enforces it independently for each event.
     - It applies to invitation, email-verification and password-reset email events.
     - Each invitation resend creates a new outbox event and starts a new count. Resend frequency is governed separately by the `OQ-30` resend rate limits.
  2. **Relay redispatch limit:** the maximum number of delivery retries for an existing outbox event.

These decisions select no value and do not authorize Phase 2.

#### Phase 2 mechanism decisions (2026-12-25): no open point is closed

*Formal decisions of the project owner, 2026-12-25.* A5-1, A5-2, A5-4, A5-5, `auth_consume_token`, `OQ-33` and `OQ-34`: the complete list is in [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §6, point 9. Migration checks (P2-1):

- **P2-1a:** no Nexus role, including `nexus_migrator`, may create a schema (ADR-005 §2.8.8.4). The default-privilege check applies only to administrator roles that can create one. The comparison with the specification before commit (P2-1) still covers every role.
- **P2-1b:** indexes and statistics that reference user-defined functions are rejected.
- **Migration execution is NOT AUTHORIZED** (project owner, 2026-12-25), including `0001`. The migration `lock_timeout` is decided (2 seconds, ADR-005 §2.6) but not implemented *(update, 2026-12-28: current status under Q1 Step 1, above)*, and the P2-1 comparison before commit is outstanding. *Current status, 2026-12-28:* Migration execution is NOT AUTHORIZED in any environment, including CI. The conditional CI exemption has been approved but is not yet usable; its prerequisites and separately authorized safeguards remain outstanding. This includes `0001`. The exemption is the next record.

#### Migration execution in CI (2026-12-25): **CONDITIONAL EXEMPTION, prerequisites outstanding**

*Formal decision of the project owner, 2026-12-25.* Migration execution is limited to CI-created disposable PostgreSQL test clusters, under every condition below.

**When it applies**

1. The exemption becomes effective only when this decision is documented, approved and merged into `main`. Until then, migration execution stays **NOT AUTHORIZED** everywhere, including CI. *Update: merged on 2026-12-25 with pull request #6 (`3e8dcd2`), so this condition is met. Condition 2 is not: all four technical prerequisites are outstanding, and no migration may run.*
2. **The merge alone permits no migration.** Even then, migration execution stays prohibited until every technical prerequisite below is implemented and independently verified.

**Where it applies**

| Environment | Migration execution |
|---|---|
| Qualifying cluster of the CI job `database-tests` | Only under this decision |
| Any database on a developer's machine, even with the same cluster name | **NOT AUTHORIZED** |
| The Compose database of the CI `stack` job | **NOT AUTHORIZED** |
| Staging and production | **NOT AUTHORIZED** |

- **Migration execution** means Alembic `upgrade`, `downgrade` and `stamp`, with identical restrictions.
- **Qualifying cluster:** created by a CI job; reports `cluster_name` = `nexus-disposable-test`; contains only test data; is discarded when its CI job ends; and passes technical verification beyond its name.
- **Migrations covered:** test-only and future Phase 2 migrations. `0001` is covered only as a prerequisite when an empty database is upgraded to one of these; it is not authorized to run by itself. The existing gates of each Phase 2 migration still apply.
- **CI job:** the separate job `database-tests`, with its own qualifying cluster, is the only job that may execute migrations. The Compose profile `migrations` is not used for this exemption.

**Technical prerequisites**

1. **Safeguard:** it verifies both the CI execution environment and the qualifying disposable database. Both checks must pass before migration execution. Migration tests refuse to execute outside CI.
2. **Migration `lock_timeout`,** as already approved (ADR-005 §2.6): 2 seconds, transaction-local, set before Alembic accesses its version table, no automatic retry.
3. **P2-1:** the comparison of database objects and privileges.
4. **The `database-tests` job,** with its own qualifying cluster and the pull-request rules below.

**Verification in two stages**

- **Stage 1:** the `lock_timeout` and P2-1 are verified without executing `upgrade`, `downgrade` or `stamp`. The evidence is independently reviewed. *Update, 2026-12-28 (SOLO-1, above): the project owner makes this review personally, and then records acceptance or rejection as a separate step.* *Update, 2026-12-29 (project owner; order: 04:33 UTC, made exact at 05:00 UTC): Stage 1 cannot be accepted or pass while decision D-22b (catalog access of `nexus_migrator`) is Conditional. Order: (1) the required qualifying Stage 1 CI evidence, including S1-13 and S1-19; (2) the independent manifest reproduction (T-8); (3) the owner review of the reproduced manifest and the resolution of findings; (4) the explicit owner decision on D-22b; (5) the separate formal acceptance of Stage 1. Neither of the last two implies the other ([P2-1-CONSOLIDATED-OWNER-DECISIONS](decisions/P2-1-CONSOLIDATED-OWNER-DECISIONS.md) §5.3.1).* *Update, 2026-12-29 (project owner, 11:03 UTC; L-4): Stage 1 acceptance requires that D-22b is explicitly approved; that it is no longer Conditional is not enough. After a material change, the earlier CI, T-8 and owner-review evidence is historical only, and the complete order is repeated on one new commit (same document, §5.3.2).*
- **Stage 2:** only after Stage 1 passes, and with every other prerequisite independently verified, may migration-dependent CI tests execute. They are the first migrations executed under this decision.

**Pull requests and `main`**

| CI run | Migration tests |
|---|---|
| Trusted pull request: its source branch belongs to `246Vansh/nexus`, including branches created by automation or bots | May run. `database-tests` becomes a required check once the job exists |
| Push to `main` after a merge | May run, under the same prerequisites and restrictions. `database-tests` becomes a required check once the job exists |
| Pull request from a fork: not trusted | Must not run, unless a safe execution policy is approved separately |

**Exception for pull requests from forks**

- Isolation and authorization tests that require a migrated database may be skipped, because migration tests do not run there. This is a narrow exception to the "never skippable" rule in [TESTING](TESTING.md) §13.
- All other applicable isolation and authorization tests stay mandatory wherever they can run without migrations.
- A skipped migration job is not a failed required check. The pull request may merge if all other required CI checks pass.
- A skipped test is never represented as passed.

**Unresolved, not part of this decision:** where test-only migrations are stored. This is a technical matter for separate review.

**Unchanged:** local development, staging and production stay excluded. P2-2 stays in force: hostile-object tests never run against a shared database. Risks 29 and 30 (ADR-005 §5) stay **Open**. No Phase 2 exit criterion is closed or changed, and no unrelated implementation is authorized.

#### `OQ-30` values (2026-12-25): `OQ-30` is **Closed** as a design decision

*Formal decisions of the project owner, 2026-12-25.*

| Value | Decision | First dependent step |
|---|---|---|
| Authorized send-generation limit | **3** per outbox event | `outbox_events` migration (`CHECK`) |
| Delivery window | **72 hours** | `outbox_events` migration (delete guard); `mail_prepare` |
| `auth_tokens` retention | **168 hours** (7 days) | `auth_tokens` migration (delete guard) |
| Completed outbox-event retention | **720 hours** (30 days). Email events: from `mail_completed_at`. Non-email events: from `completed_at`, a new general timestamp. Both are generated by the database and immutable; the application cannot set, backdate or change them | `outbox_events` migration (timestamps); clean-up job |
| Permanently failed outbox-event retention | **720 hours** (30 days), no separate value, from `failed_at`, which the database generates and which is immutable and cannot be backdated by the application | `outbox_events` migration (timestamp); clean-up job |
| Permanent failure | When the retries are exhausted or the 72-hour window ends, whichever comes first; a definitive, non-retryable provider rejection fails immediately. It creates no send generation | Relay; mailer |
| Outbox lease duration | **120 seconds** | `mail_prepare` |
| Provider hard timeout and mailer clean-up margin | **90 seconds** and **15 seconds**; together 105 seconds, which leaves 15 seconds of the lease | Mailer |
| Relay redispatch limit | At most **8** retries per outbox event, in addition to the initial dispatch, which is not a retry; a retry creates no send generation | Relay |
| Redispatch interval | Initially **30 seconds**, multiplier **2×**, jitter **±20%**, at most **15 minutes**; always inside the delivery window | Relay |
| Token lifetimes | Email verification **24 hours**; password reset **30 minutes**; invitation **72 hours** | Services that create the tokens |
| Resend rate limits, per rolling 24 hours | Invitation **3** sends per invitee per tenant; email verification **3** per account; password reset **3** per account. The initial send counts; a redispatch does not | Resend services |
| Token-key rotation | Every **90 days**; immediately on suspected compromise | Token-key registry |
| PostgreSQL `statement_timeout` | `nexus_app` default and API transactions **5 seconds**; ordinary worker transactions **30 seconds**, set transaction-locally so that a pooled connection cannot leak it; relay and mailer **30 seconds**; migrations and maintenance may have separately reviewed exceptions | Role settings; worker transactions |
| PostgreSQL `lock_timeout` | API **3 seconds** (Batch 3; 5 seconds before); ordinary workers (transaction-local), the relay and the mailer **5 seconds**; migrations **2 seconds**, transaction-local *(project owner, 2026-12-25; ADR-005 §2.6)*; same exceptions | Role settings; worker transactions; migration transactions |
| PostgreSQL `idle_in_transaction_session_timeout` | **60 seconds**; same exceptions | Cluster setting |
| Celery task limits | Soft **120 seconds**, hard **180 seconds** | Worker configuration |
| Celery visibility timeout | **240 seconds**; exceeds the hard task limit (180) and the lease plus the provider timeout (210) | Worker configuration |

**Retention and `OQ-11`:** no automated deletion or purge of any Phase 2 data runs before `OQ-11` is resolved and retention is authorized. A later change of a retention value needs a reviewed migration.

**Values still missing:** none that this review found. Every value listed for `OQ-30` in [PROJECT_REQUIREMENTS](PROJECT_REQUIREMENTS.md) §6 or assigned to it by ADR-005 is in the table. The project owner closed `OQ-30` on 2026-12-25 as a design decision.

**Implementation status of these values (2026-12-25, updated 2026-12-28):**

- **Implemented and tested in the cluster bootstrap:** the role defaults for `statement_timeout` and `lock_timeout` of `nexus_app`, the relay and the mailer. The local stack sets `idle_in_transaction_session_timeout` for the cluster, and the bootstrap checks it.
- **Migration `lock_timeout`:** status under Q1 Step 1, above.
- **Not implemented:** every other value in the table, including the transaction-local worker timeouts.

**Outbox terminal states (Batch 1, project owner, 2026-12-25).** Specified in ADR-005 §2.8.3 and §2.8.8.1:

- **1.1** A dedicated `failed_at` column. Permanent failure and successful completion exclude each other.
- **1.2** `completed_at` and `failed_at` are recorded only through narrowly scoped privileged functions; the relay has no direct `UPDATE` on them. A non-email event is completed when the relay has successfully published it.
- **1.3** Retries are exhausted only after the last retry's waiting period, if the event is still incomplete and has no live lease.
- **1.4** A dedicated `mail_mark_failed` function with its own owner role, an authorized-attempt check and fixed reason codes.
- **1.5** Failure is terminal. Late success reports are rejected and logged. Failure is not proof that the provider did not deliver the message.
- **1.6** The non-login owner of `mail_record_token` has column-level `SELECT` on only `invitations.tenant_id` and `outbox_events.tenant_id`; tenant identifiers are never exposed.
- `nexus_app` cannot insert `mail_completed_at`, `completed_at`, `failed_at` or `failure_code`.

**`OQ-37` is Closed as a design decision** (project owner, 2026-12-25): the functions, owner roles, privileges and `failure_code` are specified in ADR-005 §2.8.8.1. The `outbox_events` and mail-function migrations must follow that specification.

**Batch 2 and earlier approvals (project owner, 2026-12-25):**

- **`auth_consume_token`:** contract approved, with the disabled-user check inside the function (ADR-005 §2.8.8.2).
- **`OQ-36`:** a status change by a privileged action during acceptance is accepted, without extra locks; every later request enforces the current status.
- **ADR-005 risk 2:** resolved for the API case only. P2-11 (workers), P2-7 (savepoints) and `OQ-22` (concurrent resolvers) stay required.
- **A1:** three sequential, independent transactions (ADR-005 §2.7). **A4:** tenant slugs are immutable in the MVP. **ADR-006:** accepted within its verified §2.2 scope, UUIDv7 also for `tenants.id`.
- **Lock waits** longer than the `lock_timeout` (API 3 seconds; ordinary workers, the relay and the mailer 5 seconds) are retried by the API, ordinary workers, the relay and the mailer. Migrations are the exception: 2 seconds, with no automatic retry (ADR-005 §2.6).

**`global_security_events` (Batch 3, project owner, 2026-12-25):** a dedicated privileged writer function with its own owner role, forced RLS, an append-only guard for every role and 12 months provisional retention are decided, with the event types, fields, transaction rules and writer access ([DATABASE_DESIGN](DATABASE_DESIGN.md) §4.6.1). The key-compromise procedure is in ADR-005 §2.8.8.5.

**Batch 4 (project owner, 2026-12-25):** session and sign-in rules (ADR-003 §2.10); `TENANT_HEADER_NOT_ALLOWED` and the schema marking of tenant-less fields (ADR-004 §2.1); member removal, return and Owner protection, and unique emails (DATABASE_DESIGN §4.2, §4.4). Editing tenant settings is deferred to Phase 3. Tenant deletion and disabling users are not part of Phase 2.

**Batch 5 (project owner, 2026-12-25):**

- **Relay:** a standalone process that checks every 2 seconds.
- **Alerts:** structured logs and counters with fixed codes; a real alert channel before production.
- **Mail:** Python's built-in SMTP and email modules behind a small provider interface; no new dependency.
- **`OQ-31`:** the project owner supplies trial accounts and test mailboxes during Phase 2; gateways that cannot be tested are listed as unverified. This blocks Phase 2 exit.
- **Reviewers (P2-12):** changed as listed below. *Superseded by SOLO-1 (above).*
- **Unchanged:** the SQLAlchemy restriction keeps its approved G1 scope, and `auth_consume_token` stays outside the ADR-005 acceptance scope.

**Closed as design decisions (project owner, 2026-12-25):** A5-1, A5-2, A5-4, A5-5, `OQ-30`, `OQ-36`, `OQ-37`. **Still Open:** `OQ-35`, only for a possible future reader. Closed does not mean implemented or tested.

**Final readiness decisions (project owner, 2026-12-25):**

- **G1:** the `OQ-26` security review is signed off for the MVP and `OQ-26` is **Closed** (ADR-003 §2.11). The risk of denied sign-in for a chosen account is accepted, not eliminated.
- **G2:** tenant role permissions ([SYSTEM_ARCHITECTURE](SYSTEM_ARCHITECTURE.md) §7.1).
- **G3:** four fixed reason codes for failed sign-ins ([DATABASE_DESIGN](DATABASE_DESIGN.md) §4.6.1).
- **G4:** `audit_events` is a plain, non-partitioned table in Phase 2.
- **G5:** reserved tenant slugs (DATABASE_DESIGN §4.1).
- **Confirmed:** the four owner-role names, `global_security_event_record` and its refusal of key-compromise events, no foreign key on `global_security_events.user_id`, and no `INSERT` of `failure_code` for `nexus_app`.
- **Application schema:** named `nexus` (ADR-005 §2.1).
- **Bootstrap roles and databases:** explicit `INHERIT` for the three runtime roles, which belong to no role; `PUBLIC` loses `CONNECT` and `TEMPORARY` on `postgres`, `template1` and `template0` (ADR-005 §2.1).

These decisions do not authorize Phase 2.

#### Phase 1: **CLOSED** (2026-12-24)

*Formal decision of the project owner, 2026-12-24.* Phase 1 is complete: every exit criterion is met (evidence in the Phase 1 section). It was merged to `main` through pull request #1 (merge commit `d27c2db`).

- **CI on the pull request:** run [51599576741](https://github.com/246Vansh/nexus/actions/runs/51599576741), commit `4535efb`. The `backend`, `frontend` and `stack` jobs passed. In `frontend`, the five ADR-002 gates passed in order: Prettier → ESLint → type check → Vitest → Playwright with axe.
- **CI on `main` after the merge:** run [51604802352](https://github.com/246Vansh/nexus/actions/runs/51604802352), commit `d27c2db`. All three jobs passed.
- **Merge blocking:** the active ruleset `main-protection` requires a pull request and the `backend`, `frontend` and `stack` checks. *Limits: its bypass list was not visible to the audit, and a branch does not have to be up to date with `main` before merging.*

**This does not authorize Phase 2** and closes no other decision. Every item marked Open, Proposed or Deferred keeps that status; ADR-006 stays **Proposed**.

#### Phase 1: **AUTHORIZED** (2026-12-24)

*Formal decision of the project owner, 2026-12-24.* Phase 1 is authorized as the **empty-project foundation only**: repository layout, backend and frontend skeletons, Docker, CI and CSP checks, and these foundation items of the Phase 1 section: Celery worker and beat containers, the empty Alembic baseline, the `ping` schema, README and onboarding guide, and the G2 reassessment. **Phase 2, business features and domain tables are not authorized.**

| # | Decision |
|---|---|
| 1 | ADR-006 stays **Proposed**. UUIDv7 stays conditionally selected; the choice for `tenants.id` is deferred. Recording the ADR-006 outcome **moves from the Phase 1 exit criteria to before the first Phase 2 migration**. *Update, 2026-12-25: outcome recorded; ADR-006 accepted within its verified §2.2 scope, UUIDv7 also for `tenants.id`* |
| 2 | **Approved dependencies:** Uvicorn, `pytest-asyncio`, `@pinia/nuxt`, `@tailwindcss/vite`. `pytest-asyncio` replaces the proposed AnyIO plugin |
| 3 | **Exact pins:** the versions of the 2026-12-22 smoke run, including SQLAlchemy 2.0.59 and TypeScript 6.0.3. Any other version needs the project owner's approval |
| 4 | **Celery typing:** a Mypy ignore limited to the `celery` modules; `celery-types` is not added. *Limitation: everything imported from Celery is untyped (`Any`), so calls into it are not type-checked* |
| 5 | **CI platform:** GitHub Actions |
| 6 | **`httpx2` 2.18.2 is approved for API tests only** (project owner, 2026-12-24, after the compatibility check). Use in production application code needs a separate approval. Exact versions: [TESTING](TESTING.md) §14 |
| 6a | **The lint restrictions are approved** (project owner, 2026-12-24): `v-html` is blocked, and `localStorage`/`sessionStorage` are allowed only in `app/utils/browserStorage.ts`. `frontend/tests/unit/lintRules.test.ts` proves them |
| 7 | Image digest pinning and coverage tooling stay **Open**. |

#### Documentation baseline: **APPROVED** (2026-12-24)

*Formal decision of the project owner, 2026-12-24.* The 8 documents in `docs/` that were marked Draft (PROJECT_REQUIREMENTS, SYSTEM_ARCHITECTURE, DATABASE_DESIGN, GRAPHQL_ARCHITECTURE, SECURITY, TENANT_ISOLATION, TESTING and this roadmap) are approved, as of commit `22452b7`, as the Phase 1 baseline. Items marked Open, Proposed or Deferred keep that status. **This does not authorize Phase 1**, which is a separate project-owner decision *(made later the same day, above)*.

#### G1 — Decisions and toolchain: **PASSED** (2026-12-22)

**G1 verification part and gate decision** *(formal decision of the project owner, 2026-12-22)*. **G1 is PASSED.** This passes gate G1 only; it does not authorize Phase 1, which remains a separate project-owner decision.

- **Proof threshold (`OD-5`), decided by the project owner 2026-12-22:** each library and tool must install on the accepted runtime **and** pass a smoke test that exercises it once. Per-library full test suites are not required for G1.
- **Evidence:** an isolated run outside the repository, in Docker containers on WSL, on 2026-12-22 (archive `Documents\Nexus-Evidence\2026-12-22-g1\`, `SUMMARY.md`, `SHA256SUMS`). No repository file was changed by the run.
- **(b) accepted, nothing pinned:** pulled by exact tag: `python:3.14.11-slim-trixie`, `postgres:18.7-trixie`. Pulled by floating tag, with the version read from the image: Node.js 26.15.1, Redis 8.2.13 (no `-trixie` Redis variant exists; the exact tag `8.2.13-bookworm` is in the registry list of 2026-12-21), Mailpit v1.35.1. Digests recorded. PostgreSQL 18.7 ≥ 18.7; Psycopg 3.3.10 ≥ 3.2.10. The pins themselves are written into the repository files in Phase 1.
- **(a) accepted at the `OD-5` threshold; the Mypy check did not pass:** on Python 3.14.11: SQLAlchemy 2.0.59 (sync and async, within the `>=2.0,<2.1` restriction) with Psycopg 3.3.10 against PostgreSQL 18.7 including `uuidv7()`, Pydantic 2.14.4, `pydantic-settings` 2.16.4, FastAPI 0.168.4, Strawberry 0.348.0, Uvicorn 0.58.0, Alembic 1.20.1 (baseline upgrade on PostgreSQL 18.7), Celery 5.7.0 with a worker task through Redis 8.2.13, Ruff 0.17.8, Mypy 2.5.0 (ran, logged as `FAIL`), Pytest 9.2.0 with pytest-asyncio 1.5.0, uv 0.14.0. On Node.js 26.15.1: pnpm 12.30.1, Nuxt 4.7.1, Vue 3.5.48, Pinia, Tailwind 4.3.5, and every ADR-002 §2.3 tool (`@nuxt/eslint` with ESLint 10.17.0, Prettier 3.10.3, `vue-tsc` 3.4.4, Vitest 5.1.2, `@nuxt/test-utils` 4.5.0, `@vue/test-utils` 2.6.0, `@axe-core/playwright` 4.14.1 with Playwright 1.66.1): install, format check, lint, strict typecheck, Vitest, build and SSR serve pass; Playwright and axe were only loaded.
- **Carried into Phase 1 (findings of the run):** (1) TypeScript must be pinned to 6.x: TypeScript 7.1.2 breaks typescript-eslint and `vue-tsc`. (2) Mypy needs the `pydantic.mypy` plugin; Celery ships no type information, so `celery-types` (new dependency, needs project-owner approval) or a per-module ignore is required. (3) Starlette now flags `httpx` with `TestClient` as deprecated in favour of `httpx2`; this feeds the `httpx` decision (`OD-7`, [TESTING](TESTING.md) §14). (4) ADR-002 conditional dependencies: ESLint as a separate package and `happy-dom` are required; `eslint-config-prettier` is not needed with the default `@nuxt/eslint` configuration. (5) pnpm 12 requires `esbuild` to be allow-listed for build scripts. (6) The `postgres:18.7-trixie` digest has changed upstream since the G2 prototype pinned it (P-1). (7) Psycopg async tests run on Linux/WSL, not native Windows. The ADR-006 final outcome stays a Phase 1 item *(moved 2026-12-24 to before the first Phase 2 migration)*.
- **Source of this decision** *(recorded 2026-12-24)*: the project owner's reply "yes" on 2026-12-22 to the question whether to record G1 as PASSED, and the `OD-5` answer "Install + smoke test" of the same day (Claude Code session `5c1f0d09`).
- **Owner confirmation, 2026-12-24:** the project owner confirms that G1 is passed at the `OD-5` install-and-smoke threshold, and records that **the original approval was based on an incomplete summary**. That summary said that all checks passed. It named two Mypy settings to fix, but not the logged `FAIL mypy`, nor that some images were pulled by floating tags.
- **Evidence limitations** *(recorded 2026-12-24; known to the project owner at the 2026-12-24 confirmation; the Phase 1 results that answer them are in the Phase 1 section)*:
  - **Mypy:** `python/result.txt` records `FAIL mypy`, with 2 errors on the smoke code (no type information for Celery; `pydantic-settings` without the Mypy plugin). Mypy ran on Python 3.14.11, but **its check did not pass**, and no clean run is preserved. The archive's `SUMMARY.md` heading "all checks PASS" overstates this.
  - **Image tags:** Python and PostgreSQL were pulled by exact tag. Node.js, Redis and Mailpit were pulled by floating tags (`26-trixie-slim`, `8.2-bookworm`, `latest`), and the version was read from the image. The exact tags `node:26.15.1-trixie-slim` and Mailpit `v1.35.1` have not been resolved by name. **No image is pinned for the product.** Only the G2 prototype's `compose.yaml` pins one: an earlier build of PostgreSQL 18.7.
  - **Frontend:** in this run Playwright and axe were only loaded; no browser test ran, and the build was SSR. Browser and axe tests and an SPA build passed on 2026-12-21, on Node.js 26.13.1 (archive `2026-12-21\g1-p4-frontend\`).
  - **Not covered:** the project CSP check, the Compose stack and CI (Phase 1). `argon2-cffi` was checked on 2026-12-21 only.
  - **No approval by use:** `pytest-asyncio`, Uvicorn, `httpx` for ASGI tests and `happy-dom` were used in the smoke run. Their use there approves nothing.

*Before 2026-12-22 the record read:* G1 — **NOT PASSED** — runtime versions and Psycopg 3 driver accepted, `pydantic-settings` approved, ADR-001 accepted within its §10.1 scope (2026-12-19).

*The records below are dated 2026-12-19; later updates in them are marked with their date. Their statements that G1 is not passed and that its verification part is open describe that date; the 2026-12-22 decision above now applies. Phase 1 was authorized on 2026-12-24, above.*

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
| Decision part: ADR-002 accepted | **Met** — Accepted by the project owner, 2026-12-19, strictly within ADR-002 §6.1 scope and exclusions (above); state of the §6.2 items: ADR-002 §6.2 |
| Verification part (a): toolchain compatibility with these versions (including `pydantic-settings` on Python 3.14.11) | **Accepted** at the `OD-5` threshold by project-owner decision, 2026-12-22, confirmed 2026-12-24. The Mypy check is logged as `FAIL` and stays open for Phase 1 (limitations above). *Closed in Phase 1, 2026-12-24: strict Mypy passes locally and in CI* |
| Verification part (b): exact container patch tags exist and are pinned, PostgreSQL ≥ 18.7, Psycopg ≥ 3.2.10 | **Accepted for G1** by project-owner decision, 2026-12-22, confirmed 2026-12-24. **Not pinned.** Open for Phase 1: resolving the exact Node.js and Mailpit tags by name, and writing every exact pin into repository files. *Image tags closed in Phase 1, 2026-12-24: the Node.js and Mailpit tags resolve by name, and every image in use is pinned by exact patch tag* |
| ADR-006 UUIDv7 selection | **Owner decision made (2026-12-19)** — UUIDv7 selected subject to ADR-006 §2.2; Python and PostgreSQL UUIDv7 capability checks passed; rest of the toolchain smoke-checked 2026-12-22. *Update, 2026-12-25:* **ADR-006 is accepted within its verified §2.2 scope**, with UUIDv7 also for `tenants.id` and the fallback conditions in force |

**Preserved:** every Phase 1 compatibility and verification requirement (G1 row of §1; Phase 1 "G1 verification" and exit criteria), including the ADR-002 §6.2 verification items, the `httpx` approval check and the reassessment of G2 evidence against these versions required by the G1/G2 sequencing deviation (below). If any compatibility check fails, the affected version is changed by amending ADR-001 §2.1; each such change requires the project owner's approval, recorded in ADR-001 §2.1 (ADR-001 §10). The Redis licence stays with gate G8 (`OQ-27`). The Celery Redis transport was verified in the isolated G1 scratchpad using Celery 5.7.0 and Redis 8.2.3; a worker task round-trip succeeded and evidence is preserved outside the repository. *(2026-12-22: toolchain compatibility with Python 3.14.11 (`OQ-21`) met at the G1 threshold, above.)*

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

- *(Superseded 2026-12-22: ADR-005 §2.1–§2.4 and §2.6–§2.8 accepted by the project owner, ADR-005 §6, scope clarified 2026-12-24: `auth_consume_token` stays **Proposed**; A5-1 to A5-5, §2.5 and the §2.7 mechanism stay **Open**. Update, 2026-12-24: A5-3 is now **Closed**, ADR-005 §6, point 7.)* At the G2 decision: **ADR-005 remained Proposed**, including `auth_consume_token`. Its acceptance (§2.1–§2.4, §2.6–§2.8) is a separate project-owner decision, based on the reviewed SQL and the results, taken before Phase 2 implements the ADR-005 mechanisms; A5-1 to A5-5 (prototype EVIDENCE §14.5) are settled first. ADR-005 §2.5 stays Open (`OQ-22`, gate G3).
- **ADR-003 exceptions:** §2.9 and §2.9.1 (email-link token transport, `OQ-31`) stay **Proposed**; every item marked Open in §2.1–§2.8 or §5 stays Open, including `OQ-26` (session timeouts and `SameSite`, with a security review, before Phase 2 session implementation); SSO, SAML, SCIM and MFA stay **Deferred**.
- **ADR-004 exceptions:** the four gated exceptions in §7.2 stay **Open**, each decided by its stated gate *(update, 2026-12-25: two are decided and user disabling is not part of Phase 2; the order relative to GraphQL parsing stays Open)*; membership caching and SSO/MFA policy enforcement stay **Deferred**; the Group B criteria (§7.4) are not marked met; the dependency on ADR-005 §2.2, §2.3, §2.7 and §2.8.8.4 stands.
- **Prototype conditions and dispositions:** P2-1 to P2-12 (Phase 2, below) and A5-1 to A5-5 stay in force; the Low-finding dispositions (prototype EVIDENCE §14.4), the criterion 11 deviation and the accepted process deviation stand as documented (EVIDENCE §15.1).
- **Open questions:** `OQ-08` (email provider; blocks production sign-up), `OQ-09` (hosting; Argon2id parameter values), `OQ-22` (G3), `OQ-26`, `OQ-30` (before Phase 2 exit; *update, 2026-12-24:* each value before the first migration or constraint that depends on it, §1.1), `OQ-31`, `OQ-33`, `OQ-34` and all others stay at their documented gates.
- **Verification update:** the Celery Redis transport was verified in the isolated G1 scratchpad using Celery 5.7.0 and Redis 8.2.3; a worker task round-trip succeeded, with evidence preserved outside the repository. At the G2 decision, toolchain compatibility with Python 3.14.11 (`OQ-21`) was open at G1; it was met at the G1 threshold on 2026-12-22.
- **Phase 2 is not started** by this decision.

---

## Phase 0 — Documentation and Decisions *(current)*

**Goal:** an agreed, reviewable foundation before any code is written.

- [x] Initial documentation set.
- [x] Architecture review and revision 2 of the documentation (this revision).
- [x] Review and accept ADR-001 and ADR-002 (→ G1 decision part). *Project-owner decisions of 2026-12-19 (§1.1): ADR-001 §2.1 runtime versions accepted; Psycopg 3 accepted as the single PostgreSQL driver, minimum 3.2.10 (ADR-001 §2.1, §6.2); `pydantic-settings` approved as an additional dependency (ADR-001 §5.4); ADR-001 accepted within its §10.1 scope; ADR-002 accepted within its §6.1 scope (ADR-002 §6.4). G1 was not passed at that date; it passed on 2026-12-22 (§1.1). Phase 1 not authorized.*
- [x] Propose runtime versions for `OQ-21`: Python 3.14.11, Node.js 26 LTS, PostgreSQL 18.x, Redis 8.2.x (revision 2.1, [ADR-001](decisions/ADR-001-TECHNOLOGY-SELECTION.md) §2.1).
- [x] Evaluate the ADR-006 condition against them: UUIDv7 is the provisional outcome (revision 2.1).
- [x] Verify the runtime release facts and Psycopg compatibility against official sources (revision 2.2, ADR-001 §2.1).
- [x] Accept the runtime versions (→ G1 decision part). *Accepted by the project owner 2026-12-19: Python 3.14.11, Node.js 26 LTS, PostgreSQL 18.x (minimum 18.7), Redis 8.2.x ([ADR-001](decisions/ADR-001-TECHNOLOGY-SELECTION.md) §2.1; §1.1). G1 passed later, on 2026-12-22.*
- [x] Confirm the remaining toolchain compatibility with the accepted runtime versions (→ G1 verification part). *Done 2026-12-22 by an isolated smoke run; G1 PASSED by project-owner decision (§1.1).*
- [ ] Start the Redis licence review early enough to pass G8 before any commercial deployment (`OQ-27`).
- [x] Review and accept ADR-003 (established decisions, excluding proposed §2.9) and ADR-004 (→ G2). *ADR-003 accepted by the project owner 2026-12-17 (its §6); ADR-004 accepted 2026-12-19 for its established decisions (its §7.5), with the four §7.2 gated exceptions still Open. Neither acceptance passes G2. ADR-005 was accepted separately on 2026-12-22 (scope clarified 2026-12-24, ADR-005 §6), except §2.5, the §2.7 mechanism and `auth_consume_token`.*
- [x] Run the G2 database security prototype and the Celery companion item while ADR-005 is Proposed; then decide on ADR-005 acceptance from the reviewed SQL and the results (→ after G2). Open points to settle first: A5-1 to A5-5 in the prototype's EVIDENCE §14.5. *Prototype and companion item accepted 2026-12-17; G2 passed 2026-12-19 (§1.1). ADR-005 §2.1–§2.4, §2.6–§2.8 accepted by the project owner 2026-12-22, excluding `auth_consume_token` (Proposed), scope clarified 2026-12-24 (ADR-005 §6); A5-1, A5-2, A5-4 and A5-5 stay Open, carried forward as required amendments before Phase 2 implements the affected mechanisms; A5-3 Closed 2026-12-24 (ADR-005 §6, point 7); §2.5 stays Open (G3).*
- [x] Answer the G2 open questions (→ G2). *Answered by the project owner, 2026-12-19: `OQ-13`, `OQ-19` (initial scope), `OQ-23` (`argon2-cffi`; HIBP k-anonymity check, fail closed) and `OQ-25` (Mailpit, development and CI only).*
- [ ] Agree the MVP scope (`OQ-01`) before Phase 5 (→ G5).

**Exit criteria:** G1 passed; all required Phase 0 documents reviewed and approved within their defined scopes; ADR-001 §10.1 and ADR-002 §6.1 owner-accepted scopes formally recorded. Their exclusions and outstanding verification items remain open until separately resolved.

## Phase 1 — Repository and Tooling Foundation

**Gate:** G1.

**Goal:** an empty but production-shaped repository where every quality gate runs, with no business features.

- Monorepo layout: `backend/`, `frontend/`, `docs/`, `infra/`.
- Python project managed by uv; Ruff and Mypy (strict) configured; Pytest with `pytest-asyncio`.
- Nuxt project managed by pnpm (SPA mode, as proposed); TypeScript `strict: true` and `noUncheckedIndexedAccess: true`; Tailwind; Pinia; **@nuxt/eslint, Prettier (sole formatter), Nuxt type checking (`vue-tsc`), Vitest with `@nuxt/test-utils` and `@vue/test-utils`, Playwright with `@axe-core/playwright`** — only the dependencies approved in [ADR-002](decisions/ADR-002-FRONTEND-QUALITY-TOOLING.md) §2.3, within the scope accepted by the project owner under ADR-002 §6.1; exclusions and outstanding verification items remain subject to their existing approvals.
- **Pin runtimes exactly:** Python 3.14.11, Node.js 26 LTS, PostgreSQL 18.x (minimum 18.7, never below) and Redis 8.2.x (the runtime versions accepted by the project owner 2026-12-19, §1.1), each container image pinned to an **exact patch tag** (never `latest` or a bare major tag). The same tags are used locally, in CI and later in production. Pinning by image digest as well is **Open**.
- Docker Compose: PostgreSQL, Redis, API, worker, beat, frontend (all on the pinned tags), and a **same-origin local setup** (reverse proxy or Nuxt dev proxy serving `/`, `/auth/*`, `/graphql` on one origin). Health checks.
- A minimal FastAPI app exposing `/health/live` and `/health/ready`, and a minimal Strawberry schema (`ping`) to prove the wiring.
- Alembic initialized with an empty baseline. **No domain tables.**
- **CSP compatibility check** of the built SPA ([SECURITY](SECURITY.md) §4.2).
- **G1 verification:** toolchain support for Python 3.14.11, Node.js 26 and Redis 8.2 was accepted at the smoke-test threshold on 2026-12-22 (limitations in §1.1); write the exact pins, and close the §1.1 evidence limitations (clean Mypy run, exact Node.js and Mailpit tags, browser tests on the pinned Node.js); confirm whether `httpx` needs approval ([TESTING](TESTING.md) §14).
  - [x] Reassess the G2 database security prototype and Celery companion item evidence against the G1-approved runtime and infrastructure versions before relying on it for the Phase 1/Phase 2 architecture; reassess affected evidence if G1 decisions change the prototype's assumptions (G1/G2 sequencing deviation, §1.1). *Status 2026-12-24: **Done**, accepted by the project owner as supplementary evidence (below). Before that, a full run on Python 3.14.11, SQLAlchemy 2.0.59, Psycopg 3.3.10 and PostgreSQL 18.7 gave 850 passed (571 + 279, two separate databases). Its raw output was not archived, so it is a reported result, not preserved evidence. The 5 Celery companion tests were not part of it. The written reassessment and the decision follow.*
    - **Written reassessment, 2026-12-24** *(accepted with limits, below)*. **What changed since the prototype:** Python 3.14.10 → 3.14.11, SQLAlchemy 2.1.10 → 2.0.59, a newer build of the PostgreSQL 18.7 image, and Pygments 2.21.0 → 2.21.1 (test output only). **Result of a new run** with the pinned versions, each part on its own database: **855 passed** (571 + 279, and the 5 Celery companion tests), no failures. Raw output is preserved outside the repository (`Documents\Nexus-Evidence\2026-12-24-phase1\g2-rerun\`). **Conclusion:** the version changes do not invalidate the G2 evidence. **Limits:** the original full run used `-W error` and this run did not; the original mutation checks, independent reviews, catalog snapshots and server-log checks were not repeated; this covers the prototype's code, not Phase 2 code; it does not decide A5-1 to A5-5, `auth_consume_token` or `OQ-22` (G3).
    - **Acceptance** *(formal decision of the project owner, 2026-12-24)*. The reassessment is accepted as **supplementary evidence** that the G2 prototype remains valid under the updated approved toolchain. **The original G2 result remains PASSED; this is not a new G2 approval.** The acceptance is limited:
      - The 850 database tests and the 5 Celery tests are accepted as reported results, subject to their preserved logs.
      - It does not replace the original G2 evidence, independent security reviews, mutation checks, catalog snapshots, server-log checks or delayed privilege check.
      - Limitation: the run was not repeated with `-W error`.
      - The changes of Python (3.14.10 to 3.14.11), SQLAlchemy (2.1.10 to 2.0.59) and the PostgreSQL image build stay documented, above.
      - It does not close A5-1 to A5-5, `auth_consume_token`, `OQ-22` or any other open security decision.
      - It does not authorize Phase 2.
- CI pipeline: lint, format check, type check (Python and frontend), unit tests, frontend Playwright with axe (the five ADR-002 §2.2 pull-request gates run before merge), build images. The CI platform is **GitHub Actions** (project owner, 2026-12-24).
- `README` and developer onboarding guide (including why ad-hoc SQL sees no rows without `app.tenant_id`).

**Exit criteria:** `docker compose up` gives a healthy stack on one origin, with every image on an exact patch tag; G1 verification recorded (toolchain compatibility); CI is green on an empty project with all five ADR-002 pull-request gates (Prettier → ESLint → type check → Vitest → Playwright with axe; ADR-002 §2.2) configured and operational, every failure blocking the merge; the CSP check passes or its required hashes are documented. *(2026-12-24: the ADR-006 outcome was moved from here to Phase 2 by the project owner, §1.1.)*

**State on 2026-12-24** *(verified locally and in GitHub CI; Phase 1 is **closed**, §1.1)*:

| Exit criterion or task | State |
|---|---|
| Healthy stack on one origin, exact patch tags | **Met**, locally and in the CI `stack` job. The job checks `/` and `/graphql`; forwarding of `/auth/*` was tested locally only. Nuxt's server serves the SPA and forwards `/auth/*` and `/graphql` to the API |
| Exact pins | **Done:** `backend/uv.lock` and `frontend/pnpm-lock.yaml` hold the smoke-run versions, including transitive packages |
| §1.1 limitations | **Closed:** Mypy strict passes; `node:26.15.1-trixie-slim`, `redis:8.2.13-bookworm` and Mailpit `v1.35.1` resolve by exact name; Playwright and axe pass on Node.js 26.15.1. Mailpit is not in the stack yet (Phase 2) |
| Five ADR-002 gates | **Met.** They pass locally and on GitHub, in order (pull-request run [51599576741](https://github.com/246Vansh/nexus/actions/runs/51599576741)). The `main-protection` ruleset blocks a merge when a required check fails (§1.1) |
| CSP check | **Passes in Chromium**, locally and in CI (gate 5). The page has two inline scripts (Nuxt's import map and its runtime configuration). They change with each build, so the server computes their hashes from the page it sends; `unsafe-inline` is not used |
| HTTP client for API tests | **Decided:** `httpx2` 2.18.2, tests only. It works with FastAPI 0.168.4 and Starlette 1.11.2 (REST, GraphQL, lifespan, async client; warnings as errors). Not installed yet: the current tests call the ASGI app through a small helper |
| ESLint rules for ADR-002 §2.1 | **Approved** by the project owner, 2026-12-24. The GraphQL import rule stays deferred (ADR-007, G4) |
| G2 reassessment | **Accepted** by the project owner, 2026-12-24, as supplementary evidence with limits (above). G2 stays PASSED on its original evidence |

## Phase 2 — Identity, Tenancy, Isolation and Worker Core

**Status, work order, exit criteria matrix and open owner decisions:** [PHASE_2_PLAN](PHASE_2_PLAN.md). On 2026-12-28, 0 of 9 exit criteria are met.

**Gate:** G2 — **passed 2026-12-19** by project-owner decision (§1.1). **Phase 2 is AUTHORIZED** (project owner, 2026-12-25, §1.1) and **not complete**. Only the cluster bootstrap (roles, memberships, database access, role timeouts, empty schemas) and Q1 Step 1 (migration `lock_timeout`, refusal of migration commands; accepted with limitations, §1.1) are implemented on `main`. Migration execution is NOT AUTHORIZED in any environment, including CI. The conditional CI exemption has been approved but is not yet usable; its prerequisites and separately authorized safeguards remain outstanding. This includes `0001` (project owner, 2026-12-25, §1.1). There are no Phase 2 tables, functions or policies yet. ADR-005 §2.1–§2.4, §2.6–§2.8 accepted by the project owner 2026-12-22, excluding `auth_consume_token` (adoption and contract decided 2026-12-25), scope clarified 2026-12-24 (ADR-005 §6); A5-1 to A5-5 are **Closed** as design decisions (2026-12-24 and 2026-12-25, documentation only; its implementation and tests remain Phase 2 work). **Blocked by (G2 open questions):** none remain. *This refers only to the open questions gating G2. Separate dependencies still apply within this phase: `OQ-26` blocked session implementation until it was closed on 2026-12-25, `OQ-09` governs the Argon2id parameter values, and `OQ-08` blocks production sign-up and email (see below).* *`OQ-25` answered by the project owner, 2026-12-19: Mailpit as the development and CI mail sink ([TESTING](TESTING.md) §14); the production provider stays `OQ-08`.* *`OQ-23` answered by the project owner, 2026-12-19 ([SECURITY](SECURITY.md) §3); Argon2id parameter values are still tuned against the production hardware (`OQ-09`).* *`OQ-19` (initial scope) answered by the project owner, 2026-12-19; the full audit-log functionality for that scope ([SECURITY](SECURITY.md) §9) is built in this phase.* `OQ-26` no longer blocks session implementation: the project owner signed off the security review on 2026-12-25 (ADR-003 §2.11). **Compliance:** `OQ-11` stays Open until Phase 8 and does not block this phase; until it is decided, Phase 2 makes no unsupported compliance claims and establishes no irreversible retention policies (C3, §1.1).

**Not in this phase** (§1.1): GraphQL tenant-management mutations (Phase 3, C1); production authentication pages (Phase 4, C2) and the production invitation-acceptance page (Phase 4, C9); GraphQL audit queries (C11); product notifications, attachments and exports (Phase 6, C4).

- **Before the first migration:** record the final ADR-006 outcome, including `tenants.id` (moved from Phase 1 by the project owner, 2026-12-24, §1.1).
- **Before each migration or database constraint that depends on an `OQ-30` value:** that value is decided by the project owner (2026-12-24, §1.1). No placeholder values.
- Tables: `tenants`, `users`, `user_credentials`, `sessions`, `auth_tokens`, `tenant_memberships`, `invitations`, `audit_events`, `outbox_events`; and `global_security_events` (design approved 2026-12-25, [DATABASE_DESIGN](DATABASE_DESIGN.md) §4.6.1).
- Cluster bootstrap, by the cluster administrator: the `nexus_meta` schema for Alembic's migration version table, owned by `nexus_migrator` ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.1). *(2026-12-25)* The bootstrap also revokes `CONNECT` and `TEMPORARY` from `PUBLIC` on `postgres`, `template1` and `template0` (same section).
- Database roles and grants (`nexus_app`, `nexus_migrator`, `nexus_invitation_lookup`, `nexus_outbox_relay`, `nexus_mailer`, `nexus_mail_prepare_owner`, `nexus_mail_token_owner`, `nexus_mail_complete_owner`, and `nexus_token_consume_owner` for `auth_consume_token`, adopted and contract approved 2026-12-25; and, 2026-12-25, `nexus_outbox_complete_owner`, `nexus_outbox_fail_owner`, `nexus_mail_fail_owner`, `nexus_security_event_owner`), with the outbox least-privilege policies, the mail functions and the [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.8.4 privilege matrix; RLS with `NULLIF`-safe policies and `FORCE`; `member_self_read`; the secured invitation lookup function ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md)).
- Engines and sessions: API engine in lifespan; `after_begin` context hook; lazy connection; timeouts per role; connection budget documented.
- Tenant resolution with `X-Nexus-Tenant` UUID and per-request membership verification ([ADR-004](decisions/ADR-004-TENANT-RESOLUTION.md)); ORM tenant filter.
- Authentication through REST `/auth/*`: register, verify email, login, logout, logout-all, password reset, password change; Argon2id; PostgreSQL sessions; `__Host-` cookie; CSRF middleware ([ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md)).
- Transaction ownership for REST handlers and jobs ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.7).
- **Moved from Phase 6 (confirmed by the project owner, 2026-12-24, C4, §1.1):** Celery foundation — worker engine created after fork, `TenantTask`/`PlatformTask`, **transactional outbox and relay**, and the **email-delivery worker** (`nexus_mailer` role, mail `SECURITY DEFINER` functions, token keys) sending verification, reset and invitation emails to the development mail sink (Mailpit, `OQ-25`; SMTP with STARTTLS required) ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.2–§2.8.3). Relay and email-delivery worker are **two separate processes** (`OQ-28`, agreed in revision 2.3). `OQ-30`: values decided on 2026-12-25 are listed in §1.1. The terminal-state functions follow ADR-005 §2.8.8.1 (`OQ-37`, closed).
- **Conditions from the G2 prototype** (2026-12-16; IDs from the prototype's EVIDENCE §14.5):
  - **P2-1:** compare the list of objects, privileges, owners, `SECURITY DEFINER` flags, role attributes, RLS flags, policies and triggers with the specification inside the migration transaction, **before commit**, and roll back on any difference; any tool that transfers ownership has an equivalent of the prototype's SEC-L4 gate; that gate's default-privilege rule exempts roles that cannot create a schema, and indexes and statistics that reference user-defined functions are rejected (project owner, 2026-12-25, §1.1). *(2026-12-28)* Role inventory and the boundary with the bootstrap: D-11a and D-11b, §1.1. *(2026-12-29)* Formal comparison evidence only after package BP: P-1 to P-5, §1.1. *(2026-12-30)* Privileges stored in `pg_init_privs`: design approved, N3-1 to N3-8; not implemented, and implementation and validation are not authorized ([P2-1-CONSOLIDATED-OWNER-DECISIONS](decisions/P2-1-CONSOLIDATED-OWNER-DECISIONS.md) §5.10).
  - **P2-2:** tests that plant hostile objects never run against a shared database.
  - **P2-3:** before the mailer is deployed: `track_functions = 'pl'` with its call-count monitoring and alert ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.3, control 6); an alert on a purpose mismatch; a length limit on the worker ID. Before production deployment: the message ID rule checked against the chosen provider; development and CI may use Mailpit without this check (C10, §1.1).
  - **P2-4:** the operator cancellation runs as a role that is not a superuser.
  - **P2-5:** invitation acceptance is tested end to end, with two callers at once; it checks `expires_at` and `token_expires_at` and repeats every check, including tenant status, user status and the verified email ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.4, §2.8.2 f); the client gets one uniform response. *Phase 2 proves this at the service level, including one uniform service result; Phase 3 verifies the client response through GraphQL (C5, §1.1).*
  - **P2-6:** timeouts for `nexus_app`; role settings checked at application start; default rights such as large objects reviewed; the reserved-slug list enforced, which the database does not do.
  - **P2-7:** the new test suite covers the gaps that the prototype's reviews found: context carry-over of `app.user_id`, failed transactions and savepoints; `pg_parameter_acl`; supersession and resend during each mail and consumption call; lock order of `mail_mark_sent` and `auth_consume_token`; every purpose; both sides of each limit; an event and its token record always committed together; deletion of a session past its absolute limit only; writes through `member_self_read`; the table owner under RLS with rows present; an absent context set to an empty string; no override of the role by connection arguments; redelivery of a completed event after its lease ended; a contended claim under REPEATABLE READ; a resend that does not renew its expiry (refused if that expiry has passed, allowed if it is still in the future; ADR-005 §2.8.5.5); expiry tests that first prove the record is still valid; a check that every new column of a guarded table has a guard decision; inserts without a tenant context, and concurrent requests of two tenants on a small pool; context after a worker task that fails; the invitation lookup with several hashes stored and inside another tenant's context.
  - **P2-8:** every `DELETE` grant on a tenant table states its reason in the migration.
  - **P2-9:** before password reset is public, an unknown reset hash must not read all of `auth_tokens`, with a query plan as proof; *(2026-12-25)* also a query plan for a valid password reset, which uses the index on `user_id`.
  - **P2-10:** the relay's initial dispatch is tested with `FOR UPDATE SKIP LOCKED` and two relays.
  - **P2-11:** the `after_begin` hook is tested on a synchronous worker `Session`.
  - **P2-12:** each task has a fresh implementer. The project owner personally reviews all work, including SQL, grants, authentication and mail (SOLO-1, §1.1). *Superseded rule of the project owner, 2026-12-25, kept as history: two independent reviewers for SQL, grants, authentication and mail; one reviewer for other work.*
- Tenant RBAC (tenant level).
- **The isolation test harness is built here, before any domain feature exists**, running as `nexus_app`: catalog checks, RLS-without-ORM, connection-pool reuse, invitation lookup, job isolation ([TESTING](TESTING.md) §5).

**Exit criteria:**

1. The isolation suite is green and **runs as `nexus_app`** (the role-assertion fixture is active).
2. Pool-reuse tests pass on a single-connection pool, including commit-then-continue and reconnect.
3. Through REST `/auth/*`: a user can register, verify email (via the mail sink) and sign in; sign-out and "log out everywhere" revoke sessions. GraphQL tenant-management mutations are excluded: creating a tenant, inviting a member who accepts, and switching tenants are tested through the API in Phase 3 (C1, §1.1). In this phase, service-level integration tests on real PostgreSQL with RLS prove those operations, including P2-5 (C5, §1.1).
4. A deactivated membership is refused on the next request. *Proven here by service-level integration tests, with each request as its own unit of work; repeated through GraphQL in Phase 3 (C5, §1.1).*
5. Outbox events are written in the business transaction and dispatched by the relay running as `nexus_outbox_relay`; `nexus_app` cannot read them; payloads contain no tokens.
6. Retrying an invitation, verification or reset email (including after a lost provider acknowledgement and across a key rotation) produces the same token and no extra valid token; HMAC test vectors pass; `nexus_mailer` has no table privileges; the eight mail-function controls are verified; simultaneous-consumption and compromised-key-invalidation integration tests pass; *(2.4)* the mail delivery protocol tests pass ([TESTING](TESTING.md) §10); *(2.5)* the delivery-protocol security-review tests pass, and email-client/gateway preservation of URL fragments is verified for `OQ-31` (or the fallback is adopted by amendment); *(2.6)* the role-versus-operation catalog and privilege tests pass, and the ADR-003 §2.9.1 verification report (real delivery path, using candidate-provider trial accounts from the `OQ-08` evaluation, and test-only HTML fixtures or a dedicated test harness as the landing pages, C2, §1.1) is recorded; for invitation links it covers every §2.9.1 check except consumption through the link itself, and exactly-once consumption of invitation tokens is proven at the service level; the report states that end-to-end invitation-link verification is not complete until Phase 3 (C7, §1.1) ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.2–§2.8.3).
7. `EXPLAIN` confirms the RLS predicate uses tenant-leading indexes.
8. **Audit logging** (C11, §1.1; `OQ-19`, [SECURITY](SECURITY.md) §9, [DATABASE_DESIGN](DATABASE_DESIGN.md) §4.6), proven by service-level and database tests. Every event on the `OQ-19` list whose operation exists in this phase is recorded when the operation runs, in the table that C13 and C14 (§1.1) assign.

   **Tenant-scoped `audit_events`,** tested as `nexus_app`:
   - records are tenant-isolated: under RLS, no tenant context reads or writes another tenant's records;
   - records are append-only at the database boundary: `nexus_app` has `INSERT` and `SELECT` only, and its `UPDATE`, `DELETE` and `TRUNCATE` fail with a privilege error; no other runtime role has any privilege on the table;
   - the service layer lets only an Owner or Admin read audit records, and only those of their own tenant; Members, Guests, non-members and deactivated members are denied.

   **`global_security_events`** (C12 to C14 and C16, §1.1):
   - the required events without verified tenant context are recorded, including failed sign-ins, and the records are append-only;
   - **no runtime reader is approved, and no runtime role may write directly** (C16; writing goes only through the approved function, 2026-12-25). Tests prove that no runtime role has any access beyond what the project owner has approved, and that tenant Owners and Admins cannot read the records;
   - tests may inspect the records through a test-only privileged connection, in isolated test environments only and never in production. That connection is not a runtime role and approves no reader.

   **Not met yet.** The design of `global_security_events` is approved (2026-12-25, [DATABASE_DESIGN](DATABASE_DESIGN.md) §4.6.1). **This criterion stays unmet, and Phase 2 audit logging is not complete, until it is implemented and tested.** The no-reader policy (C16) is sufficient for the migration and for this criterion. Whether a reader should ever be approved is tracked in `OQ-35`.
9. **Tenant RBAC** (C11, §1.1; [SYSTEM_ARCHITECTURE](SYSTEM_ARCHITECTURE.md) §7, [SECURITY](SECURITY.md) §5): for every tenant-level operation built in this phase, service-level tests on real PostgreSQL with RLS check each tenant role (Owner, Admin, Member, Guest) as allowed or denied against the approved permissions (SYSTEM_ARCHITECTURE §7.1) and the permission map in code. The service layer denies by default; only an Owner can raise a role to Owner or Admin; removing the last Owner is blocked; a lowered role takes effect on the next request; a role in one tenant gives no access in another, which RLS also enforces.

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

**Exit criteria:** Phase 2 platform operations exposed through GraphQL, including the tenant-management mutations deferred from Phase 2 (C1, §1.1): through the API, a signed-in user can create a tenant, invite a member who accepts, and switch tenants; a deactivated membership is refused on the next request, and invitation acceptance gives the client one uniform response (P2-5), both verified through GraphQL (C5, §1.1); an actual invitation link, opened from a delivered email, is consumed exactly once through the GraphQL invitation-acceptance mutation (the landing page may be a test-only fixture or a dedicated harness, C9), and the result is added to the ADR-003 §2.9.1 evidence for `OQ-31` (C7, §1.1); the client-facing tenant-resolution responses, including missing-header handling and tenant-less field marking, are verified (ADR-004 §7.4; C8, §1.1); transaction tests prove no committed writes with error payloads and no success after a failed commit; concurrency tests for the chosen strategy pass; operation and authorization matrices complete; query-count tests in place.

## Phase 4 — Frontend Shell

**Gate:** G4. **Blocked by:** `OQ-04` (rendering mode), `OQ-24` (headless UI library).

- Authentication pages (calling REST `/auth/*`), the production invitation-acceptance page (calling the GraphQL invitation-acceptance mutation; C9, §1.1), the tenant switcher, the application layout, route guards.
- GraphQL client per [ADR-007](decisions/ADR-007-GRAPHQL-CLIENT.md): one factory, typed operations, trusted-documents manifest.
- **Tenant switch creates a fresh GraphQL client and cache and resets every tenant-scoped Pinia store.**
- Session store; error handling.
- Vitest unit and component tests; Playwright: sign in, switch tenant (two tenants in two browser contexts), sign out; axe checks.

**Exit criteria:** Playwright and axe green; no tenant A data visible after switching to tenant B (including late responses); production build sends only trusted documents and the API rejects unknown hashes; the email-link landing-page checks ([ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md) §2.9.1, [TESTING](TESTING.md) §12) pass on the production authentication pages and the production invitation-acceptance page, for the token transport then in force (`OQ-31`; C6 and C9, §1.1).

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
