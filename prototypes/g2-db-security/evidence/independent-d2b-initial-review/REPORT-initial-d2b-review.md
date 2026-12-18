# D2b independent security review, Task 2: final report

All work is finished. Phase A was written to `phase-a.md` before I opened EVIDENCE.md. No Phase A verdict changed in Phase B.

## 1. Verdicts

| Question | Verdict |
|---|---|
| D2b gate ("No open High or Medium finding") | **Not satisfied.** No High. I found no Medium defect in the code or the live catalog. One Medium is open: SR-1 (process), only for its "at stage M020" clause. A second Medium, the SEC-L4 residual, is recorded as accepted by the project owner (EVIDENCE s8.13). I count it as accepted, not open; I cannot verify the acceptance itself. |
| SR-1 | **Partly satisfied.** An independent live comparison now exists at M080, with no real difference in either direction. M020 was not observed. Catalog row provenance supports most of it, but not all. |
| Step 10 as a whole | **Partly satisfied.** Open: SR-1 at M020; live proof that planted objects are detected (A-1); the Lows below. |

## 2. Findings

**High:** none.

**Medium**
- **SR-1 (process, open for the M020 clause).**
  - Evidence: live, see section 4.
  - Smallest fix, either of:
    - (a) With owner approval, build a separate disposable cluster with B0, 010 and 020 only. An independent reviewer then runs a stage-filtered read-only comparison. My `compare.py` is written for M080 and needs a `since` filter first.
    - (b) The owner rules in writing that the M080 comparison plus the provenance evidence is enough.

**Low**

| ID | Location | Scenario | Evidence | Smallest fix |
|---|---|---|---|---|
| A-1 | `tests/test_privileges.py:440-460`, `481-493` | A planted view in `nexus`, a planted table in `nexus_meta` and a grant to a `pg_*` role are proven detected only with in-memory items. No test plants a real one. EVIDENCE s8.8 says the CQ-1/CQ-2 reviewer asked for exactly these three to be shown failing; I found no record in s8.9 to s8.15 that it was done. | Read. My live read-only control lowers the risk: pointed at the system schemas, the oracle's own SQL readers returned all 145 real views and 19 real `pg_*` grants. The comparison also flagged a view renamed into `nexus`. | Three harness tests in BEGIN…ROLLBACK, one per case |
| A-2 | live catalog | Three catalog rows were rewritten by committed transactions after M080: the `nexus_mailer` role setting (xid 3591), `mail_record_token` (5401) and `auth_consume_token` (5939). I found nothing in the current project files that explains them. Present values equal the spec and the migration files. | Live (xmin) and grep. Cause unknown; EVIDENCE sections outside my scope might explain it. | Identify the cause, or rebuild before the final acceptance run |
| A-3 | `tests/test_migrations.py:880-904`, `962-1047` | The SEC-L4 F1/F2 tests commit hostile objects to the live database and clean up afterwards. A hard kill can leave them, including code that grants CREATE to `nexus_app`. EVIDENCE s8.13 partly admits this. | Read | Run them on a throwaway database, or scrub at session start |
| A-4 | `scripts/apply.py:438-475` (gate query) | A migration can commit a migrator-owned SECURITY DEFINER function that `nexus_app` may execute and that grants CREATE later. The gate cannot see it. It needs a trusted author to be malicious or careless, and the oracle would flag the function after commit. This is the same class as the accepted risk "any code planted by a migration". | Static acceptance executed; effect reasoned | Run the full oracle comparison inside the migration transaction (same fix as SR-3) |
| L-3 | `scripts/apply.py:328` | `OWNER TO x, …` is accepted | Executed, database-free | Match anywhere in the statement; fail closed |
| L-6 | `tests/privspec.py:706` | Changing the provisional function's arguments does not change the lock | Executed | Add the argument count |
| L-7 | `scripts/apply.py:323-378` | `ſET ROLE …` (long s) is accepted. Fails safe: PostgreSQL rejects it. | Executed | `re.ASCII` |
| SR-3 | `scripts/apply.py` static checks | Accepted: grant option, `nexus_meta` USAGE, ledger SELECT, PUBLIC and `pg_monitor` grants, default privileges to PUBLIC, DISABLE RLS, a definer function, a view over tokens. The gate closes only the schema-CREATE part. | Executed | As A-4 |
| R-1 | `tests/g2db.py` connect helpers | A later traceback option (`-l`, `--full-trace`, `--tb=long`) brings the password leak back | Read | Sanitising wrapper around connect |
| N-1 | `tests/conftest.py` | The option check detects but does not prevent, and only when selected | Read | Session-start hook |

