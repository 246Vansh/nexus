# P2-1: Consolidated Owner Decisions

| | |
|---|---|
| **Status** | Record of project-owner decisions on the P2-1 comparison and the migration contract. Once merged into `main`, it governs the owner decisions that it explicitly records in sections 2 and 5; see section 1, Authority |
| **Date** | 2026-12-30. The decisions date from 2026-12-25 to 2026-12-30 |
| **Related** | [ADR-005](ADR-005-RLS-AND-DATABASE-SESSIONS.md) §6, point 13; [DEVELOPMENT_ROADMAP](../DEVELOPMENT_ROADMAP.md) §1.1 and Phase 2, P2-1; [PHASE_2_PLAN](../PHASE_2_PLAN.md); [TESTING](../TESTING.md) §9 |

> **Stage 1: NOT PASSED. Migration execution: NOT AUTHORIZED everywhere,** including `0001` and CI. Risks 29 and 30 (ADR-005 §5) are **Open**.
>
> This record authorizes no implementation, test change, test run or migration, and passes no gate, with one exception: the limited authorization of package 1 in section 5.9. The code of package 1 is written and its database tests passed one limited local run (section 5.9), but nothing uses it: P2-1 is neither accepted nor in force, and its formal verification is outstanding.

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

**A-13, requirement and implementation:** the approved requirement is that `autocommit_block()` remains refused unless separately approved. **This is not yet enforced in code:** the current `env.py` refuses `upgrade`, `downgrade` and `stamp`, but has no specific refusal of `autocommit_block()`. That refusal belongs to the P2-1 guard. The guard is written (package 1, section 5.9), and its database tests passed one limited local run, but `env.py` does not use it.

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
| **R** | 2026-12-28, 16:19: D-11a and D-11b. 16:30: correction on default privileges and on unknown superusers (risk 29). 16:35: exact default-privilege entry; eligible clusters and their provenance |
| **U** | 2026-12-29, 04:04: provenance decisions P-1 to P-5. These numbers are decisions and have nothing to do with mark **P**. 04:17: complete scope of package BP; first and later bootstrap runs; requirements for the log position and the P2-1 interface; order before and in Stage 1. 04:28: access design and closure criteria of D-22b, which stays Conditional. 04:30: D-22b is decided after the Stage 1 CI evidence and before Stage 1 acceptance. 04:33: owner review and independent reproduction (T-8) come before the decision on D-22b. 05:00: exact order, T-8 before the owner review and the resolution of findings. 11:03: L-1a and L-1b, states of the version table (section 5.7.2); L-4a to L-4f, evidence and D-22b (section 5.3.2). 13:30: D-28a to D-28f, PostgreSQL image digest (section 5.8). 13:37: its preparation gate and its later full verification, and the planned digest tests (section 5.7.2). 14:07: D-28g, preparation-time verification (section 5.8.1). 14:11: its rule for the qualifying CI run and its evidence archive (section 5.8.1). 15:11 and 15:14: authorization of package 1 and its limits; 15:58: instruction to correct findings of its review (section 5.9) |
| **W** | 2026-12-30, 18:12: message stating that the project owner has explicitly approved all eight decisions N3-1 to N3-8. 18:25: message stating the approval again, confirming three clarifications and authorizing this documentation (section 5.10). These numbers come from the review finding N3 and have nothing to do with decision N-3 of mark **N** |

"S1-" and "S2-0" name planned tests and a planned gate of the revision 11 Stage 1 plan. None has run.

**T-8** means the independent manifest reproduction of section 5.5, and only that. The owner review and the resolution of findings are a separate, later step (section 5.3.1).

### 5.2 Approved, with limits

| Decision | Status | What is decided | Evidence | Still to verify |
|---|---|---|---|---|
| **D-4** Runtime role can block migrations | Approved narrowly | Option (b): keep the abort; add an early check and a recovery procedure. Large-object rights stay with P2-6 | P | S1-12, S1-16 |
| **D-5a** Reach of P2-1b | Approved narrowly | "Reference" includes every path by which a user-defined function can run (level 2) | P | S1-17 |
| **D-6** `PUBLIC USAGE` on types | Approved narrowly | Accepted on automatic row and array types only. Other types and default privileges for types: later | P | S1-02 |
| **D-7a, D-7b** Function attributes; body hash | Approved, verification pending | Compared for the nine privileged functions and the trigger functions of the guards only | P | S1-15 |
| **D-9** Expected states | Approved | Python data in the backend, no new dependency; one complete state per revision; named states B0, R-0001 and B0-V. The approval covers this form | P | Decision: nothing. Implementation, outstanding: that the contents of the states are correct (S1-02) |
| **D-10** Old `public.alembic_version` | Approved, verification pending | Option A: "No state contains a relation named public.alembic_version. If one exists, of any kind, owner or definition, the comparison fails and names it." | Q | S1-02, S1-03 |
| **D-11a** Cluster roles and administrator | Approved, verification pending | Every role is the administrator (OID 10), one of the 13 Nexus roles or an allowlisted predefined role. Anything else is a difference. The bootstrap and P2-1 each enforce this, on an eligible cluster only. Section 5.7.1 | R | The five prerequisites in section 5.7.1 |
| **D-11b** Bootstrap and P2-1 | Approved, verification pending | P2-1 keeps its whole scope. Once the version table contains exactly one valid, known revision other than `0001`, the bootstrap hands the application-object state of `nexus` to it (L-1b). The bootstrap sets and verifies one exact default-privilege entry. Section 5.7.2 | R, U | The tests listed in section 5.7.2 |
| **P-1 to P-5** Provenance of a cluster | Approved, verification pending | Threat model, use by P2-1, updates of the record, digest first, separate package BP for the whole bootstrap part of D-11. Section 5.7.4 | U | The unresolved details in section 5.7.4 |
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
| **D-22c** Manifest | Approved, verification pending | A canonical manifest of PostgreSQL's own system objects and the relevant environment inventory (N-5). A low object ID is not sufficient proof. Two matching manifests from fresh clusters and an independent reproduction are required (section 5.5). Entries of `pg_init_privs` and manifest format 2: N3-2 and N3-3 (section 5.10) | Q, N | S1-18, then the reproduction |
| **D-23a** Guard statements | Approved, verification pending | A closed list of control statements, separate from the allowlist A-3, and the first four corrections to the scratch guard (contract, section 5) | P | S1-04, S1-08 |
| **D-23b** `SET LOCAL search_path` | Approved narrowly | Sent by the guard in step 7 only, before the comparison and never before migration SQL | P, Q | S1-04 |
| **D-25a to D-25d** Comparison rules | Approved, verification pending | (a) Unreadable or unclassifiable means different. (b) `PUBLIC` and types are included in the check of effective privileges. (c) The SEC-L4 check is separate and runs for every operation. (d) The code rules of the specification, CS-17, apply, and the comparison repairs nothing | P | S1-10, S1-12, S1-13, S1-16 |
| **D-28** Image digest | Approved in principle, verification pending. **Not carried out** | The approved design permits the PostgreSQL image in `compose.yaml`, `ci.yml` and `docs/ONBOARDING.md` to be referenced by its index digest, with the `linux/amd64` digest recorded. This approval does not authorize implementation. **Not pinned today:** these three files name the image by its tag, `postgres:18.7-trixie`, without a digest. The roadmap status stays **Open**. Prerequisite of D-22c, and of completing the provenance implementation (P-4). Rules D-28a to D-28g: section 5.8. **No digest value is approved** | P, U | Image digest: the preparation gate, then, after package BP, S1-18 (section 5.8). Neither is performed |
| **N-4** Names and kinds | Approved, verification pending | "Retain constraint and index names and kinds in the object inventory." No full definitions, column types or detailed structural comparison | N | S1-12 |
| **N3-1 to N3-8** Stored initial privileges | Approved, verification pending. **Not implemented** | Every entry of `pg_init_privs` is validated, and its contents are recorded and compared in manifest format 2. Section 5.10 | W | N3-G1 to N3-G5 (section 5.10), **none performed**; then S1-13, S1-18 and S1-19, and T-8 |

### 5.3 Conditional

