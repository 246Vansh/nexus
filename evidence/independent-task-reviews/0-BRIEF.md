# Brief for the independent task reviews (2026-12-16)

One fresh reviewer per item: Tasks 3, 4, 5, 6, 7, 8 and C1 of the parent plan. You wrote none of this work and you review only your item.

**Paths** (from `C:/Users/Admin/Downloads/nexus`)

- Parent plan: `docs/superpowers/plans/2026-12-12-g2-security-prototype.md` (your task's section, plus Global Constraints, Review Focus, §3, §6 and §8)
- Specification: `docs/decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md` (large: find sections by heading), `docs/DATABASE_DESIGN.md`, `docs/TESTING.md`
- Implementation: `prototypes/g2-db-security/` (working tree; much of it is not committed) and `prototypes/g2-celery-engine/` (C1)
- Evidence: `prototypes/g2-db-security/EVIDENCE.md` (§9 to §12) and `prototypes/g2-db-security/evidence/task2-acceptance/` (file 10: raw full live run; file 11: raw C1 run)

**Order of work**

1. Read the specification, then the implementation and tests. Form your own findings first.
2. Only then read EVIDENCE.md for your task. Say which of your findings are already recorded there, and judge each recorded disposition yourself. An earlier review is not a reason to pass something.
3. Check the raw test output before asking for another test. Name a specific gap if you want one.

**Two separate verdicts are required**

- **Specification compliance:** every row of the task's test table and every requirement of the ADR sections it implements. List each deviation.
- **Code quality:** correctness, security, maintainability, and whether each test would fail if the rule it names were broken.

**Severity:** High (a boundary or a required property is broken), Medium (a real defect or a missing required check), Low, Info. Give `file:line`, a concrete failure scenario, and a proposed fix for each. Mark what you proved and what you only infer.

**Limits**

- Do not change any file except your own report. Do not fix anything. No Git writes.
- Do not connect to the database, run live tests, or touch Docker. Other reviews run at the same time, and live tests truncate shared tables. If you need a live check, describe it in the report (exact SQL or test) and the controller will run it.
- Do not read or print `.env`.
- Database-free tests are allowed, in WSL:
  `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu-22.04 -e bash -lc 'cd /mnt/c/Users/Admin/Downloads/nexus/prototypes/g2-db-security && PYTHONPATH=tools .venv/bin/python -m pytest -p nodb_guard -q -W error -p no:cacheprovider <path>'`

**Report:** save it to `prototypes/g2-db-security/evidence/independent-task-reviews/REPORT-<item>.md`, at most about 120 lines: what you read and ran; the findings table; a compliance table against the plan's test rows; what you did not check; requested live checks; the two verdicts (`APPROVED`, `APPROVED WITH LOWS` or `NOT APPROVED`; an open High or Medium means not approved).
