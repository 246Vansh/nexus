# Independent review: Task 8, interleavings and concurrency

Reviewer: fresh agent, wrote none of this work. Date: 2026-12-16. Read-only, no database, no Docker, no Git writes.

## Read and run

- Specification: parent plan (Global Constraints, Review Focus, §3.2, §5, Tasks 6 to 8, §6 to §8); ADR-005 §2.8.4.1, §2.8.4.3 to §2.8.4.5, §2.8.5.1 to §2.8.5.5, §2.8.6.4, §2.8.8.2; TESTING §7 and §10.
- Implementation: M020 to M070, the role settings in `bootstrap/00_cluster.sql`, `tests/test_interleavings.py`, `mail_helpers.py`, `conftest.py`, `g2db.py`, `seed.py`. Neighbouring coverage: `test_mail_functions.py` (from line 90), `test_token_consumption.py`, parts of `test_roles.py`.
- Evidence, after forming the findings: EVIDENCE §10 to §12 and raw run 10. That run lists all 16 Task 8 tests as PASSED (lines 335 to 350, 841 passed in total). The test and migration files are older than the run (by file date).
- Ran: database-free collection of `test_interleavings.py`. All 16 items are deselected, because every one needs the database. So no Task 8 test was executed by me. Everything below is **reasoned from the code and PostgreSQL semantics** unless it cites run 10.

## Findings

No High. No Medium.

| ID | Severity | Where | Finding and failure scenario | Proposed fix | In EVIDENCE? |
|---|---|---|---|---|---|
| T8-1 | Low | `060_mail_functions.sql:220-230`; no test | **Nothing tests the lock order of `mail_mark_sent`.** §2.8.6.4 requirement 4 covers every transaction that locks both rows, and its table gives this function its own row. The code is correct (event, then token). If a later edit updated `auth_tokens.sent_at` first, every test would still pass, and a runbook or `mail_record_token` on the same event could deadlock with it (40P01). The report is then lost unless retried, and the email may be sent twice. Two simultaneous reports ("first report wins", §2.8.5.2) are also tested only one after the other | Live check 1 | No |
| T8-2 | Low | `060_mail_functions.sql:160-166`; no test | **A resend that commits while `mail_record_token` waits for the invitation is not forced.** §2.8.6.4 lists resend as a transition. The invitation branch is separate code, and here the *link* changes, not a validity column. The code is correct: the lock and the read both filter on `current_send_event_id`. A rewrite that looked up the invitation's ID first and then locked by ID would store the old event's hash on the new send, and the new email would get `mismatch`. The serial test (`test_mail_functions.py:283-288`) would not notice | Live check 2 | No |
| T8-3 | Low | TESTING §10, lines 230 and 232; no test | **Two forced interleavings that TESTING §10 names are missing,** and the plan's Task 8 table omits them without a reason: (a) a supersession between `mail_prepare`'s claim and its record check; (b) a contended claim under `REPEATABLE READ`, which ADR §2.8.5.4 says fails safely. I expect both to behave correctly. For (a), `mail_record_token` checks again anyway. ADR §2.8.6.4 rests its sufficiency argument on these tests | Live checks 3 and 4, or record the omission | No |
| T8-4 | Low | `mail_helpers.py:9-14`; no test | **Initial dispatch is not tested as §2.8.6.4 describes it.** The ADR requires `FOR UPDATE SKIP LOCKED LIMIT n` and then an update; the helper uses a plain conditional `UPDATE`. TESTING §10 also asks for two relays claiming each event once. The relay process is out of scope, so this is about the SQL pattern and the role's rights only. `relay_redispatch` already shows that the relay role can use `SKIP LOCKED` | Live check 5, or record as deferred to Phase 2 | No |
| T8-5 | Low | `test_interleavings.py:164-171`, `241-249` | **Two expiry tests can pass without testing anything.** They never check that the record was still valid when the wait began. If the host stalls for more than 2 s between `backdate` and the function's start, the record is already expired, and even the old defective code (clock read before the wait) returns `skip` or NULL. `test_reclaim_during_record_token` does not have this gap: line 137 proves that the lease is still live | After `blocked(...)`, assert that the expiry is still in the future | No |
| T8-6 | Low | `060_mail_functions.sql:146-150` | **The documents disagree about a completed event.** ADR §2.8.5.2 (race table) and TESTING §10 say that B's `mail_record_token` returns `skip` after A's report completed the event. ADR §2.8.4.4 and plan §3.2 say `stale`, and the code returns `stale`. Both send nothing, so this is safe, but the mailer handles and logs the two differently. The case after a `sent` completion has no test; only `cancelled` does (line 191) | Amend the ADR race table and TESTING to `stale`; add the one-line assertion | No |

