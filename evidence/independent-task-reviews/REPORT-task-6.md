# Independent review: Task 6, mail functions (2026-12-16)

Reviewer: fresh agent, wrote none of this work. Read-only; no database, Docker, `.env` or Git write.

## Verdicts

| Verdict | Result |
|---|---|
| **Specification compliance** | **APPROVED WITH LOWS** |
| **Code quality** | **APPROVED WITH LOWS** |
| **ADR-005 §2.8.4.3 amendment** | **Correct against the SQL.** No safety argument relied on the old condition 5. Two wording gaps (A-1, A-2, both Low) |

No High or Medium finding.

## Read and run

- Specification: parent plan (Global Constraints, Review Focus, §2, §3.2, §3.3, §4, Tasks 6 to 8, §6, §7); ADR-005 §2.8 to §2.8.6.4, §2.8.8.1, part of §2.8.8.4, §5; TESTING §5.5 and §10 (mail rows); DATABASE_DESIGN §4.5, §4.8, §4.9.
- Code: M020 to M060, M080; `test_mail_functions.py`, `mail_helpers.py`, `seed.py`, `g2db.py`, `conftest.py`, `test_interleavings.py`, `test_verify_migration.py`, part of `test_token_consumption.py`.
- Findings were formed before reading EVIDENCE.md (§9.4, §10 to §12).
- Raw run (file 10): 841 passed. All 38 tests in `test_mail_functions.py` and all 16 in `test_interleavings.py` are listed as PASSED. M060 and the Task 6 tests were last modified before that run (file times).
- Ran, database-free: `test_apply_unit.py` and `test_privileges.py`: 301 passed, 137 deselected. The Task 6 tests all need a database (38 deselected), so I did not run them.

## Findings

"Proved" means it follows from the text of the files. Nothing here was run against a server.

