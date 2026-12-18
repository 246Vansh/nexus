# Independent review: Task 5, pool reuse through `AsyncSession` (2026-12-16)

## Read and run

- Read: parent plan (Global Constraints, Review Focus, §5 to §7, Task 5); ADR-005 §2.2, §2.3, §2.3.1, §2.5, §2.6, §5; TESTING §5.3; `tests/pool_harness.py`, `tests/test_pool_reuse.py`, `tests/conftest.py`, `tests/seed.py`, `tests/g2db.py`, `World` in `tests/test_rls.py`; the policies in `migrations/040_rls.sql`; raw run file 10. EVIDENCE.md was read after the code (§9, §11.3 to §11.5, §12.4 to §12.7).
- Installed source read: SQLAlchemy 2.1.10 `orm/session.py:1245-1361`, `orm/events.py:2012`, `dialects/postgresql/_psycopg_common.py:183`, `engine/create.py:618-645`; psycopg 3.3.10 `_preparing.py`.
- Run: a scratch script, with no PostgreSQL connection and no `.env` read (the password helper was replaced). It intercepted `do_connect` on an engine from `make_engine`, and recorded `after_begin` calls on in-memory SQLite. Also a collect-only run: 10 tests.
- File 10 (841 passed) lists all 10 Task 5 tests as PASSED (lines 512-521). Both Task 5 files were last modified before that run started, so it covers the current code.

## Findings

No High. No Medium. "Proved" means run or read directly; "inferred" means reasoned from the source and not run live.

| # | Severity | Place | Finding and failure scenario | Proposed fix | In EVIDENCE.md? |
|---|---|---|---|---|---|
| T5-1 | Low | `tests/test_pool_reuse.py:70-72` | The hook-free read checks only `app.tenant_id`. If the hook set `app.user_id` with `set_config(..., false)`, which ADR §2.2 forbids, user A's ID would stay on the connection after a commit. All 10 tests would still pass, because every later hook call overwrites it (inferred). The same mistake on `app.tenant_id` **is** caught, by the `[commit]` case. `member_self_read` depends on `app.user_id`. | Read both settings there and expect `(first, "", "")` | No |
| T5-2 | Low | `tests/test_pool_reuse.py:67-69, 107-111`; rule at `tests/pool_harness.py:18` | "An absent value is set to `''`" (ADR §2.2) is not pinned. A hook that does nothing when the context is absent passes all 10 tests: a reused connection already reads `''`, and `test_no_context_session` never reads the settings (inferred). Such a hook would not clear a value left at session level. | Plant session-level values through `engine.connect()` and commit; then a no-context session must read `("", "")` and see no tasks | No |
| T5-3 | Low | `tests/test_pool_reuse.py:114-121` | `test_failed_transaction_does_not_leak_context` cannot detect a leak: the next borrower is tenant B, whose hook overwrites both settings. It proves only that the connection is usable after an error. TESTING §5.3 item 2 asks for a failed transaction followed by a request with **no tenant**; that exact case is missing. Explicit rollback and close are covered by `test_rollback_clears_context`. | Make the next session a no-context one (pid, `("", "")`, no tasks), then optionally B | No |
| T5-4 | Low | `tests/pool_harness.py:21-27` | The role check can be bypassed through `**connect_args`, which SQLAlchemy merges over the URL. Proved: `make_engine("nexus_app", user="postgres", host=...)` reaches the driver with `user='postgres'`. A test could then open a superuser session outside the `privileged_harness` gate, if it also passed that password. No caller does this; the only use is `prepare_threshold=0`. | Replace `**connect_args` with an explicit `prepare_threshold` parameter | No |
| T5-5 | Low | `EVIDENCE.md:1329` | "Fires … for every transaction" is wider than what was tested: commit, rollback and pre-ping reconnect. ADR §5 risk 2 says "in every code path". Savepoints were not tested on PostgreSQL, and the text does not say whether risk 2 stays open. The SQLAlchemy source and my SQLite check show the hook also fires for a savepoint, so I expect no defect. | Say "in the paths tested", list savepoints as untested, and state that risk 2 stays Open until the owner decides | Partly: the paths are listed, the gap is not |
| T5-6 | Info | TESTING §5.3 item 5 | Concurrent requests for A and B, each with its **own** session, on a small pool are not tested. The plan excludes this from Task 5, so it is not a deviation. EVIDENCE does not name it as remaining work. | Name it as Phase 2 work | No |
| T5-7 | Info | `tests/pool_harness.py:13` | ADR §2.2 wants the hook on the sync `Session` too. `ContextSession` is a sync class, so it should work there, but no test uses it directly, and C1 has no `after_begin` hook. The worker path is therefore unproven. | Name it as Phase 2 work | No |
| T5-8 | Info | `tests/pool_harness.py:13-18` | With the `AUTOCOMMIT` isolation level the hook still fires (proved on SQLite), but a transaction-local setting ends with its own statement. Queries then see no rows, so it fails closed (inferred). | Note for Phase 2 | No |
| T5-9 | Info | `EVIDENCE.md:1325` | The RED run and the "8 of 10 fail" result have no saved raw output. Reading the tests gives the same 8: all except `test_no_context_session` and `test_engine_uses_runtime_role_only`. | None needed | Not stated |