| Decision | What is accepted | Condition, **not met** |
|---|---|---|
| **D-16c** Five starting settings (Q, N-3) | `statement_timeout` = `0`, `transaction_timeout` = `0`, `idle_in_transaction_session_timeout` = `60s`, `row_security` = `on`, `session_replication_role` = `origin`. "Refuse operations with mismatched initial values and detect/refuse unauthorized changes during the operation wherever technically possible." | Approval is "subject to verification of their exact mapping and effective values" (S1-06). If verification does not confirm them, the owner decides again |
| **D-22b** Catalog inventory (Q, U) | The proposed inventory design: 64 catalogs, of which 59 are compared and 5 left out, read with PostgreSQL's default privileges and two views. Complete catalog coverage is not claimed. Section 5.3.1 | Evidence for every catalog that the comparison needs, and every inaccessible or unexamined catalog recorded: S1-13 and S1-19 pass in the qualifying Stage 1 CI run. Then the independent manifest reproduction (T-8), then the owner review and the resolution of findings, then an explicit owner decision, before formal Stage 1 acceptance, which requires that D-22b is approved (section 5.3.2). Missing permissions must not be concealed |

#### 5.3.1 D-22b: catalog access and closure criteria

*Recorded on the project owner's instruction, 2026-12-29 (mark **U**, 04:28).* **D-22b stays Conditional.** Nothing here is implemented or verified, and no check is authorized.

**Inventory.** Appendix A of the specification lists 64 catalogs. 59 are compared. Five are left out: `pg_description`, `pg_shdescription`, `pg_statistic`, `pg_statistic_ext_data` and `pg_largeobject`.

**Proposed access of `nexus_migrator`**

| Catalogs | Access |
|---|---|
| `pg_authid` | Through the view `pg_roles`, which hides the password |
| `pg_user_mapping` | Through the view `pg_user_mappings`, which hides the options |
| `pg_subscription` | Directly, every column except `subconninfo` |
| The other 56 compared catalogs | Directly, with PostgreSQL's default privileges |

- **No additional grant, role membership or superuser access is approved.**
- **Fail closed:** a catalog, column or access that is missing, unreadable, unknown or unexpected is a difference and stops the operation (D-25a).
- **Not evidence of access for this project's `nexus_migrator`:** results of the prototype, reading the PostgreSQL source, and checks that an administrator runs.

**Closure criteria**

1. S1-13 and S1-19 pass in the qualifying Stage 1 CI run, with a real login as `nexus_migrator`. An administrator session that switches to this role is not enough.
2. The independent manifest reproduction (T-8, section 5.5) is completed.
3. The owner review of the reproduced manifest is completed and its findings are resolved.
4. After that, and before formal Stage 1 acceptance, the project owner decides on D-22b explicitly. Passing tests, the reproduction and the review do not close it.

**Final order** (project owner, 2026-12-29, 04:33; steps 2 and 3 separated at 05:00)

1. The required qualifying Stage 1 CI evidence, including S1-13 and S1-19.
2. The independent manifest reproduction (T-8).
3. The owner review of the reproduced manifest and the resolution of findings. The full scope of the owner review under SOLO-1 (section 4) is unchanged.
4. The explicit owner decision on D-22b.
5. The separate formal acceptance of Stage 1.

**Effect on Stage 1.** Stage 1 cannot be accepted or marked PASSED unless the project owner has explicitly **approved** D-22b (L-4a, section 5.3.2). That D-22b is no longer Conditional is not enough. The decision on D-22b is recorded separately: accepting Stage 1 does not decide D-22b, and deciding D-22b does not accept Stage 1.

- **Preparation checks** (section 5.7.4, step 4) may establish the identity of the role, access to catalogs and columns, visible rows, execution of the functions that the comparison uses, and visibility of settings. They do not close D-22b, and they need their own authorization.
- **If a check fails,** privileges are not widened and nothing is repaired automatically. The project owner decides.

**Correction of S1-19.** The test table of the revision 11 Stage 1 plan asks for equal counts "for each" of the 64 catalogs. Its section on decisions, and section 2.3 of the specification, name the 59 compared catalogs. This text applies:

- The live cluster has exactly the 64 catalogs of Appendix A.
- For each of the **59 compared** catalogs, the rows that `nexus_migrator` reads, the rows that the comparison handles and the rows that an administrator sees are equal.
- The five catalogs that are left out must exist. Their rows are not read or counted.

All other requirements of S1-19 stay. Revision 11 itself stays unchanged as archived evidence; the next version of the specification and of the Stage 1 plan must include this section.

**Order.** Revision 11 places the decision on D-22b before the complete run that counts. The final order above places it after that run, T-8, the owner review and the resolution of findings, and before formal Stage 1 acceptance. This section applies.

#### 5.3.2 L-4: evidence when D-22b is approved, changed, left Conditional or rejected

*Approved by the project owner, 2026-12-29 (mark **U**, 11:03).* This is a policy for evidence. It decides nothing about D-22b, which stays **Conditional**, and authorizes no run, implementation or change of access. Stage 1 has **not passed**, and no Stage 1 evidence exists yet.

| Rule | Situation | What applies |
|---|---|---|
| **L-4a** | D-22b approved | Stage 1 acceptance requires an explicit owner decision that approves D-22b. Merely changing its status from Conditional is not enough. The approval does not accept Stage 1 |
| **L-4b** | Editorial change | Does not invalidate evidence, but only if it changes nothing in the list below. The owner records why the change is editorial. If uncertain, it is material |
| **L-4c** | D-22b remains Conditional | Existing evidence stays valid for its original commit while no relevant material change occurs. Stage 1 stays **NOT PASSED**: the status Conditional cannot satisfy its acceptance |
| **L-4d** | Material change | The previous CI, T-8 and owner-review evidence becomes historical only and cannot support Stage 1 acceptance. The complete sequence below is repeated |
| **L-4e** | D-22b rejected | Stage 1 stays **NOT PASSED** and cannot be accepted. No access is widened. Any replacement requires its own owner decision and then follows L-4d |
| **L-4f** | In general | Stage 1 acceptance requires D-22b explicitly approved. If resolving a finding changes anything material, L-4d applies. D-22c is unchanged, including its status and requirements |

**Material** is every change to one of these:

- the compared catalogs or columns;
- access paths or privileges;
- the handling of rows, or the fail-closed behaviour;
- pass criteria;
- code, expected state, manifest, package version or image.

**After a material change** (L-4d), and only after separate authorization and implementation:

1. The complete qualifying CI run is repeated, with all required checks on one commit.
2. T-8 is repeated against that same commit and implementation.
3. The full owner review is repeated.
4. All findings are resolved.
5. The project owner makes a new explicit decision on D-22b.
6. Formal Stage 1 acceptance is sought separately.

**Relationship to revision 11.** L-4d is deliberately stricter. Section 5 of the revision 11 Stage 1 plan also requires a new run after a change of the guard, the comparison, an expected state, the manifest, `env.py`, a package version or the image. But it repeats only the affected parts of the owner review, and T-8 only if the image, the generator, a manifest rule or the manifest changed. L-4d requires the complete CI run, T-8 and the full owner review after every material change. This section applies. Revision 11 itself stays unchanged as archived evidence; the next version of the Stage 1 plan must include this section.

### 5.4 Rejected, deferred and superseded

| Decision | Status |
|---|---|
| **D-5b** Reject everything that is not a PostgreSQL system object | **Rejected** (Q). P2-1b and D-5a stay the boundary |
| **D-7c, D-7d, D-7e** Column types and defaults; constraint definitions; index definitions | **Deferred** (Q) to a separately approved Stage 2 drift-check design |
| **D-12, N-1, N-7** Two independent human reviewers for Stage 1 | **Superseded** by SOLO-1 (section 4) |
| **N-6** No repository changes | Met for this record by the owner's authorization of 2026-12-28. Every other repository change still needs its own authorization |

### 5.5 T-8: independent manifest reproduction (K-18)

A mandatory technical verification, not a second human reviewer. **Not performed.**

- The owner runs it personally in the local WSL2 Ubuntu environment with Docker, on `linux/amd64`.
- It uses two separate, freshly created, disposable clusters and the same repository commit and implementation, after the complete CI run and before the owner review (order: section 5.3.1). After every material change it is repeated against the commit of the new CI run (L-4d, section 5.3.2).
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
| **D-20** Steps of an ownership transfer | The first function migration |
| **D-24** How an authorized operation may write and commit | Stage 2 |
| **D-26** Name and arguments of the invitation lookup function | The first function migration |
| **D-27** Content of the Q1 safeguard | Stage 2 |

