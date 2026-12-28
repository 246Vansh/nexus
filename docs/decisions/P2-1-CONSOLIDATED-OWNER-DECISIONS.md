# P2-1: Consolidated Owner Decisions

| | |
|---|---|
| **Status** | Record of project-owner decisions on the P2-1 comparison and the migration contract. Once merged into `main`, it governs the owner decisions that it explicitly records in sections 2 and 5; see section 1, Authority |
| **Date** | 2026-12-28. The decisions date from 2026-12-25 to 2026-12-28 |
| **Related** | [ADR-005](ADR-005-RLS-AND-DATABASE-SESSIONS.md) §6, point 13; [DEVELOPMENT_ROADMAP](../DEVELOPMENT_ROADMAP.md) §1.1 and Phase 2, P2-1; [PHASE_2_PLAN](../PHASE_2_PLAN.md); [TESTING](../TESTING.md) §9 |

> **Stage 1: NOT PASSED. Migration execution: NOT AUTHORIZED everywhere,** including `0001` and CI. Risks 29 and 30 (ADR-005 §5) are **Open**.
>
> This record authorizes no implementation, test change, test run or migration, and passes no gate. P2-1 is not implemented.

## 1. Purpose, authority and evidence

- **Purpose:** the project owner decided to record these rules in a separate document linked from ADR-005 (D-14), and authorized adding it on 2026-12-28.
- **Authority:** once merged into `main`, this record governs the owner decisions that it explicitly records in sections 2 and 5, and nothing else. ADR-005 and the roadmap stay authoritative for their own subjects: ADR-005 for, among others, the `lock_timeout`, roles, grants and policies; the roadmap (§1.1) for gates, migration authorization, the CI exemption and SOLO-1, and for implementation status. Sections 3 and 4 only point to them. If an apparent conflict arises, the project owner resolves it; this record does not silently override ADR-005 or the roadmap on subjects outside its defined authority.
- **Evidence of approval:** the owner's own messages in the working sessions, cited by date and time (UTC). They are not in the repository. AI reviews and design drafts are not evidence of approval.
- **Design documents:** revision 11, kept outside the repository in the owner's evidence archive, folder `2026-12-28-p2-1-design-rev-11`. They are drafts. Their details bind only as far as a decision below adopts them. *Contract* and *specification* below mean `1-MIGRATION-CONTRACT.md` and `2-P2-1-COMPARISON-SPECIFICATION.md` there.
- Quoted text is the owner's own. Everything else is explanation.

## 2. Migration rules A-1 to A-14

All are approved. No approval of a rule means that it is implemented or verified.

| ID | Approved text | Approval evidence (UTC; 2026-12-25 unless stated) |
|---|---|---|
| **A-1** | "Unexpected COMMIT/ROLLBACK prevention is mandatory, including for CI disposable clusters." | 13:16, owner decision |
| **A-2** | "Prevent hidden COMMIT/ROLLBACK through migration SQL and normal SQLAlchemy/Psycopg commit/rollback calls." | 13:22, owner decision |
| **A-3** | "Use this exact SQL first-word allowlist: CREATE, ALTER, DROP, GRANT, REVOKE, COMMENT, INSERT, UPDATE, DELETE, SELECT, WITH, DO." "All other first words are refused unless separately approved." | 13:22, owner decision; list confirmed 13:52 |
| **A-4** | "Deliberate Python bypasses and additional database connections are prohibited by the migration contract and controlled through review." | 13:22, owner decision; confirmed 13:52 |
| **A-5** | "Transaction-ID detection remains a backstop, not the primary safeguard." | 13:22, owner decision; confirmed 13:52 |
| **A-6** | "Ensure a refused statement permanently marks the migration transaction as failed, even if migration code catches the exception." | **Decisive: the owner's explicit confirmation as a standing owner decision, 2026-12-28, 11:53.** Origin of the wording only: a requirement in the scratch guard task, 2026-12-25, 13:22; that task text alone is not the approval |
| **A-7** | "Exactly one database connection is permitted through the dedicated migration engine per migration operation." "SQLAlchemy `invalidate()` permanently fails the operation; reconnection is refused." "Any second connection through that engine is refused." | 13:33, owner decision |
| **A-8** | "Final comparison and commit must use the original guarded connection." | 13:33, owner decision |
| **A-9** | "Independent administrator connections used for test verification remain permitted." | 13:33, owner decision |
| **A-10** | "Migration code must not change transaction settings, even temporarily inside DO blocks or functions." | 13:52, owner decision |
| **A-11** | "Migration code must not suppress or silently handle Python, SQLAlchemy, PostgreSQL or procedural-block errors." | 13:52, owner decision |
| **A-12** | "These two migration-contract restrictions require independent review." This refers to A-10 and A-11. Under SOLO-1, the project owner personally performs this review; a second human reviewer is not required. | 13:52, owner decision |
| **A-13** | "`autocommit_block()` remains refused unless separately approved." | 13:16, owner decision |
| **A-14** | "Permit final commit only after comparison succeeds and all checks pass." | **Decisive: the owner's explicit confirmation as a standing owner decision, 2026-12-28, 11:53.** Origin of the wording only: a correction in the scratch guard task, 2026-12-25, 13:52; that task text alone is not the approval |