## Compliance with the plan's test table

| Plan row | Result | Would it fail if the rule were broken? |
|---|---|---|
| `test_after_begin_applies_every_transaction` | Met; also checks after a rollback | Yes: a hook that fires once per session fails at the second transaction |
| `test_sequential_sessions_different_tenants` | Met; A, B, A with one pid | Yes |
| `test_rollback_clears_context` | Met; commit, rollback and close | Yes for the tenant; not for the user (T5-1) |
| `test_pre_ping_reconnect` | Met; termination confirmed, new pid, only B's task | Yes: without pre-ping, the first statement fails on the dead connection |
| `test_prepared_statement_across_tenants` | Met; one statement, one pid, 4 executions | Yes: the counters prove real reuse |
| `test_no_context_session` | Met; three tenant tables, rows exist for both tenants | Yes for visibility; not for the `''` rule (T5-2) |
| Interface `make_engine`, `session_for` | Met; `**connect_args` is an addition (T5-4) | Role refusal tested for `postgres` by name only |
| Step 5, record the result and the one-session limit | Met, with T5-5 | n/a |

## Compliance with the ADR

| Requirement | Result |
|---|---|
| §2.2 values in `session.info`, applied by `after_begin`, always `set_config(..., true)` | Met in code. The event uses the supplied `Connection`, as the SQLAlchemy documentation requires |
| §2.2 absent value becomes `''` | Met in code, not tested (T5-2) |
| §2.2 lazy connection; one helper for changes inside a transaction | Not in the Task 5 table; not tested. Phase 2 |
| §2.5 facts and restrictions | Respected: each test uses one session at a time in one task. No lock or strategy is proposed |
| §2.6 async psycopg 3, `expire_on_commit=False`, pre-ping | Met. `pool_recycle`, lifespan creation and `async_sessionmaker` are application concerns and are absent |
| §5 risk 2 | Evidence obtained for commit, rollback and pre-ping reconnect; not for every path (T5-5) |

## OQ-22

I searched the code, tests, documents and EVIDENCE.md. **Nothing claims more than one session at a time.** The limit is stated in `tests/test_pool_reuse.py:4` and at EVIDENCE.md lines 1329, 1461, 1523 and 1629. OQ-22 stays **Open**, gate G3.

## Not checked

- No live run and no live mutation; "would fail" is from reading, except where marked proved.
- Cancellation of a task during a query, streaming results, two-phase commit, and pools larger than one.

## Requested live checks (optional; they do not change the verdicts)

1. **T5-1:** in a scratch copy of `pool_harness.py`, change only the `app.user_id` call to `false` and run `tests/test_pool_reuse.py`. Expected now: 10 passed. After the fix: `[commit]` fails.
2. **T5-2:** in a scratch copy, return from the hook when both values are absent. Expected now: 10 passed. After the fix: the new test fails.
3. **T5-5:** in one session under A, read the context and tasks; call `begin_nested()`, read again, roll back the savepoint, read again. Expected: A's context and only A's task each time.

## Verdicts

- **Specification compliance: APPROVED WITH LOWS** (T5-3 against TESTING §5.3 item 2; T5-5). Every row of the plan's test table is present and passed live.
- **Code quality: APPROVED WITH LOWS** (T5-1, T5-2, T5-3, T5-4).