**Info**
- A-5: 11 of the 26 Task 2 commits (all dated 2026-12-14) use a personal identity. The SEC-L4 gate, its tests and migrations 030 to 080 are uncommitted.
- A-6: `tests/mail_helpers.py:54-61` (Task 8) commits a guard disable/enable as superuser. The Task 2 privilege mutation tests themselves roll back.
- A-7: plan s4.4 still records the old lock value `8361359c…`; the current one is `b3905696…`.

## 3. Tables

**D2b scope**

| Item | Result |
|---|---|
| Rebuild safety | Pass (read). Bootstrap refuses a non-fresh cluster. It is not atomic across segments; recovery is to recreate the container. |
| Default ACL form | Pass (live). 12 global rows, owner only. |
| Migrator database privileges | Pass (live). CONNECT only. |
| Settings scoping | Pass (live). 5 rows, all for `nexus_g2`. |
| Ledger ownership and permissions | Pass (live). Migrator only; no triggers or policies. |
| Ledger atomicity | Pass (read, plus unit tests executed); live tests reported only |
| Checksum handling | Pass (live). 8 of 8 match my own SHA-256. |
| Harness mutations rolled back | Pass for the Task 2 privilege tests (read). Exceptions: A-3, A-6. |
| No secret in output | Pass with default options (database-free test executed). Residual: R-1, N-1. |
| D8 items not security-relevant | Confirmed, below |

**D8**

| # | Item | Security-relevant? |
|---|---|---|
| 1 | Eager migrator fixture | No: a non-superuser connection |
| 2 | Weak POSIX `--force` test | No: `gen_env.py` sets 0600; only the test is weak. The Windows ACL on `.env` is limited to Administrators, SYSTEM and Admin. |
| 3 | Wide-scope finalizers under the item's gate state | No today: the only wide-scope fixture has no finalizer. Reassess if one is added. |
| 4 | Private `_gate_open` read | No |
| 5 | Walrus readability | No: cosmetic |

None needs to be pulled into Task 2.

**Earlier findings**

| ID | Status |
|---|---|
| SC-1 | Closed. 16 of 17 lock mutations change the lock; the exception is L-6. |
| CQ-1, CQ-2 | Closed in code; the live comparison is clean. The requested live demonstration is missing (A-1). |
| CQ-3 | Closed (read; structural test passes) |
| D2b-1 | Closed for default options; R-1 and N-1 remain |
| SR-1 | Open for M020 only |
| L-3, L-6, L-7, SR-3, R-1, N-1 | All open, Low |

**Acceptance criteria (plan s8)**

| # | Status |
|---|---|
| 1 | C-1 to C-5: the named tests exist and the live state agrees at M080; their passes are reported only. C-6: confirmed. C-7: ADR still Proposed. |
| 2 | Reported only (433 at first GREEN; 642 later at M020) |
| 3 | R2 reasons are recorded (EVIDENCE s8.2). R1 is in s8.1, outside my scope. Not verified. |
| 4 | Not observed at M020. Zero differences at M080. |
| 5 | All five mutation tests exist (read); passes reported only |
| 6 | Tests pass in my database-free run. My hand-typed ADR matrix equals the YAML. |
| 7 | Unit part passes; ledger reach confirmed live; live lock tests reported only |
| 8 | Tests exist; passes reported only. Live now: no non-owner CREATE, and the gate query returns False. |
| 9 | Not met: SR-1 |
| 10 | Not verifiable by me (needs docker and root). EVIDENCE s8.14 describes a session reconciliation but does not state `neither=0`. |
| 11 | Not met as written: personal identity on 11 commits, and later-task files now exist. No remote is configured. The ADR is outside this git repository, so "unchanged" rests on its file date (2026-12-12 15:04) and its Proposed status. |

## 4. Live comparison

**What was compared (M080, as `nexus_migrator`, read only, my own queries):**
- My hand-typed ADR matrix equals the YAML: 14 table-level and 197 column-level grants, 12 functions, 2 types. For the lookup owner, the ADR says only "minimal columns", so I used the YAML's list there.
- The YAML equals the live catalog both ways:
  - 10 tables, 90 columns, 12 functions, 2 standalone types, 5 SECURITY DEFINER functions;
  - all ACL kinds with grant option and grantor, 12 default ACLs;
  - 9 roles, 8 memberships (3 built in), 5 settings rows.