D-1 was withdrawn before any decision.

### 5.7 D-11: cluster roles and the bootstrap boundary

*Approved by the project owner, 2026-12-28 (mark **R**).* The decision has two parts. **Neither is implemented or tested.** The approval authorizes no work package, no other implementation and no migration, passes no gate, and closes neither risk 29 nor risk 30.

| Part | Subject | Required before |
|---|---|---|
| **D-11a** | How every role of the cluster is classified | Package 1 ([PHASE_2_PLAN](../PHASE_2_PLAN.md) §3) |
| **D-11b** | What the bootstrap checks, and what P2-1 checks | The first Phase 2 migration. Its bootstrap part is in package BP and so is already needed before formal P2-1 comparison evidence (section 5.7.4) |

Revision 11 of the specification predates this decision and stays unchanged as archived evidence. Where its sections CS-1, CS-3, CS-4, CS-5 or CS-7 differ on these subjects, this section applies. The next version of the specification must include it.

#### 5.7.1 D-11a: administrator and role inventory

**Eligible clusters.** The rule, with its administrator exception, applies only to a cluster with an approved origin:

| Cluster | Eligible |
|---|---|
| Newly initialized PostgreSQL 18.7 cluster, created by the approved Docker/CI initialization | Yes |
| Local Docker volume kept from an earlier run | Yes, if it is demonstrably the same initialized cluster and was not restored, cloned, replaced or reinitialized |
| Restored or cloned cluster, managed hosting, any other way of creating a cluster | Not automatically. Needs its own decision (`OQ-09` for hosting) |
| Origin cannot be verified | Not automatically |

- **Fail closed:** if the approved origin cannot be established, the check fails.
- **OID 10** identifies the administrator in this model only. It is not a general assumption about PostgreSQL or hosting.
- **How the origin is demonstrated:** section 5.7.4 has the approved threat model and the recommended design. Nothing of it is verified. The database alone may not show the origin: PostgreSQL stores its system identifier in the data directory, so a copy of that directory has the same one. This is a verification prerequisite, below.

**Rule.** Every row of `pg_roles` belongs to exactly one of three categories. A role that fits none of them is a difference.

**Enforced twice, independently.** The bootstrap applies this rule on every invocation, and P2-1 applies the same rule, with the same administrator exception, in its comparison. Neither relies on the other's result for this. Only for provenance may P2-1 use the bootstrap's record (P-2, section 5.7.4). On a first run, the bootstrap checks before it creates anything. The 13 Nexus roles do not exist yet at that point; the rest of the rule applies unchanged.

| Category | Recognized by | Required |
|---|---|---|
| **Administrator** | OID 10, never the name | Exactly one role, with the attributes and memberships below |
| **Nexus role** | One of the 13 names in ADR-005 §2.8.8.4 | All 13 exist, with the attributes and memberships of ADR-005 |
| **Predefined role** | An entry of the allowlist below: name **and** OID | All 16 exist, with the attributes and memberships below |

- **No broad exception:** neither the bootstrap nor P2-1 accepts a superuser because of its name, because it owns the database, or because it is the role that runs the check.
- **An OID below 16384 alone** does not make a role an allowed predefined role.
- **The administrator's name** may be shown for diagnosis. Renaming this one role is not a difference. For every other role it is.
- **Never silently accepted:** an unexpected superuser, an extra or missing role, an unexpected membership, or a changed attribute.
- The exception covers the existence of this role. It does not excuse objects, privileges or default privileges that the role adds.

**Expected attributes** (columns of `pg_roles`):

| Attribute | Administrator (OID 10) | Each predefined role |
|---|---|---|
| `rolsuper` | true | false |
| `rolinherit` | true | true |
| `rolcreaterole` | true | false |
| `rolcreatedb` | true | false |
| `rolcanlogin` | true | false |
| `rolreplication` | true | false |
| `rolbypassrls` | true | false |
| `rolconnlimit` | -1 | -1 |
| `rolvaliduntil` | NULL | NULL |

**Allowlist of predefined roles, PostgreSQL 18.7** (16 roles):

| Role | OID | Role | OID |
|---|---|---|---|
| `pg_checkpoint` | 4544 | `pg_read_all_stats` | 3375 |
| `pg_create_subscription` | 6304 | `pg_read_server_files` | 4569 |
| `pg_database_owner` | 6171 | `pg_signal_autovacuum_worker` | 6392 |
| `pg_execute_server_program` | 4571 | `pg_signal_backend` | 4200 |
| `pg_maintain` | 6337 | `pg_stat_scan_tables` | 3377 |
| `pg_monitor` | 3373 | `pg_use_reserved_connections` | 4550 |
| `pg_read_all_data` | 6181 | `pg_write_all_data` | 6182 |
| `pg_read_all_settings` | 3374 | `pg_write_server_files` | 4570 |

**Expected memberships** (rows of `pg_auth_members`):

- **Administrator:** none, neither as a member nor as a role that others belong to.
- **Nexus roles:** the nine of `nexus_migrator` in the owner roles (ADR-005 §2.8.8.4), and no other.
- **Predefined roles:** the three that PostgreSQL itself creates, and no other: `pg_monitor` is a member of `pg_read_all_settings`, `pg_read_all_stats` and `pg_stat_scan_tables`, each with `INHERIT TRUE`, `SET TRUE` and `ADMIN FALSE`.

**Source of these lists.** The PostgreSQL source, tag `REL_18_7` (`pg_authid.dat`, `system_functions.sql`), read on 2026-12-28. One archived catalog of the G2 prototype agrees: evidence archive, `2026-12-20/g2-sa20/evidence/20-catalog-before.txt`, PostgreSQL 18.7 from the image `postgres:18.7-trixie`. That is another cluster, with an administrator named `postgres`, and the file records no role OIDs. It is supporting evidence, not the verification required here.

**Verification prerequisites. None is met.** They concern an eligible cluster as the project creates it. Neither the bootstrap's role inventory nor the comparison may be relied on before they are.

| To verify | Known today | Outstanding |
|---|---|---|
| The approved origin of a cluster can be demonstrated, also for a kept local volume | A recommended design (section 5.7.4), nothing verified | The unresolved details there, and evidence that the checks refuse what is not eligible within the threat model of P-1 |
| The administrator has OID 10 | Source only: `initdb` gives this OID to the user that the image names | A reading on a fresh project cluster |
| Its attributes and memberships | Source; the archived G2 catalog agrees | The same |
| The predefined roles: names, OIDs, attributes, memberships | Source; the archived G2 catalog agrees, without OIDs | The same |
| `nexus_migrator` can read the catalogs that this needs | The archived G2 catalog was read as the prototype's `nexus_migrator`, from `pg_roles` and `pg_auth_members` | The same, as this project's `nexus_migrator` (also D-22b, S1-19) |

**What the comparison cannot establish**

- Password values: `pg_roles` hides them. They stay with the bootstrap.
- Anything that changes after the comparison.
- Whether the catalogs tell the truth. The comparison trusts them, and a hostile superuser can falsify them.

#### 5.7.2 D-11b: boundary between the bootstrap and P2-1

**P2-1 keeps its entire approved scope.** It is not limited to `nexus` and `nexus_meta`. Only the duties of the bootstrap change, and overlaps between the two are intended.

| Subject | Bootstrap | P2-1 |
|---|---|---|
| Role inventory of section 5.7.1, with unknown superusers | Yes, on every invocation | Yes, independently |
| Memberships, database privileges | Yes | Yes |
| Passwords that the bootstrap manages | Yes | Cannot see them |
| Server settings, `pg_catalog` protection | Yes, as today | Its own approved checks |
| Schema ownership | Yes | Yes |
| Default privileges | Yes: sets the exact entry below on the first run, verifies it on every later run | Yes, independently: the complete approved state |
| Objects outside the Nexus schemas | Yes. Must also refuse an old `public.alembic_version`, as D-10 does | Yes |
| `nexus_meta` | Yes: exactly the permitted contents, with the required definition and privileges of Alembic's version table, a valid row count and a valid, known revision (L-1, below) | Yes |
| Contents of `nexus`, and grants, policies and privileges there that migrations manage | Only until the boundary below | **Yes, completely** |
| Provenance (section 5.7.4) | Yes, on every invocation | Uses the bootstrap's record, checked against the running cluster. Interface unresolved |
| `pg_hba.conf` | **Not validated.** It is reviewed with the deployment configuration | Not validated |