**Info**

- I-1: `060_mail_functions.sql:9-10` says the claim's clock can be as old as its lock wait, "at most lock_timeout". The mailer can change that setting, as the test itself says (lines 126-128). With it off, a claim can return `prepared` with a lease that has already ended. This is safe: `mail_record_token` then returns `stale`. EVIDENCE §10.4 L-4 records the behaviour, not the wrong bound.
- I-2: `wait_until_blocked` (`g2db.py:99`) proves that a backend waits for some lock, not which one or who holds it. I checked each use: in these tests no other lock can be the cause, or a wrong order would end in a deadlock and fail. `pg_blocking_pids` would make it explicit.
- I-3: `test_runbook_before_record_token` does not assert that the event ends `cancelled` and the token superseded. The plan asks for a consistent final state.
- I-4: on a very slow host, `test_reclaim_during_record_token` fails at line 137 instead of passing wrongly. That is the safe direction.
- I-5: redispatch rules (reset of `dispatched_at`, cap of 8) exist only in the test helper. `test_redispatch_resets_dispatched_at` therefore shows that the role may run that SQL, not that the database enforces it. EVIDENCE §11.4 marks both values "Test relay only".
- I-6: the RED record is a count ("3 failed before M070", EVIDENCE §10.1), taken after M060 existed. The raw output was not saved.

## Does each test force its interleaving, and would it catch the defect?

| Test (line) | Forced? | What breaks it |
|---|---|---|
| `test_two_prepares_same_row` (50) | Yes. Both claims are seen waiting on one row. The first proceeds unchanged; the second waits for it, re-evaluates and finds a live lease | Check separated from the claim, or no lease condition: two `prepared` |
| `test_redispatch_before_prepare` (63) | Yes. The claim waits on the uncommitted redispatch, then re-evaluates | No generation condition in the claim |
| `test_prepare_before_redispatch` (75) | Yes, both halves: row locked (`SKIP LOCKED`), then live lease | A sweep without the lease condition |
| `test_redispatch_resets_dispatched_at` (86), `test_late_old_message` (97) | Sequential by nature | See I-5; no generation condition |
| `test_supersede_during_record_token` (106) | Yes. It also proves that the event is held while the function waits for the token | Token locked first, event not locked, or validity not read again |
| `test_reclaim_during_record_token` (121) | Yes. A is seen waiting, the lease is live and then expired on the server clock, B is seen waiting on A | No lease check after the wait (line 176): A gets `send` |
| `test_record_expiry_is_checked_after_the_wait` (152) | Yes, except T8-5 | Expiry computed in the locking statement, which was the M-1 defect |
| `test_runbook_before_record_token` (186) | Yes | Token locked first: deadlock, so an error. No completion condition: `send` |
| `test_record_token_before_runbook` (195) | Yes. Both sessions are seen waiting | Token locked first: deadlock, so an error |
| `test_crash_after_record_before_send` (210), `test_crash_inside_prepare_leaves_nothing` (227) | Yes, by terminating the backend | Different hash accepted, second token, or a lease that survives the crash |
| `test_consume_expiry_is_checked_after_the_wait` (237) | Yes, except T8-5 | Single `UPDATE` without the separate lock: the expired token is consumed |
| `test_rollback_of_app_transaction_with_outbox` (254) | Not an interleaving | Event written outside the transaction |

The two kinds of `sleep` (line 140 and its copies, and the poll in `g2db.py`) only poll a condition. **None decides an order.** The harness sessions that poll are in autocommit, so `pg_stat_activity` is fresh. Teardown cannot hang: blockers are released before the thread pool is joined.

## Compliance with the plan's Task 8 table

| Plan row | Result |
|---|---|
| `test_two_prepares_same_row`, `test_redispatch_resets_dispatched_at`, `test_late_old_message`, `test_supersede_during_record_token`, `test_rollback_of_app_transaction_with_outbox` | Met |
| `test_redispatch_vs_prepare_both_orders` | Met, as two tests |
| `test_reclaim_during_record_token` | Met. B's claim cannot complete while A waits, because A holds the event. The test shows exactly that and the result after release |
| `test_runbook_vs_record_token_lock_order` | Met, as two tests, both without deadlock. Runs as superuser (EVIDENCE §10.3) |
| `test_crash_after_record_before_send` | Met. The lease end is set directly, not waited for |
| Review Focus 3, `test_prepared_statement_across_tenants` | Exists in `test_pool_reuse.py:87` (Task 5), although the plan assigns it to Task 8 |
| §6 criterion 6 | Met for the plan's table, with the T8-5 reservation |