| ID | Severity | Finding | Failure scenario | Proposed fix | In EVIDENCE? |
|---|---|---|---|---|---|
| S-1 | Low | A purpose mismatch raises no alert and cannot. ADR §2.8.5.3 (F4) and TESTING ("Purpose and key binding") require `skip` **and an alert**. `060:95,103-111` and `060:170,178-179` return the same plain `skip` as for a superseded token, and the event is closed as ordinary `skipped`. Proved | An application bug links a reset event to a verification token. The user gets no mail, and no process can tell this from normal supersession | Give it its own signal (for example `mismatch` from `mail_record_token`, or a distinct `mail_outcome`), or amend the ADR to drop the alert | No |
| S-2 | Low | After completion, `mail_record_token` returns `stale` (`060:146-149`). ADR §2.8.5.2 (race table, row 2) and TESTING ("Stale report cannot touch lease or hash") say B gets `skip`. ADR §2.8.4.4 (Fencing) says `stale`. The ADR contradicts itself. Proved | Nothing is sent either way. A Phase 2 test written from TESTING would fail, and metrics would count a stale worker | Correct the race table and TESTING to `stale`; add the assertion in `test_mark_sent_rules` (see T-2) | No |
| S-3 | Low | ADR §2.8.3, control 6, is incomplete: `track_functions = 'pl'`, the call-count comparison and its alert do not exist. The ADR calls the controls mandatory before merge | A mailer making many probing calls is not noticed. The preventive part of the control holds | Owner ruling needed. Deferring to Phase 2 with the mailer is reasonable, because the setting alone does nothing | Yes, §11.4 no. 3, §12.5. I agree with the proposed deferral |
| S-4 | Low | `invitations.current_send_event_id` is not unique, and the event's tenant is not compared. `060:82-92` uses `SELECT INTO` without `STRICT`, so with two links it picks an arbitrary row | Two links: recording fails with 23505. If the row picked is revoked, the event is closed although the other link is valid. It fails closed | Partial unique index. It would also give the three lookups by this column an index; today they can only scan, with the event row locked | Yes, §10.3, §11.1 L-3. I agree it is Low |
| T-1 | Low | The claim's `mail_completed_at IS NULL` (`060:57`) is not really tested. In every test that prepares a completed event (`test_mail_functions.py:151,319`), the last lease is still live, so the lease condition alone gives `skip`. Inferred: removing line 57 fails no test | Redelivery after completion and lease expiry, the normal case. Without line 57 the guard `lease_frozen` (`030:54-59`) would raise, so the result would be an error, not a second send | Expire the lease of a completed event with `backdate`, then assert `skip` | No |
| T-2 | Low | `mail_mark_sent` is tested only with `email_verification`. No test completes a `password_reset` or `tenant_invitation` event. Inferred: removing either from `060:224` fails no test | All reset or invitation reports return `rejected`; events stay incomplete and are mailed again up to the limits | Parametrize the success path over the three purposes; for invitations also assert that no `auth_tokens` row changes | No |
| T-3 | Low | The record check **after the claim** has no interleaving test, although the amendment now rests on it. TESTING ("Snapshot discipline") asks for it; the parent plan's Task 8 table does not | A later rewrite that joins the record into the claim `UPDATE` would use the old snapshot and could return `prepared` for a superseded token. `mail_record_token` would still refuse it | Live check 1 below | No |
| T-4 | Low | Limits are tested from one side only. No test shows `prepared` for an event just inside 24 h, or `send` at 7 earlier generations, or a repeat `send` for an authorized generation when 8 are stored (`060:58,154`). Inferred: a 1 h window or a limit of 3 passes | A wrong constant silently drops valid mail | Add the three inside-the-limit cases | No. §10.4 L-3 covers other weakened versions |
| A-1 | Low, ADR | The amended text conflicts with §2.8.6.4, requirement 2: "never a read followed by a separate write". `mail_prepare` reads the record without a lock and then closes the event (`060:81-108`), as the amendment now prescribes. `mail_record_token` also departs from it (lock, read, update; `060:160-192`) | A reader following requirement 2 would "fix" correct code, or copy the pattern where it is unsafe | Amend requirement 2: allow lock-then-read-then-write, and the closure, because it acts only on permanent invalidity. Add the lock-wait rule from EVIDENCE §10.2 | Partly: §10.4 I-6 (record and consume only); §10.2 proposes the lock-wait rule |
| A-2 | Low, ADR | Closing is irreversible, so the amendment now depends on "missing or invalid" being permanent. The text does not say so. It holds only if the event and its record commit together (§2.8.2 a). For invitations, `expires_at` is updatable by `nexus_app` and not guarded (`030:135-194`, `050:39`), so requirement 3 ("write-once guards enforce this") is not fully true | A service writes the event first and the record in a later transaction. The relay and mailer run in between; the event is closed for good and the mail is never sent | Add one sentence stating the dependence on §2.8.2 a, and say that an expired invitation needs a resend even if `expires_at` is later extended. Also name the purpose mismatch, which the code closes too | No |
| R-1 | Low, records | EVIDENCE is out of date: §11.4 no. 2 and §12.5 still call this deviation open; §9.4 says ADR-005 is unchanged; §12.6 says its file last changed on 2026-12-12. The ADR changed on 2026-12-16. The Task 2 plan cites EVIDENCE §13.1, which did not exist when I read the file | The record contradicts the ADR | Update those entries and write §13 | n/a |

**Info**

- I-1: the M060 header says the claim's clock can be stale by "at most `lock_timeout`" (`060:8-10`). The mailer can set that to 0, as two tests do. `prepared` can then carry an already expired lease with a negative `lease_seconds_remaining`. Safe: `mail_record_token` returns `stale`. Not recorded in this form (§10.4 L-4 is related).
- I-2: if the lease runs out between the failed claim and the `busy` query (`060:49-76`), an eligible event gets `skip`. The redispatch sweep recovers it, as for `busy`. Not recorded.
- I-3: `user_id` is always NULL for invitations (`060:82-83`). Correct, because the invitee may register between retries; ADR §2.8.2 b, field 6, needs the matching change. Recorded, §11.1 I-1.
- I-4: no length limit on `p_worker_id`. Recorded, §10.4 I-5.
- I-5: `mismatch` for a hash that is not 32 bytes, and `skip` at the attempt limit, are undefined in the ADR. Recorded, §11.4 no. 5; both fail closed.
- I-6: M060 has no closing `DO` assertion. Recorded, §8.5; the owner accepted the SEC-L4 gate instead (Task 2 plan §3.5.2, 2026-12-16).

## ADR amendment, statement by statement

