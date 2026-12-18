# D2b Phase A (written before EVIDENCE.md was opened)

## Verdict
- D2b gate "no open High or Medium": NOT MET. No High. No Medium in code or in the live catalog. One Medium is open: SR-1 (process), for its stage-M020 clause only.
- SR-1: PARTLY SATISFIED. Live comparison at M080: 0 real differences, both directions. Stage M020 was not observed; most of it is supported by row provenance (below).
- Step 10 as a whole: PARTLY SATISFIED.

## Live comparison (M080)
compare.py, output live-comparison.txt. ADR matrix typed by hand = YAML (14 table-level, 197 column-level grants, 12 functions, 2 types); YAML = live in both directions.
One line reads DIFF: PUBLIC UPDATE on pg_catalog.pg_settings. It is an initdb default (equals pg_init_privs); my expectation was wrong. Not a defect.
Function bodies: 12 of 12 identical to the files. Ledger: 8 of 8 ids, SHA-256 and applied_by.

## What it establishes for M020 (m020_provenance.py)
Ledger row xids: M010 761, M020 762, M030 763 ... M080 768.
Same row version since M020 or earlier (direct): 5 memberships, 4 database rows (owner, ACL), 12 default ACLs, nexus_meta and public schema rows, 4 of 5 role-setting rows, 98 constraints, 24 indexes, 12 defaults, 18 row/array types, all object owner dependencies, 13 columns with no ACL.
pg_shdepend: all 160 (object, column, role) ACL dependencies were created by the stage the YAML names in `since` (8 M010, 66 M050, 69 M060, 17 M070). None on a table, column or function dates from M020 or earlier.
Not established: PUBLIC entries at M020 (pg_shdepend does not record PUBLIC); exact privilege letters, grant options and grantors at M020 for rows rewritten later (nexus schema, 9 tables, 1 role setting); effective privileges at M020; the B0 file (no checksum in the ledger). For these there is only inference: nothing unexpected exists at M080 and no later file revokes a table grant or touches those objects beyond the CREATE bracket.
This cluster passed through M020 inside one migrate run on 2026-12-15 15:30 UTC; the reported M020 test runs were on earlier clusters.

## Findings
Medium
- SR-1 (process): M020 clause open, as above.
Low
- A-1: planted view / nexus_meta table / pg_* grant are tested only with in-memory items (tests/test_privileges.py:440-493). No test plants a real one. My read-only control shows the SQL readers do return real views (145 of 145) and real pg_* grants (19), and the comparison flags them.
- A-2: the live catalog has committed rewrites after M080 that nothing in the current project files explains: nexus_mailer role setting (xid 3591), mail_record_token (5401), auth_consume_token (5939). Present values equal the specification and the files.
- A-3: SEC-L4 F1/F2 tests commit hostile objects on the live database and scrub afterwards (tests/test_migrations.py:880-904, 962-1047); a hard kill leaves them, including CREATE for nexus_app.
- A-4: residual of the gate: a file can commit a migrator-owned SECURITY DEFINER function executable by nexus_app that grants CREATE later (scripts/apply.py:438, static checks accept it). Needs a trusted author; the oracle detects it after commit.
- L-3, L-6, L-7, SR-3, R-1, N-1: all still open (executed for L-3, L-6, L-7, SR-3; read for R-1, N-1).
Info
- A-5: 11 of 26 Task 2 commits (2026-12-14) use a personal identity, against criterion 11. The SEC-L4 gate and stages 030-080 are uncommitted.
- A-6: harness code of Task 8 commits guard disable/enable as superuser (tests/mail_helpers.py:54-61), outside the Task 2 mutation tests.
- A-7: plan s4.4 records lock value 8361359c; the current lock is b3905696.

## Earlier findings
SC-1 closed (executed lock probes). CQ-1, CQ-2 closed in code (read; live comparison clean), with A-1. CQ-3 closed (read; structural test passes in the database-free run). D2b-1 closed for default options (test passes in the database-free run); R-1 and N-1 remain.

## Exposure
Plan status lines, code comments and commit titles carry implementer claims, including that SR-1 is open and that one Medium risk was accepted for SEC-L4. No other scratchpad folder opened.