## ADR-005 §2.8.6.4 requirements

| # | Coverage |
|---|---|
| 1 Isolation level | `test_roles.py:67-69`. Stricter level: T8-3 |
| 2 Event locked first; later checks safe | Forced for `mail_record_token`; gaps T8-1 to T8-3. The functions lock and then update instead of one conditional `UPDATE`. This is needed, and EVIDENCE records it (§10.4 I-6) |
| 3 Monotonic invalidation | Write-once rules in M030. I read the rules; their tests belong to Task 3 |
| 4 Lock order | `mail_record_token` and runbook: both orders forced. `mail_mark_sent`: T8-1 |
| 5 Retryable errors | Not tested. Needs the relay and mailer processes, which plan §7 excludes |
| 6 Timeouts | Values tested (`test_roles.py:71-73`, `test_server_config.py`). `nexus_app` has none (EVIDENCE §12.5, SR-5) |
| 7, 9, 10 Primary only, broker, latency | Not testable here |
| 8 Autocommit per call | `test_mail_functions.py:363` |

## Recorded dispositions that I judged

- §10.2 and §10.4 M-1 (lock waits): I agree with the analysis and the fix, and the tests catch both defects.
- §10.4 L-4 (claim clock): accept. Correct the comment (I-1).
- §11.1 I-4 (`ORDER BY` untested): I agree that it is Info. The two-reset-token test depends on timing, but it belongs to Task 7.
- §11.3 criterion 6 "Met": I agree for the plan's table. EVIDENCE should say that TESTING §10 and §2.8.6.4 ask for more than that table (T8-1 to T8-4).

## Requested live checks

None blocks the verdict. Each can be added to `test_interleavings.py` and uses its existing fixtures and imports.

1. **Completion lock order.** `g = mail.prepared()`, then `record(mail.mailer, mail.event, g, h("a"))`. In `mail.app.transaction()`: `SELECT id FROM nexus.auth_tokens WHERE id = %s FOR UPDATE`; start `mark_sent` in the background; `blocked(harness, mail.mailer)`; the relay's `SELECT 1 FROM nexus.outbox_events WHERE id = %s FOR UPDATE SKIP LOCKED` must return no row. After release: `recorded`.
2. **Resend during record.** Create an invitation for event `e1` and prepare it. In `seed.with_tenant(mail.app, t, mail.user)`: insert event `e2`; update the invitation to `current_send_event_id = e2`, `token_key_id = 'k2'` and a new `token_expires_at`; start `record(mail.mailer, e1, g, h("a"))` in the background; `blocked`. After commit: `skip`, and `token_hash` is NULL. Then `record` for `e2` with key `k2` returns `send`.
3. **Supersession between claim and record check.** In `operator.transaction()`: `LOCK TABLE nexus.auth_tokens IN ACCESS EXCLUSIVE MODE`; start `prepare` in the background; `blocked`; set `superseded_at = clock_timestamp()` as `operator`. After commit: `skip`, and the event's outcome is `skipped`.
4. **Stricter isolation.** Mailer A claims in an open transaction. Mailer B runs `BEGIN ISOLATION LEVEL REPEATABLE READ` and `prepare` in the background; `blocked`; commit A. B must raise `SerializationFailure` (40001), and `mail_lease_generation` is 1.
5. **Two relays.** Relay 1 selects undispatched events with `FOR UPDATE SKIP LOCKED LIMIT 1` in an open transaction. Relay 2 runs the same statement and must get a different event, or none.

## Not checked

- No live run and no live mutation of my own. The "what breaks it" column is reasoning.
- Guard and privilege tests in detail (Tasks 3 and 4), and the functions' serial behaviour beyond what concurrency needs (Tasks 6 and 7).
- Relay and mailer processes, broker behaviour and failover.

## Verdicts

- **Specification compliance: APPROVED WITH LOWS.** Every row of the plan's table is implemented. T8-1 to T8-4 and T8-6 are gaps against ADR-005 and TESTING. I rate them Low because the code is correct by inspection and each failure described is safe or only costs a delivery.
- **Code quality: APPROVED WITH LOWS.** The tests force their order by locks and would fail for the defects they name. T8-5 is the exception.
