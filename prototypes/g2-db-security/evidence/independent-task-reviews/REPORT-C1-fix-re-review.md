# Re-review: the C1 fixes, and the 2026-12-16 text of ADR-005

Reviewer: fresh agent, no part in the work or the earlier reviews. Date: 2026-12-16. No database, Docker, Git write or `.env` read.

## Verdicts

| Item | Verdict |
|---|---|
| A. C1, specification compliance | **APPROVED WITH LOWS** |
| A. C1, code quality | **APPROVED WITH LOWS** |
| B. ADR-005 text dated 2026-12-16 | **APPROVED WITH LOWS** |

No High or Medium finding is open. ADR-005 is still **Proposed** (line 5; the header note on line 6 says so too).

## A. Status of the four findings

| Finding | Status | Basis |
|---|---|---|
| M-1 disposal not shown | **Closed** | Saved runs: without the handler the test passed before the fix and fails after it, at `test_worker_engine.py:46` (`{} == {two children}`) |
| M-2 carry-over not shown | **Closed** for `app.tenant_id` | Saved runs: with session-level settings the test passed before and fails after, at line 60. `app.user_id` is not covered: A-1 |
| L-1 password guard missing | **Closed** | I ran `--collect-only` with `--tb=long`, `--tb=auto`, `-l`, `--full-trace` and `-o addopts=`: each is refused (exit 4). `--tb=short` is accepted |
| L-2 slow worker left running | **Closed** | I ran the real `Worker` class with a stand-in worker script and 3 s limits: see below. The start limit is now 120 s |

The four SHA-256 values in run 3 match the current files. Run 2 recorded no hashes, but its failure lines (46 and 60) and their text match the current test file. The re-wrapped line in `conftest.py` affects neither mutation.

**Start-up failure (my run).** Slow start: SIGTERM, exit -15. SIGTERM ignored: killed after the wait, exit -9, with the original error kept as context. Early death: exit 3. The log was closed in all three. Not shown: pool children after a SIGKILL of the parent. Celery sets a parent-death signal for them (`prefork.py:54`), so I infer that they end too.

## A. Answers to the questions

- **Does the `close` event prove disposal?** Yes, for this test. In SQLAlchemy 2.1.10, `QueuePool.dispose()` closes each idle connection (`pool/impl.py:218-224`), which fires the event (`pool/base.py:920-928`). I confirmed on SQLite that `dispose()` fires it and that dropping the engine does not. The event can also fire on invalidation, recycling or a failed pre-ping; line 44 excludes those by requiring no marker before shutdown.
- **Its limit.** The event fires just *before* the driver's close, so the marker proves that the pool started to close the connection. Line 50 then checks that the backend is gone.
- **Vacuous pass?** No. `used` must hold two children (line 43), and `closed() == used` matches both PIDs. For carry-over, line 62 requires one connection to have served A, B and `None`, so at least one task must follow a tenant task on that connection. A reconnect for every task would fail line 62.
- **Hidden leftover?** Not for `app.tenant_id`: it is read before it is set, and only NULL or `''` passes.
- **Flaky?** Nothing observed. Line 62 would fail if the two children strictly alternated. I simulated the same queue settings and timing without a database: 15 of 15 fresh workers passed. Such a failure would be a false alarm, not a hidden defect.
- **Does the instrumentation change the lifecycle?** Not materially. The listener is added after the fork and before the first connection, and only writes a file when a connection closes. If that write failed, disposal would stop and the test would fail.

## A. Findings

| ID | Severity | Where | Finding and proposed fix |
|---|---|---|---|
| A-1 | Low | `probe_app.py:60-65`, `test_worker_engine.py:60` | `app.user_id` is always set to `''` and never read. If only that setting became session-level, all tests would still pass (proved by reading). ADR §2.2 requires both to be transaction-local, and a policy depends on this one (ADR line 84). **Fix:** pass a user ID to `probe`, return both settings as they were before the set, assert both empty, and add a mutation for `user_id` alone |
| A-2 | Low | `EVIDENCE.md` §10 to §12 | No mention of these fixes or of the `c1-fix` runs. **Fix:** record them, with the limit in A-1 |
| A-3 | Info | `test_worker_engine.py:53-62` | Not covered: carry-over after a task that raises (rollback), and a transaction that sets no context. **Fix:** optional; add one failing task to the order |

Still open from REPORT-C1, outside this fix: **L-3** (the probe does not use the ADR's `Session` and `after_begin` hook) and **L-4** (plan lines 26, 590 and 624 still call `celery` unapproved or blocked).

## B. ADR statements against the SQL

| Statement | Result |
|---|---|
| Conditions 1 to 4 and 6 are one `UPDATE`; condition 5 is withdrawn | Correct (`060:49-61`) |
| The linked record is looked up after the claim, in the same transaction | Correct (`060:80-101`) |
| Missing, wrong purpose or invalid: closed as `skipped`, caller gets `skip` | Correct (`060:103-111`). The joins cannot hide a valid record: those foreign keys are `NOT NULL` |
| The event keeps its raised lease generation; the caller receives none | Correct (`060:105-110`; `r := NULL`) |
| No other session sees a usable lease on such an event | Correct: one commit, and `mail_record_token` refuses completed events (`060:146`) |
| The old condition 5 contradicted §2.8.5.4, item 2 | Correct (ADR line 735) |
| Closing stops redispatch | Correct: the sweep requires `mail_completed_at IS NULL` |
| `mail_record_token` re-checks under the record's row lock | Correct (`060:158-179`) |
| Closing cannot be undone | Correct (`030:48-54`) |
| Extending `expires_at` later does not reopen the event | Correct; no guard blocks the extension (`030:153-191`), and a new send needs a new event (`030:175-180`) |
| "One exception" to the single conditional `UPDATE` rule | **Not correct**: B-1 |

## B. Findings

| ID | Severity | Where | Finding and proposed fix |
|---|---|---|---|
| B-1 | Low | ADR line 883; also line 875 | `mail_record_token` is a second exception: it locks the record, reads it, then updates it (`060:158-193`). EVIDENCE line 1410 (I-6) records this as needed. Rewriting it as the single `UPDATE` that the ADR asks for would bring back the Medium lock-wait defect (EVIDENCE line 1400). Low because the SQL is right and only the text is wrong. **Fix:** say "Two exceptions", describe lock, then read with a fresh clock, then write, and correct line 875 |
| B-2 | Low | ADR line 884 | Requirement 3 says that validity only moves from valid to invalid and that the write-once guards enforce it. The new text in §2.8.4.3 says that an invitation's `expires_at` can be extended, and no guard prevents that. **Fix:** name this exception and its effect (at worst a needed resend), or add a guard |
| B-3 | Low | ADR line 883 | "Safe because it authorizes nothing" covers authorization only. The closure is permanent, so it also needs the same-transaction rule. **Fix:** add "and because the event and its record are committed together (§2.8.4.3)" |
| B-4 | Info | ADR §2.8.4.3, "What this depends on" | The database does not enforce the same-transaction rule: `auth_tokens.outbox_event_id` has no foreign key (`020:72`). **Fix:** call it an application obligation and plan a Phase 2 test |
| B-5 | Info | ADR line 6; `EVIDENCE.md:1479` | The header note omits the §2.8.6.4 change, and EVIDENCE still lists this deviation as Open. **Fix:** update both |

## Not checked

Live PostgreSQL behaviour (I relied on the saved raw runs), task recycling, shutdown during a running task, and the rest of ADR-005. Live check needed only after A-1 is fixed: the suite as written, then with `app.user_id` alone session-level, which must fail.