- Effective privileges for all 26 roles and PUBLIC: 2,160 table, 9,720 column, 162 schema, 324 database, 324 function, 54 type and 1,540 role-reach checks.
- All 12 function bodies are identical to the files. All 8 ledger rows match.

**Every difference:** one, and it is not a defect. PUBLIC has UPDATE on `pg_catalog.pg_settings`. That is PostgreSQL's initdb default (it equals `pg_init_privs`); my expected value was wrong.

**What it establishes for M020:**
- **Direct (the row was last written at or before M020):**
  - the 5 nexus memberships, all 4 database owners and ACLs, all 12 default ACLs;
  - the `nexus_meta` and `public` schema rows, 4 of 5 settings rows;
  - the constraints, indexes and column defaults in `nexus`;
  - owner dependencies for both schemas and all 10 tables.
- **Strong:** PostgreSQL's dependency records show when each role first gained access to each object. All 160 (object, column, role) records date from exactly the stage the YAML names. None on a table, column or function dates from M020 or earlier.

**What it does not establish for M020:**
- PUBLIC grants (PostgreSQL keeps no such record for PUBLIC).
- Exact privileges, grant options and grantors on rows rewritten later: the `nexus` schema, the 9 tables and one settings row.
- Effective privileges at M020.
- Which B0 file was used (it has no ledger checksum).

For these there is only inference: nothing unexpected exists now, and no later migration revokes a table grant. This cluster also only passed through M020 on its way to M080; the reported M020 test runs used earlier clusters.

## 5. EVIDENCE.md compared with my results

- **s8.10 (supplemental only):** my evidence contradicts none of its catalog claims. It observed an earlier cluster that no longer exists. I did not use it to raise any verdict.
- **SR-4 acceptance:** it covers 20 generated types. I found 22 with a NULL ACL. The other two are the array types of the two standalone types, and PUBLIC has no effective USAGE on them, so the acceptance is still accurate in effect.
- **Out of date, not contradicted:** s8.10 and s8.11 call SEC-L4 unimplemented; s8.13 supersedes that.
- **Worth noting, from s8.5 and s11.4:** M060 and M070 omit the bracket assertion that the plan requires. The project records this as open for the owner.

## 6. Not verified, and exposure

| Gap | Smallest action |
|---|---|
| M020 live state | Section 2, SR-1 |
| All live test results (433, 569, 642, 825): implementer-reported, raw output not saved | Rerun and save the raw output |
| Superuser-only data (password verifiers, server log) | Read-only check by an authorised person |
| Criterion 10 | Run `reconcile-harness.sh` and save the `neither` count |
| Source of the A-2 rewrites | Ask the implementer, or rebuild |

My one test run was the database-free suite: 369 passed, 456 deselected, matching the reported count.

**Exposure:** the plan's status lines, code comments, commit titles and the package's test results carry implementer claims, including that SR-1 was open and that a Medium was accepted. I saw file names under `.superpowers` but opened none. I opened no other scratchpad folder.

**Compliance:** no project file, database object or row was changed, and nothing was committed. I imported `tests/privspec.py` only to test it as code under review (lock probes and reader control), never for the SR-1 comparison. `.git/FETCH_HEAD` changed during the review; I ran no fetch and do not know what did.

## 7. Evidence files

All in `C:\Users\Admin\AppData\Local\Temp\claude\s\018871932025\scratchpad\d2b\work\`:
- `phase-a.md`
- `ro.py` (read-only connection helper)
- `dump.py`, `live-raw.json` (raw catalog)
- `compare.py`, `live-comparison.txt`
- `m020_provenance.py`, `m020-provenance.txt`
- `funcsrc.py`, `funcsrc.txt`
- `rewrites.py`, `rewrites.txt`
- `reader_control.py`, `reader-control.txt`
- `static_probes.py`, `static-probes.txt` (its "role attribute" line is an error in my probe; `reader-control.txt` has a role-removal probe instead)
- `gate_live.py`, `gate-live.txt`
- `arraytypes.py`, `arraytypes.txt`
- `nodb-suite.txt`

The scratchpad is temporary; copy these files if they must be kept.