**When the boundary applies**

- **The version table is absent, exists without a row, or records only `0001`:** `nexus` must be empty.
- **The version table is valid and contains exactly one valid, known revision other than `0001`:** the bootstrap no longer treats application objects, or the grants, policies and privileges that migrations manage inside `nexus`, as its own expected state. This applies even if no application objects exist. Its other checks stay.
- **Anything else,** such as a malformed table, an invalid row count or an unknown revision, is refused.

**L-1: two states of the version table.** *Approved by the project owner, 2026-12-29 (mark **U**, 11:03). Not implemented or tested.*

- **L-1a, empty version table.** An existing `nexus_meta.alembic_version` without rows is the approved state **B0-V** (D-9). Alembic is expected to leave it after a complete downgrade; this is known from its source only.
  - If `nexus` is empty and all other bootstrap checks pass, the bootstrap accepts B0-V.
  - If `nexus` contains any objects, the bootstrap refuses, reports the differences and makes no changes. It does not repair the state.
- **L-1b, later revision without application objects.** If a valid version table contains exactly one valid, known revision other than `0001`, the bootstrap hands the application-object state of `nexus` to P2-1, even if no application objects currently exist.
  - The bootstrap still validates the structure of the version table, its row count and the validity of its revision. Malformed tables, invalid row counts and unknown revisions fail closed.
  - The handover is no statement that `nexus` is correct, and the bootstrap must not claim that it is.
  - P2-1 independently compares the complete state with the expected state of that revision.
  - No other bootstrap check, and nothing else in this boundary, is weakened.
- **Not decided:** from which source the bootstrap knows the valid revisions. Today `0001` is the only one. This belongs to the design of package BP, which is **not authorized**.

**Default privileges: one exact entry.** `pg_default_acl` of database `nexus` contains exactly one entry, `{nexus_migrator=X/nexus_migrator}`. Any other entry, for any role, is a difference.

| Property | Approved value |
|---|---|
| Role whose new objects are affected | `nexus_migrator` |
| Scope | Global, not limited to a schema (`defaclnamespace` = 0) |
| Object type | Functions (`defaclobjtype` = `f`) |
| `PUBLIC` | `EXECUTE` revoked: no entry for `PUBLIC` |
| `nexus_migrator` itself | `EXECUTE` retained, without grant option |

- **Set by** the bootstrap when it first provisions the cluster, not by an Alembic migration. The entry therefore belongs to the expected state before `0001` and at every later revision. Revision 11 (CS-1, CS-7) expects no entry there; this decision replaces that.
- **Every later bootstrap run** verifies the exact entry. If it is missing or different, the bootstrap refuses to proceed and does not repair it.
- **P2-1** compares the entry independently, as part of the complete approved default-privilege state.
- **Consequence:** a cluster that today's bootstrap created has no such entry. Once this exact check is implemented, the bootstrap will refuse that cluster and will not repair it. This is a consequence of the future check, **not an authorization** to delete or recreate an existing database. Removing its volume requires explicit approval and a data-preservation/backup plan beforehand (section 5.7.4).
- **Not included:** entries for types or for the owner roles, which the G2 prototype also set. Types: D-6.

*Evidence:* the archived G2 catalog holds this entry. The PostgreSQL 18.7 source (`aclchk.c`, `SetDefaultACL`) shows why the scope must be global: an entry for one schema only adds to the global defaults, so it cannot remove the built-in `EXECUTE` of `PUBLIC`.

**Read-only.** On an existing cluster the bootstrap only checks. It never repairs drift and never hides it. An update of the external record (P-3) changes nothing in the cluster.

**Detection limit.** A later bootstrap run may not detect drift inside `nexus`. Such drift can stay unnoticed until the next P2-1 comparison, which runs only with an Alembic command.

**Required tests for first and later bootstrap runs.** None exists. They need separate authorization and execute no migration outside the rules of the roadmap, §1.1.

| Situation | Expected |
|---|---|
| Application objects, grants and policies in `nexus`; known revision other than `0001` | Success, nothing changed |
| The same objects; version table absent or at `0001` | Refused |
| Version table without rows; `nexus` empty (B0-V, L-1a) | Accepted if all other checks pass, nothing changed |
| Version table without rows; any object in `nexus` (L-1a) | Refused and named, nothing changed or repaired |
| Exactly one known revision other than `0001`; no application objects (L-1b) | Handed to P2-1 if all other checks pass, nothing changed. The output does not claim that `nexus` is correct |
| Malformed version table, more than one row, or an unknown revision; with and without application objects (L-1b) | Refused and named, nothing changed |
| In the first situation, additionally one difference in each subject that stays with the bootstrap: role (including an additional superuser), membership, password, database privilege, server setting, `pg_catalog`, schema owner, default privilege, an object outside the Nexus schemas, an extra object in `nexus_meta`, a changed version table | Refused and named, nothing changed |
| An unknown superuser, on a first and on a later run; also one that owns the database, has a Nexus-like name, or runs the bootstrap itself | Refused and named, nothing changed |
| The administrator (OID 10) under another name | Not a difference |
| A kept local volume that is demonstrably the same cluster | Accepted |
| A restored or cloned cluster, or one whose origin cannot be established | Refused, nothing changed, within the threat model of P-1 |
| The external record missing, pending, stale, corrupted or inconsistent on an existing cluster | Refused. Neither the cluster nor the record is changed |
| Any other check fails | The record is not updated |
| First run on a new cluster with a pending record | Provisioned; the record is completed |
| Several later runs on the same cluster | Each only checks. The provenance in the record stays the same; only the log position may be updated, after success |
| Completed record, but no Nexus role or schema in the cluster | Refused, not provisioned again |
| Default privileges after a first run | Exactly the approved entry exists |
| Default privileges on a later run: the entry missing; each deviation from it (role, scope, object type, grantee, privilege, grant option); any further entry | Refused and named, not repaired |
| An old `public.alembic_version`, on a first and on a later run | Refused |
| Drift inside `nexus`; known revision other than `0001` | Not reported by the bootstrap. The test records this limit |

**Planned digest tests** (D-28c, section 5.8). These are **planned requirements, not implemented or tested**. "Nothing changed" covers the database, the volumes and the provenance record. How the digest is observed is still open (D-28b).

| Situation | Expected |
|---|---|
| Digest missing | Refused, reason identified, nothing changed |
| Digest malformed | Refused, reason identified, nothing changed |
| Digest unobservable | Refused, reason identified, nothing changed |
| Index digest mismatched | Refused, reason identified, nothing changed |
| `linux/amd64` digest mismatched | Refused, reason identified, nothing changed |
| Tag matches, digest differs | Refused, reason identified, nothing changed. Never a fallback to validation by the tag alone |

#### 5.7.3 Risks 29 and 30

Both stay **Open** until their implementation, evidence and closure criteria are met and the owner closes them.

- **Risk 29:** the bootstrap must refuse unknown superusers on every invocation, and P2-1 must do so independently (section 5.7.1). The bootstrap part is decided, not implemented: the bootstrap today still does not report one. The P2-1 part is written, not verified and not in use (section 5.9). The decision does not close the risk.
- **Risk 30:** not changed by D-11. The `pg_catalog` check stays, and the remaining variant is still untested.

#### 5.7.4 Provenance of a cluster: P-1 to P-5

*Decided by the project owner, 2026-12-29 (mark **U**).* The approval covers the five decisions and their documentation. It authorizes no experiment, digest pin, code, test, CI change, work package or migration. **Nothing is implemented or verified.**

