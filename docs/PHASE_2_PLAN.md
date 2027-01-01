# Nexus — Phase 2 Plan and Status

| | |
|---|---|
| **Status** | Status record and **proposed** work order. It authorizes nothing itself. The only owner decisions recorded here are the one on the dependencies of package 11 (§3), the acceptance of Q1 Step 1 (§2.1), whose authoritative record is in the roadmap, §1.1, and the limited authorization of package 1, whose authoritative record is [P2-1-CONSOLIDATED-OWNER-DECISIONS](decisions/P2-1-CONSOLIDATED-OWNER-DECISIONS.md) §5.9. Package BP (§3) comes from the owner decision P-5, recorded in [P2-1-CONSOLIDATED-OWNER-DECISIONS](decisions/P2-1-CONSOLIDATED-OWNER-DECISIONS.md) §5.7.4. Phase 2 is authorized ([DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md) §1.1) and **not complete** |
| **State as of** | 2026-12-30 for the decisions N3-1 to N3-8 only (design, not implemented); otherwise 2026-12-29, `main` at `8d94699`, and the code of package 1 as written on that day, not merged; with the owner decisions D-11 (2026-12-28) and P-1 to P-5 (2026-12-29), and the decisions of 2026-12-29 on D-22b: access design, closure criteria and place in the Stage 1 order; and L-1 (version-table states), L-4 (evidence policy) and D-28a to D-28g (PostgreSQL image digest), also of 2026-12-29. D-22b stays **Conditional**. The current state of Q1 Step 1 is recorded in the roadmap, §1.1 |
| **Related** | [DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md) (authoritative for gates, scope and exit criteria), [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md), [TESTING](TESTING.md) |

> **Exit criteria met: 0 of 9. Stage 1: NOT PASSED. Migration execution: NOT AUTHORIZED everywhere,** including `0001` and CI.

If this document and the roadmap or an ADR differ, the roadmap or the ADR applies.

**Status words**

| Word | Meaning |
|---|---|
| COMPLETE | The implementation and its required evidence exist |
| VERIFIED | The required technical verification has passed |
| OWNER ACCEPTED | The project owner has explicitly accepted the result |
| DOCUMENTED | The requirements are recorded; nothing is implemented |
| OPEN | Work or a decision is outstanding |
| BLOCKED | A prerequisite or an authorization is missing |

---

## 1. Architecture decisions

"Decided" below never means implemented or tested.

