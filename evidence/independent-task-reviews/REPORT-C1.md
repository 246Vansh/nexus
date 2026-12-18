# Independent task review: C1, database-engine lifecycle in a forked Celery worker

Reviewer: fresh agent, no part in the implementation. Date: 2026-12-16. No database, Docker, Git write or `.env` read.

## Verdicts

- **Specification compliance: NOT APPROVED** (M-1, M-2: two named properties are implemented but not demonstrated)
- **Code quality: NOT APPROVED** (same two findings: two tests pass when the rule they name is broken)

I found no defect in the engine lifecycle in `probe_app.py` itself. The findings concern what the tests prove. Both Mediums have small fixes.

## What I read and ran

- **Read:** parent plan (Global Constraints, §5 C1, §6 to §8); ADR-005 §1, §2.1, §2.2, §2.6, §2.7; roadmap G2; TESTING §10; every C1 file; `g2-db-security/tests/{conftest,g2db,seed,pool_harness}.py`; installed celery 5.7.0 (`concurrency/prefork.py`, `app/defaults.py`) and billiard 4.3.2 (`pool.py`, `popen_fork.py`, `context.py`). Then EVIDENCE §1, §10 to §12 and raw file `11-c1-celery-suite.txt`.
- **Raw run:** 5 passed, exit 0. C1 files were last modified before that run (by mtime; no hash of them is recorded), so it applies to the current code.
- **Experiment A (no database).** The real `probe_app` and a real two-child prefork worker, with `make_engine` replaced by a stub holding a TCP connection to a local listener. Run once as written and once with `_dispose_engine` disconnected. Scripts were in my scratch folder, not in the project.

  | Variant | Worker exit | Seen by the listener |
  |---|---|---|
  | As written | 0 | both children: `open`, `dispose`, then EOF, 3.7 s before the worker exited |
  | No dispose handler | 0 | both children: `open`, then EOF, 1.4 s before the worker exited |

- **Experiment B (no database).** `pytest --collect-only --tb=long -l` in both projects: `g2-db-security` refuses (exit 4); `g2-celery-engine` accepts (exit 0).

## Findings

| ID | Severity | Where | In EVIDENCE.md? |
|---|---|---|---|
| M-1 | Medium | `g2-celery-engine/tests/test_worker_engine.py:36-46` | No |
| M-2 | Medium | `g2-celery-engine/tests/test_worker_engine.py:49-57`, `probe_app.py:58-62` | No |
| L-1 | Low | `g2-celery-engine/tests/conftest.py:19-21` | No; §12.4 records R-1/N-1 as fixed without this exception |
| L-2 | Low | `g2-celery-engine/tests/conftest.py:31-35, 63` | No |
| L-3 | Low | `probe_app.py:57-59` | No |
| L-4 | Low | parent plan lines 26, 502, 572, 590, 624; `g2-db-security/pyproject.toml:12` | Partly (§1 notes, line 53) |
| I-1 to I-5 | Info | below | I-5 partly |

### M-1. The shutdown test passes without any disposal

The test asserts that no `g2-celery-child` backend remains after the worker stops. When a child exits, the operating system closes its socket and PostgreSQL ends the idle backend, whether or not `dispose()` ran.

- **Proved:** without the handler, both connections still close before the worker exits (experiment A).
- **Inferred:** the PostgreSQL test therefore also passes in that case. Live check 1 confirms it.
- **Scenario:** someone deletes lines 48-51 of `probe_app.py`, or the signal stops firing after a Celery upgrade. All five tests stay green.
- **Why Medium:** "disposes its engine at shutdown" is an explicit G2 pass criterion and an ADR §2.6 rule. The test meets the literal text of the plan's row, so the row is also too weak.
- **Recorded RED does not cover it.** EVIDENCE §10.1 removed *both* handlers; all 5 failed because no engine existed.
- **In its favour:** experiment A shows that the real handler does run in both children on a warm shutdown. That is outside the recorded evidence.
- **Fix:** record the disposal in the child, for example a SQLAlchemy pool `close` listener, or a marker file with the PID and backend PID written after `dispose()` returns. Assert one marker per child, matching `used`. Keep the `pg_stat_activity` assertion.

### M-2. "Context never carries over" is not tested

`probe` sets both settings at the start of every transaction, and sends `''` for `None`, before it reads anything. A leftover value is overwritten before it could be seen.

- **Proved by reading:** changing `true` to `false` in `probe_app.py:58` (session-level, forbidden by ADR §2.2) gives the same result for every assertion in the test. Live check 2 confirms it.
- **Scenario:** the worker context becomes session-level. Any later transaction on that connection that does not set its context runs as the previous tenant, and this test stays green.
- **What is proved:** each task sees only its own tenant's row, on one connection that served A, B and `None` (line 57 is a good check). The per-task initialization in the G2 clause is therefore shown.
- **Limit of other evidence:** Task 5 tests carry-over for the async engine, not for the worker's sync path.
- **Fix:** in `probe`, read `current_setting('app.tenant_id', true)` **before** `set_config` and return it as `setting_before`. Assert that it is NULL or `''` every time. The existing order then makes the `false` variant fail.

### Lows