| Decision | Content |
|---|---|
| **P-1** Threat model | Protection against **accidental** copying, restoration and replacement of local PostgreSQL volumes. **Not covered:** deliberate forgery by whoever controls the Docker host or a PostgreSQL superuser, and a rollback of the whole Docker storage that restores data volume and record together |
| **P-2** P2-1 and provenance | P2-1 may rely on the bootstrap's verified record for provenance **only**. It compares the complete approved database state itself: roles, memberships, privileges, default privileges and everything else in its scope |
| **P-3** Updating the record | The bootstrap may update the external record on later runs, only after every required provenance and bootstrap check has succeeded. A failed or incomplete check never updates or recreates it. A missing, stale, inconsistent or corrupted record fails closed |
| **P-4** Image digest | D-28 must be pinned and verified before the provenance implementation is complete. A changeable tag alone does not prove the approved image |
| **P-5** Work package | A separate prerequisite package, **BP** in the [PHASE_2_PLAN](../PHASE_2_PLAN.md) §3: the complete bootstrap part of D-11a and D-11b, listed below. It is implemented and verified before formal P2-1 comparison evidence is collected. It belongs to no existing package and is **not authorized** |

**Scope of package BP**

- Provenance: established on the first run, verified on every later run.
- The administrator's identity and the complete role inventory (section 5.7.1).
- The exact global default-privilege entry `{nexus_migrator=X/nexus_migrator}` (section 5.7.2).
- The boundary with P2-1 for application objects inside `nexus`, and the behaviour of later runs after migrations have created such objects (section 5.7.2).
- Refusal of an old `public.alembic_version`.
- Fail-closed handling of a missing, inconsistent, stale or corrupted provenance record.

**Not in package BP:** the comparison itself (package 1), Phase 2 tables, functions or services, and any migration execution. Its tests create application objects and version-table rows by hand, from administrator sessions on a disposable cluster.

**First and later runs**

| | First bootstrap run | Later bootstrap run |
|---|---|---|
| **When** | Once per initialized cluster | Every other run on the same cluster |
| **Record** | Pending; completed at the end | Completed; must match the cluster |
| **Cluster** | Provisioned | Checked, never changed |
| **Effect on the record** | Establishes the provenance | Updated only after every check has succeeded (P-3) |

A repeated run is never a new initialization and never replaces the provenance. A completed record beside a cluster without Nexus roles or schemas is therefore an inconsistency and is refused, not provisioned again.

**Recommended design, subject to verification.** A record outside the PostgreSQL data volume, combined with checks of the cluster itself. None of these signals is cryptographic proof of a cluster's lineage: not the file time, not the log position, not a statement by the bootstrap.

| Step | What happens |
|---|---|
| Before PostgreSQL initializes | A one-shot observer sees that the data volume is empty and verifies the identity of the approved image. It writes a **pending** record, with a random ID and the time, outside the data volume. The storage of the record is never mounted into PostgreSQL |
| First bootstrap run | Requires a pending record, a cluster initialized after it, the approved server version and image digest, and no Nexus role or schema. After all checks and the commit, the record becomes **completed** |
| Later bootstrap runs | Require a completed record that matches the cluster in every check below. Only then may the bootstrap update the log position in it (P-3) |

| Signal | Use | Limit |
|---|---|---|
| System identifier | Must equal the record | Stored in the data directory, so a copy has the same one |
| Initialization time, contained in the system identifier (`xlog.c`) | Must be later than the pending record | Depends on the clock of the machine |
| Server version | Must be 18.7 | Says nothing about the origin |
| Image digest (D-28) | Must be the approved one | Not visible to SQL. How the running image is observed in local Compose is open |
| Change time (ctime) of `PG_VERSION`, which `initdb` writes | **Candidate only:** a file-level copy should get a new one | Not established, see below |
| Flush position of the write-ahead log | **Preferred candidate, not a guarantee:** must not be lower than in the record | Does not detect every restore. Definition open, see below |

**Failure and recovery**

- A missing, pending, stale, corrupted or inconsistent record stops the bootstrap on an existing cluster. It names the reason and changes neither the cluster nor the record.
- There is no automatic adoption or reconstruction of a record, and no command for it.
- If a first run stops after its commit but before the record is completed, the Nexus roles exist and the record is still pending. That cluster is not accepted.
- **Recovery would be a new cluster, which deletes the local database.** Deleting and recreating an existing local database is **not currently authorized**, and nothing in this document authorizes it. Any such recovery requires an explicitly approved data-preservation/backup plan before the existing volume is removed. If it is authorized later, the data volume and the record are removed together and deliberately, never by the bootstrap.

**CI.** Provenance comes from a flow that the runner controls: a job step creates the volume and the container, observes the empty volume and the image digest, and writes the record. An environment variable that a user can set is not sufficient alone. Whoever can change the workflow can change these checks.

**Docker only.** The design depends on Docker volumes, the initialization of the PostgreSQL image and Linux file times. Any other way of providing a cluster needs its own owner decision.

**Unresolved technical details**

1. **ctime.** Its behaviour is not established. A separately authorized experiment must cover Docker Desktop, Linux file systems, restart, recreation of the volume, copying through an archive, and restore. A copy tool that skips an unchanged `PG_VERSION` would keep its ctime. If the signal proves unreliable, the design goes back to the project owner.
2. **Log position.** The flush position is the preferred candidate, not an approved guarantee. PostgreSQL reports separate insert, write and flush positions (`xlogfuncs.c`). The insert position can be ahead of what is on disk, so after a crash it can be lower without any restore. The design must define:
   - the exact PostgreSQL function or source; `pg_current_wal_flush_lsn()` is the candidate;
   - when the position is read, and when it is written to the record;
   - the behaviour after a crash of the server and after a failed or interrupted bootstrap run;
   - how two positions are compared, and what an equal or lower value means;
   - the restores and rollbacks that stay undetected. Known so far: a restored state that is newer than the last recorded position; one that has passed that position again before the check; a rollback of the whole Docker storage.
3. **Interface for P2-1.** An unresolved design prerequisite. No mechanism is chosen or approved. Requirements:
   - `nexus_migrator` has no direct access to the host's file system.
   - No unnecessary exposure of credentials or password verifiers.
   - The statement about provenance is bound to the identity of the cluster that is running now. The system identifier alone is not enough, because a copy has the same one.
   - P2-1 verifies the evidence of the external record itself. It accepts no unchecked statement by the bootstrap, and no environment variable can replace or skip the check.
   - P2-1 still compares the complete approved database state independently (P-2).
4. **Observer in local Compose.** The one-shot observer is the recommended direction. Its exact implementation, how it verifies the running image, its access to the data volume, and the behaviour of Docker Desktop and the file systems are not verified. They wait for the separately authorized experiment. The data volume later contains password verifiers.
5. **Whole-storage rollback.** The record is outside the data volume but may be in the same Docker storage. A snapshot or rollback of that storage can restore both, and the checks then find nothing. This limit is accepted (P-1), not solved.

**Order**

1. D-28: digest design and the preparation gate (section 5.8; pass criteria: D-28g, section 5.8.1). The gate must pass before the implementation of package BP begins (D-28e), and so before the provenance implementation is considered complete (P-4).
2. Resolve the ctime experiment and the interface for P2-1.
3. Complete package BP. Its design includes the definition of the log position (detail 2 above).
4. Verify on a fresh project cluster: OID 10, the administrator's attributes, the predefined roles, and the catalog access of this project's `nexus_migrator` (section 5.7.1).
5. Only then collect formal P2-1 comparison evidence, in the qualifying Stage 1 CI run.

D-11a is required before package 1 as a decision, and that decision is made. **Package 1: AUTHORIZED WITH LIMITS** on 2026-12-29 (section 5.9), separately and before the steps above. Its results before step 5 are not formal evidence. Each step above needs its own authorization; none is given.

**Before Stage 1 and in Stage 1.** S1-18 and S1-19 stay complete Stage 1 tests; nothing in them is removed or weakened. Section 5.3.1 corrects the wording of S1-19. The earlier checks are preparation. They never count as formal Stage 1 evidence and never replace a Stage 1 test.