**A-13, requirement and implementation:** the approved requirement is that `autocommit_block()` remains refused unless separately approved. **This is not yet enforced in code:** the current `env.py` refuses `upgrade`, `downgrade` and `stamp`, but has no specific refusal of `autocommit_block()`. That refusal belongs to the P2-1 guard, which is not implemented.

## 3. Rules A-15 to A-20: recorded elsewhere

These rules were already in the repository. The source applies, not this summary.

| ID | Rule | Authoritative source |
|---|---|---|
| **A-15** | Migration `lock_timeout`: 2 seconds, transaction-local, no automatic retry | [ADR-005](ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.6; §6, point 11 |
| **A-16** | `upgrade`, `downgrade` and `stamp` have identical restrictions | [Roadmap](../DEVELOPMENT_ROADMAP.md) §1.1, "Migration execution in CI" |
| **A-17** | The comparison runs inside the migration transaction, before commit, and rolls back on any difference | Roadmap, Phase 2, P2-1 |
| **A-18** | A migration that must change a guarded column disables the guard explicitly in its own transaction and re-enables it, with security review | ADR-005 §2.8.6.2, "Migrations" |
| **A-19** | No RLS policy for `nexus_migrator` on the tables of the key-compromise procedure outside an authorized incident | ADR-005 §2.8.8.5 |
| **A-20** | Every `DELETE` grant on a tenant table states its reason in the migration | Roadmap, Phase 2, P2-8 |

## 4. Review rule: SOLO-1

**In force** since pull request #7 (`97fe9e1`, 2026-12-28). The authoritative text is in the roadmap, §1.1. For P2-1 it means:

- The project owner personally reviews code, test results and evidence, and holds final approval. No second human reviewer is required.
- Fresh Claude sessions and other AI reviews are supplementary. They are not independent human approval.
- For Stage 1, owner review and owner acceptance are two separate recorded steps. Review alone never implies acceptance. **Neither has happened.**
- Every technical verification and evidence requirement is unchanged.

SOLO-1 supersedes D-12, N-1 and N-7, which required two independent human reviewers for Stage 1. Only the evidence location proposed in N-1, `docs/reviews/p2-1-stage-1/`, continues to apply, still as a proposal.

## 5. Decisions on the design

### 5.1 Status words and evidence

| Status | Meaning |
|---|---|
| Approved | Decided. Nothing technical is left to verify for the decision itself. A test listed beside it concerns the later implementation, not the approval |
| Approved narrowly | Decided for the stated part only. Verification may still be pending |
| Approved, verification pending | The rule is decided; nobody has shown that it works |
| Conditional | Not in force until its condition is met |
| Rejected, Deferred | Not part of the comparison |
| Superseded | Replaced by a later owner decision; history only |
| Open | No decision |

| Mark | Owner's message (UTC) |
|---|---|
| **P** | 2026-12-25, 17:52: approved **in principle**, "preserving their exact scope and limitations". The message names the decisions by number; their wording is that of design revision 4. Revision 11 has the same wording, apart from status labels and the later decisions recorded here (compared on 2026-12-28) |
| **Q** | 2026-12-25, 18:12: answers to ten questions |
| **N** | 2026-12-26, 14:13: N-1 to N-7 |
| **K-18, K-19** | 2026-12-28, 08:36 and 08:49 |

"S1-" and "S2-0" name planned tests and a planned gate of the revision 11 Stage 1 plan. None has run.

### 5.2 Approved, with limits

| Decision | Status | What is decided | Evidence | Still to verify |
|---|---|---|---|---|
| **D-4** Runtime role can block migrations | Approved narrowly | Option (b): keep the abort; add an early check and a recovery procedure. Large-object rights stay with P2-6 | P | S1-12, S1-16 |
| **D-5a** Reach of P2-1b | Approved narrowly | "Reference" includes every path by which a user-defined function can run (level 2) | P | S1-17 |
| **D-6** `PUBLIC USAGE` on types | Approved narrowly | Accepted on automatic row and array types only. Other types and default privileges for types: later | P | S1-02 |
| **D-7a, D-7b** Function attributes; body hash | Approved, verification pending | Compared for the nine privileged functions and the trigger functions of the guards only | P | S1-15 |
| **D-9** Expected states | Approved | Python data in the backend, no new dependency; one complete state per revision; named states B0, R-0001 and B0-V. The approval covers this form | P | Decision: nothing. Implementation, outstanding: that the contents of the states are correct (S1-02) |
| **D-10** Old `public.alembic_version` | Approved, verification pending | Option A: "No state contains a relation named public.alembic_version. If one exists, of any kind, owner or definition, the comparison fails and names it." | Q | S1-02, S1-03 |
| **D-13a** No commit in Stage 1 | Approved, verification pending | "The connection of a guarded operation never commits. Test fixtures may commit on separate administrator connections to prepare, inspect and clean up a disposable cluster." Not extended to `nexus_migrator` or runtime roles; conflicting fixtures are not exempt (N-2) | Q, N | S1-20 to S1-22 |
| **D-13b** `alembic current` | Approved, verification pending | It may fail when the database differs | P | S1-02, S1-03 |
| **D-13c** Gate S2-0 | Approved | The commit path is proved at this gate before the first migration. The gate waits for D-24 and D-27 | P | The gate itself |
| **D-13d** Rollback-only tests | Approved narrowly | Rollback-only tests, and nothing else, may run on disposable CI clusters and disposable developer clusters. **This does not authorize migration execution** (`upgrade`, `downgrade`, `stamp`) on any cluster, local or CI. Local runs are for experimentation and debugging; "Only qualifying CI runs count as formal Stage 1 evidence." No staging or production data | P, K-19 | – |
| **D-14** Place of this record | Approved | "Use a separate owner-decision document linked from ADR-005." | P, Q | – |
| **D-15a** "Migration code" | Approved | Revision files, everything they import or call, the SQL they send, and the bodies of functions, triggers and `DO` blocks that run during the operation. `env.py`, the guard and the comparison are trusted code | P | Review only |
| **D-15b** Trusted code | Approved | `env.py` has no option, environment variable or argument that skips the guard, the comparison or the refusal. The comparison only reads and catches no errors. A change to trusted code needs the same review as a migration | P | Review only |
| **D-16a** Role | Approved, verification pending | The session and current role are `nexus_migrator` and may not change | P | S1-06 |
| **D-16b** `search_path` | Approved narrowly | Option 1 only: "Migration code must not change search_path." This gives migration SQL **no fixed path**. Options 2 and 3 are not authorized | Q | S1-06 |
| **D-17** Interfaces | Approved | Migration code uses only `alembic.op`, and `op.get_bind()` for SQL and SQLAlchemy Core statements. Anything else needs a stated reason and explicit review | P | Review only |
| **D-18** Connection lost during the commit | Approved, verification pending | The operation counts as failed. An administrator checks the version table before anything else runs | P | S2-0 |
| **D-19** Effects a rollback cannot undo | Approved | Prohibited in migration code: files, network calls, queues, `setval()`, ending other sessions, server configuration | P | Review only |
| **D-21** State per revision | Approved | Each revision brings its reviewed expected state in the same change. It is never generated from the database and accepted unread | P | Review only |
| **D-22a** Object classes | Approved narrowly | "An extension object must never be classified as a Nexus-owned object merely because an expected state lists it." | Q | S1-13, S1-18 |
| **D-22c** Manifest | Approved, verification pending | A canonical manifest of PostgreSQL's own system objects and the relevant environment inventory (N-5). A low object ID is not sufficient proof. Two matching manifests from fresh clusters and an independent reproduction are required (section 5.5) | Q, N | S1-18, then the reproduction |
| **D-23a** Guard statements | Approved, verification pending | A closed list of control statements, separate from the allowlist A-3, and the first four corrections to the scratch guard (contract, section 5) | P | S1-04, S1-08 |
| **D-23b** `SET LOCAL search_path` | Approved narrowly | Sent by the guard in step 7 only, before the comparison and never before migration SQL | P, Q | S1-04 |
| **D-25a to D-25d** Comparison rules | Approved, verification pending | (a) Unreadable or unclassifiable means different. (b) `PUBLIC` and types are included in the check of effective privileges. (c) The SEC-L4 check is separate and runs for every operation. (d) The code rules of the specification, CS-17, apply, and the comparison repairs nothing | P | S1-10, S1-12, S1-13, S1-16 |
| **D-28** Image digest | Approved in principle, verification pending. **Not carried out** | The approved design permits the PostgreSQL image in `compose.yaml`, `ci.yml` and `docs/ONBOARDING.md` to be referenced by its index digest, with the `linux/amd64` digest recorded. This approval does not authorize implementation. **Not pinned today:** these three files name the image by its tag, `postgres:18.7-trixie`, without a digest. The roadmap status stays **Open**. Prerequisite of D-22c | P | Image digest: verification not performed (S1-18) |
| **N-4** Names and kinds | Approved, verification pending | "Retain constraint and index names and kinds in the object inventory." No full definitions, column types or detailed structural comparison | N | S1-12 |

### 5.3 Conditional

| Decision | What is accepted | Condition, **not met** |
|---|---|---|
| **D-16c** Five starting settings (Q, N-3) | `statement_timeout` = `0`, `transaction_timeout` = `0`, `idle_in_transaction_session_timeout` = `60s`, `row_security` = `on`, `session_replication_role` = `origin`. "Refuse operations with mismatched initial values and detect/refuse unauthorized changes during the operation wherever technically possible." | Approval is "subject to verification of their exact mapping and effective values" (S1-06). If verification does not confirm them, the owner decides again |
| **D-22b** Catalog inventory (Q) | The proposed inventory design, with `pg_authid` read through `pg_roles` and `pg_user_mapping` through `pg_user_mappings`. Complete catalog coverage is not claimed | Evidence for every catalog that the comparison needs, and every inaccessible or unexamined catalog recorded (S1-19). Then an owner decision. Missing permissions must not be concealed |

### 5.4 Rejected, deferred and superseded

| Decision | Status |
|---|---|
| **D-5b** Reject everything that is not a PostgreSQL system object | **Rejected** (Q). P2-1b and D-5a stay the boundary |
| **D-7c, D-7d, D-7e** Column types and defaults; constraint definitions; index definitions | **Deferred** (Q) to a separately approved Stage 2 drift-check design |
| **D-12, N-1, N-7** Two independent human reviewers for Stage 1 | **Superseded** by SOLO-1 (section 4) |
| **N-6** No repository changes | Met for this record by the owner's authorization of 2026-12-28. Every other repository change still needs its own authorization |

### 5.5 Independent reproduction of the manifest (K-18)

A mandatory technical verification, not a second human reviewer. **Not performed.**

- The owner runs it personally in the local WSL2 Ubuntu environment with Docker, on `linux/amd64`.
- It uses two separate, freshly created, disposable clusters and the same repository commit and implementation, after the complete CI run.
- No development, staging or production data is used. Both clusters are discarded afterwards.
- Environment details, commands, cluster identities, results, manifest comparisons and discrepancies are recorded.
- The record is valid evidence for the manifest reproducibility requirement only.

K-18 also called the rollback-only tests "CI-only". K-19 replaced that point: D-13d stays as recorded in section 5.2.

### 5.6 Open: no decision

| Decision | Needed before |
|---|---|
| **D-2** Data migrations across tenants | The first data migration |
| **D-3** Creating functions with a `SET` clause or an `EXCEPTION` handler | The first function migration |
| **D-8** Guard events per table; the guard on `global_security_events` | The first guard migration |
| **D-11** Duties of the bootstrap after the first tables | The first Phase 2 migration |
| **D-20** Steps of an ownership transfer | The first function migration |
| **D-24** How an authorized operation may write and commit | Stage 2 |
| **D-26** Name and arguments of the invitation lookup function | The first function migration |
| **D-27** Content of the Q1 safeguard | Stage 2 |

D-1 was withdrawn before any decision.

## 6. Known conflicts with the repository

Recorded, not resolved. Changing tests, code or configuration needs separate authorization.

| Where | Conflict |
|---|---|
| `test_version_table.py`, `test_alembic_ignores_the_phase_1_version_table` | Expects `alembic current` to succeed beside an old `public.alembic_version`. D-10 requires the comparison to fail |
| `test_version_table.py`, fixture `version_table`; `test_migration_guard.py`, `_create_version_table` and `test_a_locked_version_table_fails_once` | Commit as `nexus_migrator`. N-2 allows fixture commits on administrator connections only |
| `test_bootstrap.py`, `test_a_planted_system_function_is_not_run` | Commits as `nexus_app`. Same rule |
| `test_migration_guard.py`, `test_timeout_is_two_seconds_and_ends_with_the_transaction` and the tests that call `autocommit_block()` | Commit through, or use `autocommit_block()` on, the product engine. The P2-1 guard must refuse both (D-13a, A-13) |
| `test_migration_guard.py`, `test_a_locked_version_table_fails_once` | Sets `statement_timeout` = `10s` for `nexus_migrator`. D-16c would refuse that starting value |
| Bootstrap | Accepts an old `public.alembic_version`. The comparison must refuse it (D-10) |
| Roadmap §1.1 (Phase 1 decisions, item 7) and `compose.yaml` | Image digest pinning is **Open** there, and that stays the implementation status for every image. D-28 is an approval in principle for the PostgreSQL image only: `compose.yaml`, `ci.yml` and `docs/ONBOARDING.md` name it without a digest, and no digest has been verified |