| Statement (ADR lines 552 to 559) | Check |
|---|---|
| Conditions 1 to 4 and 6 and the lease write are one `UPDATE` | True, `060:49-61` |
| The record is looked up after the claim, in the same transaction, by the two link columns | True, `060:81-101` |
| Missing or no longer valid: closed as `skipped`, returns `skip` | True, `060:103-111`. Also done for a purpose mismatch, which the text omits (A-2) |
| The event keeps its raised `mail_lease_generation` | True. The closure does not touch lease columns, and the guard then freezes them |
| The old condition 5 contradicted §2.8.5.4, item 2 | Item 2 does say this. I could not see the old wording; EVIDENCE §11.4 no. 2 describes it the same way |
| PostgreSQL re-evaluates only the updated row after a lock wait | True as a reason. It does so only if the lock holder changed the row; that rule is still missing from the ADR (A-1) |
| No other session ever sees a usable lease; the caller receives no generation | True. Both writes commit together, and `r := NULL` clears the result. `mail_lease_until` stays in the future, but every consumer also requires `mail_completed_at IS NULL` |
| Closing stops redispatch | True: the sweep requires `mail_completed_at IS NULL`. "Can never be delivered" needs A-2 |
| `mail_record_token` re-checks the record under its row lock before any send | True, `060:158-183` |

**Other passages.** I1 to I4 and I6 do not mention the record. I5 says "under the predicate above" and stays true for the shorter predicate. The Conclusion uses only dispatch and generation. §2.8.5.4 (conclusion and scenarios) uses only event columns, and the amendment agrees with its item 2. §2.8.3 (function table), §2.8.4.1 step 3, §2.8.4.5 and the §2.8.6.4 row "Close as skipped" agree. §2.8.3 names only the "no longer valid" case; adding "or missing" would align it. The only conflict found is A-1.

## Plan test rows

| Row | Result |
|---|---|
| `test_function_ownership_and_execute` | Met |
| `test_secdef_allow_list` | Met, in `test_token_consumption.py:48`; M080 checks the same set with owners, settings and grantees |
| `test_owner_privileges_exact` | Met; the M060 grants and the YAML column lists for the three event and record tables match ADR §2.8.8.1 |
| `test_cross_function_isolation` | Met |
| `test_prepare_requires_relay_dispatch` | Met; the business event is in its own test. RLS also hides such events, so that test does not isolate the function's own condition |
| `test_prepare_called_once_per_call_form` | Met with a deviation (torn result, not a second increment). Recorded, §10.3; correct |
| `test_null_arguments_uniform` | Met |
| `test_busy_and_lease_boundary_is_expired` | Met with a deviation (expiry set directly). Recorded, §11.4 no. 7; acceptable |
| `test_record_token_flow` | Met, split over two tests |
| `test_record_token_invitation_path` | Met |
| `test_mark_sent_rules` | Met for `email_verification` only (T-2) |
| `test_mailer_connection_is_autocommit` | Met |
| `test_mailer_has_no_table_access` | Met |

**ADR §2.8.3 controls:** 1 to 5, 7 and 8 met; 6 met except monitoring (S-3). **§2.8.4.4, §2.8.5.2, §2.8.8.1:** met. **§2.8.5.3:** met except the alert (S-1). **§2.8.6.4:** lock order, first-statement lock and autocommit met; requirement 2 met in substance, not to the letter (A-1). **M080, mail part:** met.

## Requested live checks

1. **Supersede while `mail_prepare` waits (T-3).** Dispatch the event (generation g). In a relay transaction, lock the event row `FOR UPDATE`. Start `mail_prepare(e, g, 'w')` in a thread and confirm it is blocked. As `nexus_app`, set `superseded_at = now()` on the token and commit. End the relay transaction. Expect `skip`, `mail_outcome = 'skipped'`, `mail_lease_generation = 1`.
2. **Completed event with an expired lease (T-1).** Complete an event; `backdate(harness, "outbox_events", e, mail_lease_until=Raw("clock_timestamp()"))`; call `mail_prepare` with the current generation. Expect `skip`, no exception, row unchanged.
3. **`mail_mark_sent` for `password_reset` and `tenant_invitation` (T-2).** Expect `recorded` for both; `sent_at` set for the reset token.

I expect all three to pass. They are not conditions of the verdicts.

## Not checked

Live behaviour, any weakened version of the functions, the relay and mailer processes, HMAC derivation, and the pre-amendment text of condition 5 (no earlier copy seen).