| Subject | Preparation, before formal evidence | Qualifying Stage 1 CI run |
|---|---|---|
| Image digest (D-28) | Step 1: the index digest and the `linux/amd64` digest are recorded, pinned and verified as PostgreSQL 18.7, before and after pinning (D-28g, section 5.8.1) | S1-18 in full, on two new clusters of the pinned digest. A wrong pinned value stops the comparison |
| Catalog access (D-22b) | Step 4: this project's `nexus_migrator` can read every catalog column that the comparison needs, and sees the same rows as an administrator | S1-13 and S1-19 in full, with a real login as `nexus_migrator`: including the rows that the comparison handles and the refused direct reads (section 5.3.1) |
| OID 10, administrator, predefined roles | Step 4: read on a fresh cluster | Again, through the comparison itself (S1-02, S1-03) |
| Bootstrap: provenance, roles, default privilege, boundary | Step 3: the tests of package BP, for first and later runs | The Stage 1 clusters are set up by the completed package BP. P2-1's own provenance check is new and has no S1 number yet |

This agrees with revision 11, which also takes measurements first and only then makes the complete run that counts as evidence. One point differs: the owner decides on D-22b after that run, T-8, the owner review and the resolution of findings, and before formal Stage 1 acceptance, not before the run (section 5.3.1). Until then D-22b stays Conditional. The owner's reproduction (section 5.5) still follows the complete CI run.

### 5.8 D-28: PostgreSQL image digest

*Approved by the project owner, 2026-12-29 (mark **U**, 13:30; D-28g: section 5.8.1).* These are approvals of design and policy only. The status of D-28 does not change: **approved in principle, verification pending, not carried out.** **No digest value is approved.** A value in revision 11 or in any other archived record is not automatically approved.

| Decision | Content |
|---|---|
| **D-28a** Trusted source | Covers the PostgreSQL image only. The index digest and the `linux/amd64` platform digest are obtained from the official PostgreSQL image registry. Both are retrieved a second time, independently, and compared. It is confirmed that they identify PostgreSQL 18.7. The exact values then need a later, explicit owner decision |
| **D-28b** Pinning and representation | SHA-256 notation: `sha256:` followed by 64 hexadecimal characters. The image is pinned by its index digest, and the readable tag `postgres:18.7-trixie` stays beside it. The `linux/amd64` digest is recorded separately. How the running image is observed and compared is deferred to the planned observer experiment (section 5.7.4, unresolved detail 4) |
| **D-28c** Fail closed | A missing, malformed, unobservable or mismatched digest means refusal, and the reason is reported clearly. Nothing is changed in the database, the volumes or the provenance record. There is never a fallback to validation by the tag alone |
| **D-28d** Two verifications | **Preparation:** establishes the digest values for the owner's approval, and satisfies P-4. **S1-18:** a separate, later verification in Stage 1, on two fresh clusters with the pinned image. The preparation does not mean that Stage 1 has passed. D-28 stays verification pending until all its required evidence is complete |
| **D-28e** Package BP | The preparation gate of D-28, below, must pass before the implementation of package BP starts, and so before its completion. Full verification of D-28 follows once package BP is available. "Before completion" is no permission to begin the implementation early |
| **D-28f** Digest changes and local volumes | An unexpected change of the digest is refused. Existing database volumes and provenance records are preserved. Nothing is deleted or recreated automatically. Recovery or recreation needs a separate explicit owner decision and a data-preservation plan (section 5.7.4). A material change of the image invokes the complete sequence of L-4d (section 5.3.2) |
| **D-28g** Preparation-time verification | Exact source, two independent retrievals, version check on the image itself, checks after pinning, evidence and failure handling: section 5.8.1. It makes D-28a, D-28d and the preparation gate below precise and replaces none of them |

**Two milestones** (clarified by the project owner, 2026-12-29, 13:37). They are distinct, and neither has been reached.

*Preparation gate: must pass before the implementation of package BP starts*

1. The index digest and the `linux/amd64` digest of the PostgreSQL image are obtained from the approved source (D-28a, D-28g).
2. Both values are independently verified by a second retrieval, and PostgreSQL 18.7 is confirmed from the image addressed by digest (D-28g).
3. The project owner explicitly approves the exact values.
4. After separate authorization, the approved index digest is pinned in the three locations: `compose.yaml`, `ci.yml` and `docs/ONBOARDING.md`.
5. The post-pinning preparation-time verification is completed: every check in section 5.8.1 passes, and the project owner reviews the evidence and separately records that the gate has passed. This satisfies P-4.

*Full verification of D-28: later*

1. Package BP is first separately authorized and implemented.
2. S1-18 is then performed on two fresh clusters with the pinned image.
3. Only after the required S1-18 evidence passes may D-28 be considered fully verified.

Passing the preparation gate does not mean that S1-18 has passed, that Stage 1 has passed, or that D-28 is fully verified. There is no circular dependency within D-28: package BP waits for the preparation gate, not for S1-18, and S1-18 follows package BP. All other prerequisites of package BP and of Stage 1 are unchanged. Each step needs its own authorization; none is given.

**Still NOT AUTHORIZED:**

- obtaining or independently verifying actual digest values, and any execution of digest verification, before or after pinning;
- Docker operations and image pulls;
- editing `compose.yaml`, `ci.yml` or `docs/ONBOARDING.md` to pin a digest;
- the implementation of package BP;
- migration execution, in any environment.

#### 5.8.1 D-28g: preparation-time verification