- **L-1. The password guard is not active here.** The C1 conftest copies seven names from the shared conftest but not `pytest_configure`, added later for R-1/N-1. With `--tb=long` or `-l`, a failed connection would print the password (leak mechanism shown by the existing D2b-1 test; missing guard proved by experiment B). The default `--tb=short` is safe. Fix: add `"pytest_configure"` to the list. Low, the same rating as R-1 and N-1.
- **L-2. A worker that is slow to start is left running.** `Worker.__init__` starts the process and then waits up to 30 s. If that fails, the fixture never reaches its `yield`, so nothing stops the process or closes the log. The worker keeps its parent connection and can affect later runs. Startup took 46 s and 56 s in my runs on this machine (under other load), above the limit of 30 s. Fix: stop the process if `__init__` fails, and raise the startup limit to about 120 s.
- **L-3. The worker does not use the ADR's session mechanism.** ADR §2.2 and §2.6 specify a `sessionmaker(expire_on_commit=False)`, one `Session` per task and the `after_begin` hook. The probe uses an engine-level connection and a direct `set_config`. Plan step 3 permits this, so it is not a plan deviation, but EVIDENCE §10.3 should say that the hook on a sync worker `Session` was not shown. Fix: record it and carry it to Phase 2, or use a `Session` in the probe.
- **L-4. The approval record is inconsistent.** See the next section. Fix: record the owner's approval with its date, and correct the plan lines and the `pyproject.toml` comment.

### Info

- **I-1.** `test_worker_engine.py:25` says that the parent PID shows "really a fork". A spawned child has the same parent PID. The method is `fork` here only by Celery's default (`app/defaults.py:363`). Setting `worker_pool_start_method="fork"` would make it explicit.
- **I-2.** A forked child does inherit the parent's open socket; the tests show that it is not *used*. Checking that `parent_conn` still works after shutdown would be stronger. Production has no parent engine, so this is optional.
- **I-3.** Only a warm shutdown is covered. After SIGKILL or an out-of-memory kill no handler runs and only the socket close ends the backend. This is expected.
- **I-4.** `probe` has an extra `hold` argument and returns extra fields compared with the plan's interface. Harmless.
- **I-5.** The raw RED output for C1 was not saved. §10.1 has only a summary; §12.1 lists missing raw GREEN runs but not this one.

## Celery approval and pinning

- **Pinning: good.** `celery==5.7.0` in the C1 `pyproject.toml`; the same version, with hashes, in `g2-db-security/uv.lock`, and installed. The other five direct pins also match the lock. billiard 4.3.2 and kombu 5.7.0 are installed as Task 1 recorded. C1 has no lock file of its own and relies on that environment, as its comment says. `g2-db-security/pyproject.toml:12` names `celery` without a version, so a re-lock could move it.
- **Approval: only partly documented.** The Task 1 brief records the user's approval on 2026-12-12 to *lock* an exact version, with "Do not write any Celery code". EVIDENCE line 53 says that C1 "was requested and built on 2026-12-15". I found no explicit statement that the package was approved for use, and the plan still says "Not yet approved" and "Blocked". The request implies approval; the owner should confirm it.

## Compliance with the plan's test rows

| Row | Result | Would it fail if the rule were broken? |
|---|---|---|
| `test_no_engine_inherited_from_parent` | Met | Yes. An engine made at import or in the parent has the wrong PID (EVIDENCE: 2 failed) |
| `test_each_child_has_own_engine_and_connections` | Met | Yes. Exactly two distinct values are required for each of the three identifiers |
| `test_shutdown_disposes_engine` | Literal text met; purpose not shown | **No**, M-1 |
| `test_tenant_context_per_task` | Visibility met; "never carries over" not shown | Visibility yes; carry-over **no**, M-2 |
| `test_runtime_role_only` | Met | Yes |

| Other requirement | Result |
|---|---|
| Engine created in `worker_process_init`, disposed in `worker_process_shutdown`, none at import | Met (`probe_app.py:29, 42-51`) |
| Sync psycopg 3, `pool_size` 1 to 2, `max_overflow=0`, prefork only, no asyncio in tasks | Met (`probe_app.py:25, 35-39`) |
| `filesystem://` broker, `file://` results, temporary directory, concurrency 2, no Redis | Met |
| `nexus_app` only; superuser only in the marked test | Met. The worker never opens an admin connection; the shared gate hooks are active in C1 |
| Tests first, RED recorded | Summary only (I-5) |
| G2 clause: own engine / inherits none / disposes / context per task | Shown / shown / **not shown by the suite** / shown |

## EVIDENCE.md statements I checked

- §10.1 (C1 RED and GREEN): GREEN matches raw file 11. RED is plausible from the code, but does not support disposal (M-1).
- §10.3 (C1 location, sync engine): correct; L-3 is missing.
- §11.3 criterion 3 for C1: I agree, from reading the code.
- §12.4 (R-1, N-1 fixed): correct for `g2-db-security`, not for C1 (L-1).

## Not checked

Live PostgreSQL behaviour, server logs for the C1 run, Redis transport, shutdown during a running task, `max-tasks-per-child` recycling, Celery on Redis 8.2 (gate G1).

## Requested live checks (on a scratch copy of `g2-celery-engine` beside the original; do not edit the original)

1. **M-1:** delete `probe_app.py:48-51`, then run `pytest -q tests/test_worker_engine.py::test_shutdown_disposes_engine`. I expect it to **pass**, which confirms the finding.
2. **M-2:** in `probe_app.py:58`, change both `true` arguments to `false`, then run `test_tenant_context_per_task`. I expect it to **pass**, which confirms the finding.
3. **After the fixes:** repeat both changes; each must now **fail**. Then run the unmodified suite; all 5 must pass. Save the raw output of every run.
