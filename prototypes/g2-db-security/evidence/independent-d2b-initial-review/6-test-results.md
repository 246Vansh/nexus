# Test results (reported by the implementing session, not independently confirmed unless you confirm them)

Environment: PostgreSQL 18.7, psycopg 3.3.10, pytest 9.2.0, Python 3.14.10. All times UTC.

| When | Stage | Run | Result |
|---|---|---|---|
| 2026-12-13 | M020 | Full suite, `-W error` (commit `3c4332f`) | 433 passed, 0 failed, 0 skipped |
| 2026-12-14 | M020 | Full suite (reported by the project owner) | 569 passed |
| 2026-12-15, between 13:39 and 14:16 | M020 | Full suite, `-W error`, with the final SEC-L4 gate in `apply.py` | 642 passed |
| 2026-12-15, after 15:30 | M080 | Full suite, `-W error` | 825 passed |
| 2026-12-15 15:55 | M080 | `test_privileges.py` and `test_roles.py` | 265 passed |
| 2026-12-15 | none | Database-free suite | 369 passed, 456 deselected |

Connection log, 2026-12-15 13:39 to 15:56: every authorized session has a disconnection line; all logins used SCRAM-SHA-256.
Raw output of the live runs was not saved to files. The live database was last rebuilt at 15:30 on 2026-12-15 and is at stage M080.