*Approved by the project owner, 2026-12-29 (mark **U**; recorded in the owner's message of 14:07 UTC).* Design only. **Nothing here has been performed,** and nothing here authorizes a retrieval, a Docker operation, a pin or a CI run.

**Timing.** The preparation of D-28d has two parts, one on each side of the pin:

| Part | Gate steps | When |
|---|---|---|
| Retrieval and independent verification | 1 and 2 | Before the owner approves the exact values (step 3) |
| Post-pinning verification | 5 | After that approval and after the separately authorized pinning (step 4) |

**Source.** The Docker Official Image `docker.io/library/postgres:18.7-trixie`. When it is pinned, the readable tag stays beside the immutable index digest.

**Before the approval of the exact values**

- The index digest and the `linux/amd64` digest are each retrieved twice, with different tools and in separate sessions. Separate machines or networks are not required.
- Each retrieval independently queries the official registry. No result is copied from the first retrieval into the second, and no cached response is reused.
- Both retrievals return the same index digest and the same platform digest.
- The index explicitly references the retrieved `linux/amd64` digest.
- PostgreSQL 18.7 is verified from the image addressed by digest itself. Tag names, registry metadata and image descriptions alone are not sufficient. The actual version output is retained and associated with the digest-addressed image.

**After pinning.** All six checks must pass:

1. `compose.yaml`, `ci.yml` and `docs/ONBOARDING.md` each contain the approved index digest beside the readable tag.
2. The recorded `linux/amd64` digest equals the separately approved platform digest.
3. The pinned index still explicitly references that platform digest.
4. The image addressed by the pinned digest is `linux/amd64`.
5. That image reports exactly PostgreSQL 18.7.
6. CI passes on the same recorded commit that contains the digest pins. The commit that the run actually checked out is read from the run's own output and must equal the recorded SHA. A pull-request run that tests a temporary merge commit is no evidence for any other commit. A run triggered by the push of the final merged commit to `main` qualifies if its tested SHA equals the recorded SHA. A successful run on a different commit is not sufficient.

**Evidence**

- the exact commit SHA;
- UTC timestamps of both retrievals and of the post-pinning verification;
- tool names and versions, and the exact commands;
- raw registry responses or equivalent retained outputs;
- the actual PostgreSQL version output, associated with the digest;
- the CI run identifier or link, and the exact commit SHA that the run tested;
- an explicit pass or fail result for every check;
- SHA-256 checksums of the archived evidence files.

The project owner reviews the evidence and separately records whether the preparation gate passed.

**Evidence archive.** Under the existing `Nexus-Evidence` root, outside the repository. Neither folder exists yet.

| Evidence | Folder |
|---|---|
| Retrieval and verification before the approval of the exact values | `YYYY-MM-DD-d-28-prep-1-retrieval` |
| Post-pinning verification | `YYYY-MM-DD-d-28-prep-2-post-pinning` |

- Repeated or failed attempts are preserved. A further attempt gets its own folder with the suffix `-round-2`, and so on.
- Each folder contains numbered raw outputs, `SUMMARY.md` and `SHA256SUMS`. The checksum file covers all other files in the folder.
- The folder names and the hashes of the `SHA256SUMS` files are recorded in the roadmap only after the corresponding evidence exists.
- These archives stay separate from revision 11 and from the future S1-18 evidence.

**Failure.** Any missing, ambiguous, unobtainable or mismatched result means that the preparation gate has **not passed**. There is no fallback to the tag alone, no silent substitution of a digest and no automatic acceptance of a different one. Any different digest requires a fresh, explicit owner approval.

**Not included and not authorized**

- the observer experiment, and any observation or verification of the running Compose image (D-28b);
- the digest tests of package BP (section 5.7.2) and its implementation;
- S1-18 and Stage 1 acceptance;
- package 1 (authorized separately and with limits: section 5.9);
- migration execution.

The preparation-time verification does not depend on the observer experiment or on S1-18. The gate is only one prerequisite of package BP. The others, and those of Stage 1, are unchanged.

### 5.9 Package 1: authorization and its limits

*Authorized by the project owner, 2026-12-29 (mark **U**, 15:11 and 15:14).* First a read-only preflight, then steps 1 to 6 of its plan. This is an authorization to write code, tests and these records. It changes no decision above, passes no gate, and closes neither risk 29 nor risk 30.

| Step | Authorized content |
|---|---|
| 1 | Record this authorization here and in [PHASE_2_PLAN](../PHASE_2_PLAN.md) |
| 2 | The guarded connection, according to the approved guard decisions, and a rollback-only test harness. No way to commit |
| 3 | The catalog inventory and the manifest code. Tests use temporary manifests only |
| 4 | The three expected states; comparison of roles, privileges and objects |
| 5 | Comparison of functions, policies and triggers; the SEC-L4 equivalent and P2-1b |
| 6 | Static checks and tests without a database, only if they need no installation and no change of the environment |

**Limits**

- Revision 11 is a draft reference only. Adopted owner decisions and approved specifications take precedence. Unapproved details of the draft are not binding.
- **D-16c and D-22b stay Conditional.** Their proposed mechanisms may be written for review. They are not approved decisions and not unconditional acceptance gates.
- Unchanged: `env.py`, `platform/db/migrations.py`, the bootstrap, Compose, CI, migration revisions and dependencies.
- No provenance mechanism and no trust mechanism for an official manifest is invented or implemented. No official manifest is created without the approved image digest.

**Not authorized**

- starting containers, creating or using a local PostgreSQL cluster, and executing database tests. Each needs a separate request;
- connecting the comparison to `env.py` and changing the existing tests of section 6 (step 7 of the plan);
- package BP, Stage 1, the CI safeguard, migration execution, or a wider scope.

**Status, 2026-12-29.** Steps 1 to 6 are written. The static checks and the tests without a database pass. The database tests are written and passed one limited local run, recorded below. No comparison can pass: the origin of the cluster and an official manifest are unmet in every report.

**Limited PostgreSQL validation, 2026-12-29.** *Authorized separately by the project owner, for three test modules on a new disposable local cluster only.* It is validation evidence, **not acceptance of package 1**, and no formal Stage 1 evidence.

| Module | Result |
|---|---|
| `test_guarded_connection.py` | 44 passed |
| `test_comparison.py` | 41 passed |
| `test_comparison_gates.py` | 29 passed |
| **Total** | **114 passed, none failed** |

- **Server:** PostgreSQL 18.7 from the local image `postgres:18.7-trixie`, `sha256:5bf055c7e002b432aea71501b03b09c53097f68e4456a87529efb48637fae579`. This is a record of what ran, **not an approved official digest** (section 5.8).
- **Coverage:** the tests cover M1 and M2 (below), L4 (`executemany()` checks its statement also when there are no rows) and N1 (no operation starts inside an open transaction block of the driver; tested on the server with a savepoint).
- **Procedure:** this was the third attempt. The first stopped at a mistake in `test_operation_needs_the_lock_timeout`, which never reached the check it names; one line of the test was corrected, and the test now reaches and passes that check. In the second, the server stopped before any test ran. The first start of the third attempt was aborted before pytest by an error in a temporary checker script outside the repository. After its correction, a second container was started, and the successful run used that one.
- **Isolation:** no Alembic command and no migration ran. The disposable cluster was removed and the cleanup verified. The run left the working tree unchanged.
- **Evidence:** preserved in a separate local evidence archive, which is not part of this repository.

**Unchanged by this run**

- Stage 1 is not accepted, and the code is not integrated: `env.py` and `platform/db/migrations.py` are unchanged and not connected to it.
- D-16c and D-22b stay **Conditional**. The origin of the cluster and an official manifest stay unmet. That these tests passed does not make any comparison report a passed one.
- Still open from the reviews: **L5** (an error while iterating over or scrolling a cursor can go unrecorded if only library code sees it), **N2** (a row counts as handled once the comparison has gone through it, which does not show that it was compared), **N3** (the privileges stored in `pg_init_privs` are not read; the design is approved since 2026-12-30, section 5.10, but not implemented, so the finding stays open) and **L9** (below).

**Corrections after the review** *(instructed by the project owner, 2026-12-29; the message is logged at 15:58 UTC and states no time itself)*. They apply the decisions above and change none of them.

| Finding | Correction |
|---|---|
| M1 | A transaction block of the driver is checked when it is entered, not only when it is requested. One taken before the operation can no longer end in a commit (D-13a) |
| M2 | The guard's own statements, the state query included, are never prepared, so migration SQL cannot replace them |
| M3, L3 | An unknown or missing catalog, and a number of rows that differs from the number **handled**, are differences under D-25a. The report is then also marked incomplete. This does not close D-22b |
| L1 | A dependency whose target does not exist is an error in the P2-1b check |
| L6 | The grantor of the default-privilege entry of D-11b is compared |
| L7 | Missing, unexpected and dropped columns of the version table are differences |
| L8 | `pg_init_privs` stays: it is one of the 59 compared catalogs of D-22b, whose rows must all be handled (section 5.3.1). An entry that does not belong to an object of `initdb` or of an extension is a difference |

**L2, accepted for now as a conservative limitation.** P2-1b treats a dependency on a whole table as a dependency on each of its columns. It can therefore refuse an index because of a column that the index does not use. It errs only towards refusal. This does not change P2-1b or D-5a.

**L9, not done:** nothing connects the comparison's result to the guard yet. That belongs to step 7.

### 5.10 N3: privileges stored in `pg_init_privs`

*Approved by the project owner, 2026-12-30 (mark **W**), as eight separate decisions.* These are approvals of design only. **Nothing here is implemented or tested.** They authorize no code, test, database, container or migration, accept nothing and pass no gate. Finding N3 (section 5.9) stays open. D-22b stays **Conditional**; D-22c, D-25a and L8 keep their status and conditions.

**N3-1, validity of every entry.** "Every `pg_init_privs` entry must have a valid target, column number, `privtype` and origin and, where its contents are compared, a valid ACL. An entry that fails is a difference (D-25a). An entry whose target is missing, or does not belong to `initdb` or an extension, remains a difference under L8."

**N3-2, comparison of the contents (option B).** "The system manifest also records each `pg_init_privs` entry with its `privtype` and `initprivs`. When a manifest is given, missing, extra and changed entries are differences. Without one, every live entry is still validated under N3-1 and N3-7, including the ACL validity rules; the contents are not compared with a manifest, and the report says that the system objects were not compared."

**N3-3, manifest format 2.** "The manifest format is the JSON integer 2. It has 43 count lines: the 42 of format 1 and one for `pg_init_privs`, in the same byte order. No other header field, existing record, ordering or serialization rule changes. Every other format value, including 1, 3 and `2.0`, is refused without conversion."

**N3-4, permitted targets.** "Targets are accepted only in `pg_class`, `pg_proc`, `pg_type`, `pg_language`, `pg_namespace`, `pg_foreign_data_wrapper` and `pg_foreign_server`. In `pg_class`, `relkind` must be `r`, `p`, `v`, `m`, `S` or `f`. `objsubid` is 0, or for `pg_class` the number of an existing column that is not dropped, including system columns. Indexes, composite-type relations, TOAST tables, true array types, multirange types, large objects, temporary objects and every other target are invalid."

**N3-5, array types in function identities.** "For every argument type of a target function that is a true array type with non-plain storage, the element type's `typarray` must be that array type. Otherwise the entry is invalid. `int2vector` and `oidvector` have plain storage and keep their own names, so the rule does not apply to them."

**N3-6, record identity and duplicate records.** "The key is (`pg_init_privs`, `<catalog> <object type>`, identity). Columns add ` column` to the type and the column number to the identity. OIDs are not recorded, and `privtype` is not in the key. Live entries that share a key are all invalid and are reported once as a group. A supplied manifest with a duplicate key is refused with `ManifestError` before the comparison starts. Writing a manifest with a duplicate key raises `ManifestError`. This key identifies a record. It is separate from the identity of an entry inside `initprivs`, which is (grantor, grantee, privilege) and is governed by N3-7."

**N3-7, invalid entries, ACL items and outcomes.** The approved text, with the final clarifications:

> An entry is invalid if it breaks N3-1, N3-4, N3-5, N3-6 or N3-8, or if its `initprivs`:
>
> - is NULL, is not a one-dimensional array, has no items or contains a NULL item;
> - contains an item that has no privilege, or that is not valid `aclitem` input after conversion to text, or that does not equal itself after conversion back. This covers unknown roles, unknown privilege or grant-option bits, and a grant option without its privilege;
> - contains two items with the same grantor and grantee, compared by OID.
>
> These checks run on the stored items before `aclexplode` is used. The absence of an entry is never treated as an empty ACL.
>
> Each invalid entry is reported as a difference, and the report is marked incomplete and does not pass. Inspection continues, valid entries and all other catalogs are still compared, and every difference stays in the report. No found manifest is written, hashed or returned.
>
> If data cannot be read, or the database reports an error, the operation aborts without a report. Diagnostics kept from it must be labelled as partial and are not a comparison result.
>
> In a manifest record, `initprivs` is a non-empty list of [grantor, grantee, privilege, grant option], in strictly ascending order of (grantor, grantee, privilege). Two entries that differ only in the grant option are duplicates. The writer and the reader apply the same rule: the writer before it produces any output, the reader before the comparison starts. A violation raises `ManifestError`, and no file is left.
>
> Writing a manifest from invalid data raises `ManifestError` and leaves no file.

**N3-8, origin.** "`i` requires a target OID below 16384. `e` requires a target that is an extension member in the live database. These are structural checks and never prove origin. When a manifest is given, the target's record and the entry's record must both match it. Only an approved official manifest, together with the cluster-origin requirements, can support a claim of trusted origin."

**Clarifications** *(confirmed by the project owner, 2026-12-30, 18:25)*

- **ACL validation does not depend on a manifest.** The ACL checks of N3-1 and N3-7 apply to every live entry, whether or not a manifest is supplied.
- **The writer refuses any invalid data,** not only a malformed ACL list. An invalid target, column number, `privtype` or origin, or a duplicate key, also raises `ManifestError` and leaves no file.
- **`array_ndims(...) IS NULL` fails validation.** PostgreSQL returns NULL for a zero-dimensional array. NULL is never a passed check.

**Explanation**

- The number of compared catalogs stays 59 (section 5.3.1). `pg_init_privs` stays evidence for classification; its entries are now to be recorded as well.
- Implementing these decisions is a material change (section 5.3.2). No Stage 1 evidence exists yet. The 114 local tests of section 5.9 ran on code without these rules and are no evidence for them.

**Planned local validation: NOT PERFORMED, not authorized.** N3-G1 to N3-G5 are checks of this section only. They are not the project gates G1 and G2, and the state of those gates says nothing about them. This list is a plan, not evidence of execution or qualification. It does not replace S1-13, S1-18, S1-19 or T-8.

| Check | Content | State |
|---|---|---|
| N3-G1 | Inventory of the real entries on a fresh 18.7 cluster | **NOT PERFORMED** |
| N3-G2 | Every legitimate entry passes, malformed ones are refused | **NOT PERFORMED** |
| N3-G3 | No duplicate keys in the real data | **NOT PERFORMED** |
| N3-G4 | Identical format 2 manifests from two fresh clusters, unchanged after the bootstrap | **NOT PERFORMED** |
| N3-G5 | Round trip of the file, refusal of other formats and altered files, malformed ACLs, and preservation of other differences. Planned tests: [TESTING](../TESTING.md) §5.5 | **NOT PERFORMED** |

**Relationship to revision 11.** This section applies where the specification differs: format 1 and its count lines (section 2.4), and the use of `pg_init_privs` (section 2.3 and Appendix A). Revision 11 itself stays unchanged as archived evidence; the next version of the specification and of the Stage 1 plan must include this section.

## 6. Known conflicts with the repository

Recorded, not resolved. Changing tests, code or configuration needs separate authorization.

| Where | Conflict |
|---|---|
| `test_version_table.py`, `test_alembic_ignores_the_phase_1_version_table` | Expects `alembic current` to succeed beside an old `public.alembic_version`. D-10 requires the comparison to fail |
| `test_version_table.py`, fixture `version_table`; `test_migration_guard.py`, `_create_version_table` and `test_a_locked_version_table_fails_once` | Commit as `nexus_migrator`. N-2 allows fixture commits on administrator connections only |
| `test_bootstrap.py`, `test_a_planted_system_function_is_not_run` | Commits as `nexus_app`. N-2 requires fixture commits to use administrator connections only. |
| `test_migration_guard.py`, `test_timeout_is_two_seconds_and_ends_with_the_transaction` and the tests that call `autocommit_block()` | Commit through, or use `autocommit_block()` on, the product engine. The P2-1 guard must refuse both (D-13a, A-13) |
| `test_migration_guard.py`, `test_a_locked_version_table_fails_once` | Sets `statement_timeout` = `10s` for `nexus_migrator`. D-16c would refuse that starting value |
| Bootstrap; `test_bootstrap.py`, `test_phase_1_database_keeps_its_version_table` | The bootstrap accepts an old `public.alembic_version`, and the test expects that. The comparison (D-10) and the bootstrap (D-11b) must refuse it |
| Bootstrap, `cluster.py` | Reports every object in `nexus`, and the grants there, as a difference, so a run after the first table migration would fail. D-11b requires the boundary of section 5.7.2 |
| Bootstrap, `cluster.py` | Checks the owner, definition and privileges of `nexus_meta.alembic_version`, but does not read its rows. More than one row or an unknown revision is therefore not reported. L-1b requires that both are refused |
| Bootstrap, `cluster.py` | Leaves out the administrator by comparing with `current_user`. The comparison runs as `nexus_migrator` and cannot do that: `nexus_dev`, the administrator of today's CI and local clusters, would count as an unknown Nexus role. D-11a gives the rule for both |
| Bootstrap, `cluster.py` | Does not report an unknown superuser or any other extra role without a Nexus name (risk 29). It accepts whichever superuser runs it as the administrator. D-11a requires the full role inventory and OID 10 |
| Bootstrap, `cluster.sql` and `cluster.py` | Does not set the default-privilege entry of section 5.7.2, and reports every entry of `pg_default_acl` as a difference. A comment in `cluster.sql` leaves these privileges to migrations. D-11b requires the bootstrap to set and verify the entry |
| Bootstrap, `cluster.py` | Accepts PostgreSQL 18.7 **or a later 18.x**, and does not check the origin of the cluster. D-11a covers 18.7 and eligible clusters only |
| `cluster.py`, `compose.yaml` and `ci.yml` | No provenance record exists. The bootstrap treats every cluster without Nexus roles and schemas as new. In the CI job `backend`, PostgreSQL is a service container that starts before the job's steps, so no step can observe the empty volume. Section 5.7.4 requires both |
| Database tests, `conftest.py` | Reset one cluster and run the bootstrap on it as new, many times. Section 5.7.4 allows one first run per cluster and refuses a cluster that was reset beside its completed record. The tests must change with package BP; The replacement test strategy remains open and must be resolved as part of package BP. |
| Roadmap §1.1 (Phase 1 decisions, item 7) and `compose.yaml` | Image digest pinning is **Open** there, and that stays the implementation status for every image. D-28 is an approval in principle for the PostgreSQL image only: `compose.yaml`, `ci.yml` and `docs/ONBOARDING.md` name it without a digest, and no digest has been verified |