| Subject | Classification | State and remaining work |
|---|---|---|
| ADR-001, ADR-002 | Owner-approved, within their §10.1 and §6.1 scopes | Nothing for Phase 2 |
| ADR-003 (authentication, sessions) | Owner-approved: §2.1–§2.8, §2.10, §2.11. **Proposed:** §2.9 | §2.9 waits for the `OQ-31` evidence |
| ADR-004 (tenant resolution) | Owner-approved: §7.5 scope. Of the four §7.2 exceptions, two are decided, user disabling is outside Phase 2, and one is **Open** | Order relative to GraphQL parsing: before Phase 3 |
| ADR-005 (RLS, sessions, outbox) | Owner-approved: §2.1–§2.4, §2.6–§2.8. `auth_consume_token` was adopted by a separate decision, outside that acceptance. **Open:** §2.5 and the GraphQL mechanism of §2.7 (`OQ-22`, G3). **Proposed:** §2.1.1 | Phase 2 needs neither open item: its REST handlers and tasks have their own owners in §2.7. |
| ADR-006 (UUIDv7) | Owner-approved within §2.2, also for `tenants.id`. Python and PostgreSQL capability technically verified at G1 | Fallback conditions stay in force |
| A5-1 to A5-5 | Owner-approved; all **Closed** as design decisions | DOCUMENTED. Proof: work packages 4 to 10 |
| `OQ-30` values, `OQ-36`, `OQ-37` | Owner-approved; **Closed** as design decisions | On `main`: the role timeouts, the cluster idle timeout and the migration `lock_timeout` (Q1 Step 1, accepted with limitations, merged with pull request #9; roadmap §1.1). Nothing else is implemented |
| Invitation lifecycle | Owner-approved (ADR-005 §2.4, §2.8.2, §2.8.5.5; A5-2, A5-3) | DOCUMENTED. End to end only in Phase 3 (C7) |
| Outbox, relay, mail protocol | Owner-approved (ADR-005 §2.8). Relay and mailer are two processes | DOCUMENTED. The G2 prototype proves the database part on its own schema only |
| Tenant RBAC, audit events | Owner-approved ([SYSTEM_ARCHITECTURE](SYSTEM_ARCHITECTURE.md) §7.1; [DATABASE_DESIGN](DATABASE_DESIGN.md) §4.6) | DOCUMENTED |
| `OQ-33` RLS on `users` and `tenants` | **Open** for later phases. Owner-approved: not in Phase 2 | No Phase 2 work. ADR-005 risk 27 stays |
| `OQ-34` invitation consumption in a function | **Open** for later phases. Owner-approved: the service consumes in Phase 2 | No Phase 2 work |
| `OQ-31` token in the URL fragment | **Proposed** | Blocks exit criterion 6. Needs trial accounts and mailboxes from the owner |
| `OQ-35` reader of `global_security_events` | **Open**, for a possible future reader only | Blocks nothing in Phase 2 |
| `OQ-08`, `OQ-09`, `OQ-11` | **Open** | No production email, hosting, purge or compliance claim before they are decided |
| `OQ-27` / gate G8, Redis licence | **Open** | See section 2. Blocks commercial deployment, not Phase 2 |
| Two-reviewer rule (P2-12) | **Superseded** by SOLO-1 | SOLO-1 in force since pull request #7 |

## 2. Infrastructure completion matrix

| Component | Current implementation | Existing evidence | Status | Remaining work and acceptance criteria | Depends on | Authorization required |
|---|---|---|---|---|---|---|
| **Cluster bootstrap:** 13 roles, memberships, database access, role timeouts | `backend/bootstrap/`, on `main` since `6c1c4b8` | CI runs [51768465291](https://github.com/246Vansh/nexus/actions/runs/51768465291) and [52265797115](https://github.com/246Vansh/nexus/actions/runs/52265797115), including `test_bootstrap.py` | **VERIFIED in CI** for its present scope. Not COMPLETE | Risks 29 and 30 (ADR-005 §5) remain OPEN. Package BP, the complete bootstrap part of D-11a and D-11b, before formal P2-1 comparison evidence. Decided, not implemented ([P2-1-CONSOLIDATED-OWNER-DECISIONS](decisions/P2-1-CONSOLIDATED-OWNER-DECISIONS.md) §5.7) | Decision on risk 30; package BP | Risk 30: owner decision, then implementation, if any. D-11 and package BP: **separate**, not given |
| **Schema separation:** `nexus`, `nexus_meta` | Both created empty, owned by `nexus_migrator` | As above | **VERIFIED in CI**, empty only | `USAGE`, tables, grants, RLS: by migrations. Default privileges: by the bootstrap (D-11b, 2026-12-28; not implemented) | Migration execution; for default privileges, package BP | Each migration; package BP: **separate**, not given |
| **PostgreSQL security defaults** | `PUBLIC` loses `CONNECT` and `TEMPORARY` on the other databases and everything on `nexus`; no `CREATE` on `public` | As above | **VERIFIED in CI**, bootstrap part | Default function `EXECUTE`, large-object rights and start-up check of role settings (P2-6); `track_functions = 'pl'` with an alert (P2-3) | Packages 4, 5, 8 | Phase 2 implementation |
| **Connection and transaction timeouts** | Role defaults for `nexus_app`, relay, mailer; cluster idle timeout 60 s | As above | Partly implemented | Transaction-local worker timeouts; Celery limits 120/180 s and visibility 240 s. Accepted when tests read each effective value | Packages 5, 7 | Phase 2 implementation |
| **Migration `lock_timeout` and guard (Q1 Step 1)** | Accepted; on `main` since `9310e08` (pull request #9); state in the roadmap, §1.1. `env.py`, `platform/db/migrations.py`, tests, two comments in the bootstrap | Author's local runs: 20 guard tests passed; every one of 11 deliberate breakages was detected. Hashes of the five files equalled the archived ones before the merge. CI runs [52285037634](https://github.com/246Vansh/nexus/actions/runs/52285037634) (pull request) and [52285393065](https://github.com/246Vansh/nexus/actions/runs/52285393065) (`main`): all 118 database tests passed, including these 20. CI does not run the deliberate breakages | **OWNER ACCEPTED with limitations**, 2026-12-28 (§2.1). Not VERIFIED | Stage 1 | — | As package 2 |
| **Alembic configuration** | Version table in `nexus_meta`; offline mode refused; empty `0001` | `test_version_table.py`, in CI | **VERIFIED in CI** for `alembic current` | Behaviour with real revisions | Stage 2 | Migration execution |
| **Migration execution restriction** | The rule in the roadmap, §1.1, and the Compose profile. Step 1 adds a refusal of every command not marked read-only, in every environment including CI | As Step 1 | Rule in force. The refusal has the state of Step 1 | As Step 1 | — | Owner |
| **Q1 CI exemption** | Decision only, on `main` since `3e8dcd2` | — | DOCUMENTED, **not yet usable**. The merge condition is met; **all four technical prerequisites are outstanding** | Safeguard, verified `lock_timeout`, P2-1, job `database-tests` | Packages BP and 1 to 3 | Per prerequisite |
| **P2-1 comparison** | Written: guard, catalog inventory, expected states and comparison, in `backend/src/nexus/platform/db/`. Not connected to `env.py`; no comparison can pass yet. Approved rules and open decisions: [P2-1-CONSOLIDATED-OWNER-DECISIONS](decisions/P2-1-CONSOLIDATED-OWNER-DECISIONS.md). The role inventory (D-11a) is decided; its facts are not yet verified. The design for `pg_init_privs` (N3-1 to N3-8) is approved since 2026-12-30, not implemented (§5.10 of the same record) | Static checks and tests without a database. The three database test modules of package 1 passed one limited local run on PostgreSQL 18.7, 2026-12-29: 114 passed, none failed (§5.9 of the same record). This is neither acceptance of package 1 nor Stage 1 evidence | **BLOCKED** | Connection to `env.py`; Stage 1 CI evidence, independent manifest reproduction (T-8), owner review and resolution of findings, explicit owner approval of D-22b, separate owner acceptance | Package 0; for formal comparison evidence, package BP and the verification of its facts (§3) | **Package 1: AUTHORIZED WITH LIMITS**, 2026-12-29 ([P2-1-CONSOLIDATED-OWNER-DECISIONS](decisions/P2-1-CONSOLIDATED-OWNER-DECISIONS.md) §5.9): no connection to `env.py`. Of the database tests, only the limited local run was authorized, separately. Everything else: **separate**, not given |
| **Job `database-tests`** | None | — | **BLOCKED** | Own qualifying cluster; not run for forks; required check | Q1 safeguard | Owner |
| **Docker Compose stack** | PostgreSQL, Redis, bootstrap, API, worker, beat, frontend; one published port, on localhost | CI job `stack`, runs above | **VERIFIED in CI** for the empty project | Mailpit with STARTTLS; relay and mailer services. Image digests: **Open** (roadmap §1.1); the preparation gate of the PostgreSQL digest (D-28) must pass before the implementation of package BP starts | Packages 7, 8 | With each package |
| **Redis** | `redis:8.2.13-bookworm`, broker only, no password, not published | CI job `stack` | **VERIFIED in CI** as local broker | Rate limits (package 9). Licence: gate **G8 OPEN**, no review recorded | `OQ-27` | Legal review by a qualified person, before any commercial deployment |
| **Backend CI** | Ruff, Mypy strict, tests, database tests on a disposable cluster | Runs above | **VERIFIED** | Isolation suite; `database-tests` | Package 3 | — |
| **Frontend CI** | The five ADR-002 gates | Runs above | **VERIFIED** | Nothing for Phase 2 except landing-page fixtures for `OQ-31` | Package 11 | — |
| **API engine** | Engine with pre-ping only | Readiness check in the CI job `stack` | Foundation only | Sessions, tenant context, ORM filter, pool budget | Package 5 | Phase 2 implementation |
| **Celery** | App without tasks; JSON only; empty beat schedule | CI job `stack` | Foundation only | Engine after fork, task base classes, limits, relay | Package 7 | Phase 2 implementation |

### 2.1 Accepted limitations of Q1 Step 1

**Q1 Step 1: ACCEPTED WITH LIMITATIONS — 2026-12-28** (project owner; roadmap §1.1). Merged into `main` on 2026-12-28 with pull request #9 (`9310e08`).

- `default_transaction_read_only` protects by default against accidental writes. **It is not a write barrier that cannot be bypassed:** code can switch it off, and it does not prevent every possible database write operation.
- The refusal trusts Alembic's `dont_mutate` mark, which is not proof.
- `autocommit_block()` does not receive the transaction-local 2-second `lock_timeout`. It remains unsuitable for migration execution under the current implementation. The unbounded lock wait must be resolved before Stage 2 permits migration execution. Independently of that, it remains refused unless separately approved (project owner, 2026-12-25, rule A-13). This is a requirement: the current `env.py` does not yet implement a specific refusal for it.
- `upgrade`, `downgrade` and `stamp` remain refused in every environment, including CI. The conditional CI exemption is not yet usable, and its approval does not itself authorize migration execution.
- Step 1 does not implement the disposable-cluster safeguard of the CI exemption. The CI-only execution path requires package 3, which needs its own authorization.
- The evidence is the author's own. It is not an independent verification. *Update, 2026-12-28: CI has since run the same 20 tests, and they passed (section 2). This does not replace the Stage 1 verification.*
- Acceptance of Step 1 passes no part of Stage 1 and no exit criterion. The P2-1 comparison is outstanding, and risks 29 and 30 stay **Open**.

## 3. Work packages in dependency order

The order is a proposal, subject to the owner's decision on the dependencies of package 11, recorded below. Phase 2 is authorized as a whole, but **each package marked "separate" needs its own authorization**, and no migration runs before package 3 is finished.

```mermaid
flowchart LR
    W0[0 Merge docs<br/>and Step 1] --> W1[1 Build P2-1]
    W0 --> BP[BP Bootstrap<br/>prerequisite]
    BP --> W2[2 Pass Stage 1]
    W1 --> W2
    W2 --> W3[3 Safeguard,<br/>CI job]
    W3 --> W4[4 Platform schema]
    W4 --> W5[5 Sessions and<br/>isolation harness]
    W5 --> W6[6 Audit]
    W5 --> W7[7 Outbox and Celery]
    W7 --> W8[8 Mail]
    W6 --> W9[9 Identity]
    W8 --> W9
    W9 --> W10[10 Tenancy, RBAC,<br/>invitations]
    W9 --> W11[11 Email-link<br/>verification]
    W10 --> W12[12 Exit review]
    W11 --> W12
```

| # | Package | Content | Before it can start | Acceptance criteria and evidence | Authorization |
|---|---|---|---|---|---|
| **0** | Baseline | This documentation; Q1 Step 1 | — | Owner review recorded; both merged; CI green | Owner merges |
| **1** | Build P2-1 | The comparison of database objects and privileges that the roadmap requires (P2-1, §1.1), and its tests | Package 0; D-11a (decided 2026-12-28) | Code and tests exist; Ruff and Mypy pass. **Passes nothing by itself** | **Authorized with limits**, 2026-12-29 ([P2-1-CONSOLIDATED-OWNER-DECISIONS](decisions/P2-1-CONSOLIDATED-OWNER-DECISIONS.md) §5.9). One limited PostgreSQL validation was authorized separately and completed on 2026-12-29. Further database tests, any broader execution and the connection to `env.py`: **separate**, not given |
| **BP** *(owner decision P-5, 2026-12-29)* | Bootstrap prerequisite | The complete bootstrap part of D-11a and D-11b: provenance on first and later runs, administrator and role inventory, the exact default-privilege entry, the boundary with P2-1 inside `nexus`, later runs after migrations have created objects, refusal of an old `public.alembic_version`, fail-closed records ([P2-1-CONSOLIDATED-OWNER-DECISIONS](decisions/P2-1-CONSOLIDATED-OWNER-DECISIONS.md) §5.7.4). No Phase 2 tables or services and no migration execution | Passed first: the preparation gate of D-28, with the digest values independently verified, approved, pinned and verified again after pinning, and the owner's record that the gate passed (D-28g, §5.8.1 there). Full verification of D-28 (S1-18) comes after this package. Resolved first: the ctime experiment and the interface through which P2-1 verifies the record | Implemented; tests for first and later runs pass. The facts of step 4 below are verified after it | **Separate**, not given. The experiment, the digest retrieval and verification, and the digest pin also need their own |
| **2** | Pass Stage 1 | Verification of the `lock_timeout` and P2-1 without executing `upgrade`, `downgrade` or `stamp` (roadmap §1.1), with qualifying CI evidence that includes S1-13 and S1-19 → independent manifest reproduction (T-8) → owner review of the reproduced manifest and resolution of findings → owner decision on D-22b → separate owner acceptance. Neither of the last two implies the other ([P2-1-CONSOLIDATED-OWNER-DECISIONS](decisions/P2-1-CONSOLIDATED-OWNER-DECISIONS.md) §5.3.1). After a material change, all of this is repeated (L-4d, §5.3.2 there) | Package 1. Formal P2-1 comparison evidence: also steps 1 to 4 of the order below | Evidence complete; D-22b explicitly approved (L-4a); separate records of reproduction (T-8), review, D-22b decision and acceptance (SOLO-1) | **Separate**; owner acts personally |
| **3** | Open the CI path | Q1 safeguard; job `database-tests` with its own qualifying cluster (roadmap §1.1, prerequisites 1 and 4) | Stage 1 passed; storage of test-only migrations decided | Safeguard refuses outside CI and on any other cluster; every Q1 prerequisite independently verified | **Separate** |
| **4** | Platform schema | Migrations for the ten platform tables with constraints, indexes, grants, RLS, guards and functions (ADR-005 §2.8.8.4) | Package 3; section 5, question 5; `OQ-30` values (decided); D-11b, through package BP | Upgrade, one step down and up; P2-1 comparison before commit; catalog, privilege and guard tests ([TESTING](TESTING.md) §5); every `DELETE` grant gives its reason (P2-8) | Per migration |
| **5** | Sessions and isolation harness | `after_begin` context hook (API and worker, P2-11), ORM tenant filter, start-up check of roles (P2-6), harness running as `nexus_app` | Package 4 | Exit criterion 2; `EXPLAIN` for criterion 7; the harness and its first cases for criterion 1, which packages 7 (job isolation) and 10 (invitation lookup) complete | Phase 2 implementation |
| **6** | Audit | `audit_events` service; `global_security_event_record` writer | Package 5 | Database part of exit criterion 8 | Phase 2 implementation |
| **7** | Outbox and Celery | Engine after fork, `TenantTask` and `PlatformTask`, relay, terminal states | Package 5 | Exit criterion 5; job-isolation cases of criterion 1; two relays with `SKIP LOCKED` (P2-10); context after a failed task (P2-7) | Phase 2 implementation |
| **8** | Mail | Token derivation and keys, mail functions, mailer, Mailpit with STARTTLS, monitoring (P2-3), operator cancellation (P2-4), key-compromise procedure | Package 7 | Mail part of exit criterion 6: retries, mail functions, delivery protocol, HMAC vectors; interleaving and lock-order tests (P2-7) | Phase 2 implementation |
| **9** | Identity | REST `/auth/*`, `argon2-cffi`, breached-password check, sessions, cookie, CSRF, rate limits | Packages 6, 8; initial Argon2id values | Exit criterion 3, REST part; consumption of verification and reset tokens for criterion 6; query plans of P2-9 | Phase 2 implementation. `argon2-cffi` and `httpx` (breached-password check only) are approved, not installed |
| **10** | Tenancy | Tenant resolution, tenant creation with reserved slugs, memberships, RBAC, invitations | Package 9 | Exit criteria 3 (service part), 4, 8, 9; invitation-lookup cases of criterion 1; exactly-once invitation consumption for criterion 6; P2-5 with two callers at once | Phase 2 implementation |
| **11** | Email links | ADR-003 §2.9.1 report on real delivery paths with test-only landing pages | Packages 8 and 9 (owner decision below); trial accounts and mailboxes | Report recorded; `OQ-31` stays Proposed until Phase 3 | Owner supplies accounts |
| **12** | Exit review | All nine criteria with evidence | Packages 5 to 11 | Owner review, then separate owner acceptance | Owner |

**Order of package BP and P2-1** *(project owner, 2026-12-29)*: (1) D-28 digest design and preparation gate, passed before the implementation of package BP starts (D-28e; pass criteria: D-28g); (2) the ctime experiment and the P2-1 interface resolved; (3) package BP complete; (4) OID 10, the administrator's attributes, the predefined roles and the catalog access of `nexus_migrator` verified on a fresh project cluster; (5) formal P2-1 comparison evidence, in the qualifying Stage 1 CI run. Steps 1 and 4 are preparation, not formal Stage 1 evidence. S1-18 (digest and manifest) and S1-19 (catalog access) stay complete Stage 1 tests and run in full in step 5. Package 1 may be authorized separately and earlier; its results before step 5 are not formal evidence. Within step 1: digest retrieval and independent verification, owner approval of the exact values, separately authorized pinning, post-pinning verification, and the owner's record of the result (D-28g). Step 1 does not depend on the observer experiment or on S1-18. Nothing in this order is authorized. Details: [P2-1-CONSOLIDATED-OWNER-DECISIONS](decisions/P2-1-CONSOLIDATED-OWNER-DECISIONS.md) §5.7.4 and §5.8.1.

**Dependencies of package 11** *(project owner, 2026-12-28; package dependencies only)*:

- Package 11 depends on packages 8 and 9. Its scope includes the checks of verification and reset links from real emails, including exactly-once token consumption through the actual `/auth/*` endpoints (ADR-003 §2.9.1).
- It may use test invitation records for the invitation-link checks. Package 10 is not a prerequisite solely for creating them, and keeps its own invitation service and service-level consumption tests.
- This authorizes no implementation and no migration execution, and changes no acceptance criterion and no Phase 2 scope. The rest of the order stays a proposal.

**Independent of migrations:** parts of packages 8 and 9 need no table: HMAC derivation with its test vectors, password hashing and the breached-password check, CSRF middleware, and the Mailpit service. The Phase 2 authorization requires the order of the roadmap (§1.1). Building these parts earlier, during packages 1 to 3, would need an explicit exception by the owner (section 5, question 6).

**Conditions of the G2 prototype:** P2-1 → packages 1 to 3; P2-2 → all; P2-3, P2-4 → 8; P2-5 → 10; P2-6 → 4, 5, 10; P2-7 → 5, 7 to 10; P2-8 → 4; P2-9 → 4, 9; P2-10 → 7; P2-11 → 5; P2-12 → all.

## 4. Exit criteria matrix

The complete text of each criterion is in the roadmap, Phase 2. **None is met.** The G2 prototype supports the design of criteria 1, 2, 5 and 6, but it tested its own schema and counts for none of them.

| # | Criterion | Status | Implementation needed | Tests and evidence needed | Prerequisites |
|---|---|---|---|---|---|
| 1 | Isolation suite green, as `nexus_app` | **BLOCKED** | Packages 4, 5, 7, 10 | TESTING §5 in `database-tests`, with the role assertion active | Migration execution |
| 2 | Pool-reuse tests on one connection | **BLOCKED** | Package 5 | TESTING §5.3: commit then continue; reconnect | Migration execution |
| 3 | Register, verify, sign in, sign out; tenant operations at service level | **BLOCKED** | Packages 8 to 10 | REST tests through Mailpit; service tests on real PostgreSQL with RLS, including P2-5 | Harness of package 5; criterion 5; the mail part of 6 |
| 4 | Deactivated membership refused on the next request | **BLOCKED** | Package 10 | Service tests, each request its own unit of work | Harness of package 5 |
| 5 | Outbox written in the business transaction, dispatched by the relay | **BLOCKED** | Package 7 | Atomicity; `nexus_app` cannot read events; no token in a payload; two relays | Migration execution |
| 6 | Email retries, token rules, mail functions, delivery protocol, link report | **BLOCKED** | Packages 8, 9, 10, 11 | TESTING §10 and §5.5; HMAC vectors; key rotation and compromise; ADR-003 §2.9.1 report | Criterion 5; trial accounts from the owner |
| 7 | `EXPLAIN` shows tenant-leading indexes under RLS | **BLOCKED** | Packages 4, 5 | Recorded query plans | Migration execution |
| 8 | Audit logging in both tables | **BLOCKED** | Packages 6, 9, 10 | Isolation, append-only and reader tests; every `OQ-19` event whose operation exists; no runtime reader or direct writer | Harness of package 5 |
| 9 | Tenant RBAC | **BLOCKED** | Package 10 | Every operation for each role, allowed or denied; last Owner; lowered role; no cross-tenant effect | Harness of package 5 |

## 5. Owner decision register

Only questions that the owner must answer. Recommendations are not decisions.

### 5.1 Needed now

| # | Decision | Options and consequences | Recommendation |
|---|---|---|---|
| 1 | **Step 1:** merge it? | **Done, 2026-12-28:** merged with pull request #9 (`9310e08`). The row stays so that the numbers of the other questions do not change | — |
| 2 | **Package 1:** authorize the implementation of P2-1? | **Done, 2026-12-29:** authorized with limits ([P2-1-CONSOLIDATED-OWNER-DECISIONS](decisions/P2-1-CONSOLIDATED-OWNER-DECISIONS.md) §5.9). One limited PostgreSQL validation was authorized separately and completed on the same day. Still separate, and not authorized: further database tests, any broader execution and its connection to `env.py`. The row stays so that the numbers of the other questions do not change | — |
| 11 | **Package BP and its preparation:** authorize the D-28 digest retrieval and verification, the D-28 digest pin with its post-pinning verification, the ctime experiment, the design of the P2-1 interface, and then the package? Each separately | *Yes:* the way to formal P2-1 comparison evidence. *No:* Stage 1 cannot pass | None recorded here |
| 12 | **Rest of D-11b:** which package contains it? | **Done, 2026-12-29:** package BP. The row stays so that the numbers of the other questions do not change | — |
| 13 | **N3-1 to N3-8, open authorizations:** (a) authorize the implementation? (b) separately, authorize the runtime validation N3-G1 to N3-G5? | **Only the design is approved,** 2026-12-30 ([P2-1-CONSOLIDATED-OWNER-DECISIONS](decisions/P2-1-CONSOLIDATED-OWNER-DECISIONS.md) §5.10). **Neither (a) nor (b) is authorized,** and one does not imply the other. *Until (a):* the comparison does not read the stored initial privileges, and finding N3 stays open. *Until (b):* nothing shows that the rules work on a real cluster | None recorded here |

### 5.2 Needed before package 3 or 4

| # | Decision | Options and consequences | Recommendation | Before |
|---|---|---|---|---|
| 3 | **Q1 safeguard:** authorize its design and implementation? The roadmap requires it to verify both the CI execution environment and the qualifying disposable database (§1.1, prerequisite 1) | *Yes:* one of the four technical prerequisites can be built. *No:* no migration can run, in CI or elsewhere | None recorded here | Package 3 |
| 4 | **Test-only migrations:** where are they stored? | Unresolved in the roadmap (§1.1), which leaves it to a separate technical review | None recorded here | Package 3 |
| 5 | **Risks 29 and 30:** what closes them, and do they block the first migration or only production? | *Refuse unknown superusers with an allow-list:* finds risk 29 at each bootstrap; the list must fit the hosting (`OQ-09`). *Accept as limits:* nothing to build; an unknown superuser bypasses every control. Risk 30 has never been reproduced or ruled out. *Decided on 2026-12-28 (D-11a): the bootstrap, on every invocation, and P2-1 independently refuse unknown superusers, by an allow-list. Not implemented; risk 29 stays Open. The rest of this question is open* | Risk 29: decided, see left. For risk 30, one test on a disposable cluster before deciding | Package 4 |

### 5.3 Can be answered in parallel

| # | Decision | Options and consequences | Recommendation | Before |
|---|---|---|---|---|
| 6 | **Parallel work:** grant an explicit exception to the roadmap's order, so that the parts without tables may start during packages 1 to 3? Without it, they may not | *Exception:* shortens Phase 2; more review work at once for one reviewer. *No exception:* the roadmap's order applies unchanged | None; the present order stands until you decide | — |
| 7 | **Local databases:** will the Compose database ever be migrated? Today it is excluded | *Stays excluded:* `/auth/*` cannot run on a developer's machine or in the CI job `stack`, and the real-worker tests of TESTING §10 have no tables. *Separate approval after Stage 2:* the normal local workflow returns | Decide after Stage 2 has passed; plan package 9 with it | Package 7 |
| 8 | **Argon2id values** for development and CI. The final values wait for `OQ-09` | *Library defaults:* no tuning now. *Own values:* need a measurement on unknown hardware | Library defaults, marked as provisional | Package 9 |
| 9 | **`OQ-31`:** which candidate email providers and test mailboxes will you supply? | Without them, exit criterion 6 cannot be met | Collect them early; it takes time outside the project | Package 11 |
| 10 | **G8, Redis licence:** who makes the legal review, and does it cover development and CI too? | No technical option replaces the review. A late answer can delay the beta or force a replacement of Redis | Start it during Phase 2. No legal conclusion is drawn here | Commercial deployment |

**Not needed now:** `OQ-22` (G3), `OQ-33`, `OQ-34`, `OQ-35`.

## 6. Gates

| Gate | State |
|---|---|
| G1, G2 | **PASSED** (2026-12-22, 2026-12-19) |
| Stage 1 of the migration verification | **NOT PASSED**. Cannot pass unless D-22b is explicitly approved; it is **Conditional** |
| Stage 2 | **BLOCKED** by Stage 1 and the other Q1 prerequisites |
| Phase 2 exit | **NOT PASSED**, 0 of 9 |
| G3 | **OPEN**, needed before Phase 3 |
| G8 | **OPEN**, needed before any commercial deployment |
