# Independent review: Task 3, guard triggers (2026-12-16)

## Verdicts

- **Specification compliance: APPROVED WITH LOWS**
- **Code quality: APPROVED WITH LOWS**

No High, no Medium, three Lows. Parent plan §6 criterion 4 is met at rule level: all 37 rule names have a rejecting and a permitting test. One branch of one rule (L-1) has no test that isolates it.

## What I read and ran

- Plan: Global Constraints, Review Focus, §2, §3.3, §4 to §8, Task 3. ADR-005 §2.8.2 f and g, §2.8.5.2 to §2.8.5.5, §2.8.6.1, §2.8.6.2, §2.8.6.4, §2.8.8.1 to §2.8.8.4. DATABASE_DESIGN §4.5, §4.8, §4.9. TESTING guard rows (lines 132, 138, 141, 222).
- `migrations/030_guards.sql` (SHA-256 `019ff83a…`), `tests/test_guards.py` (`dcd00c5c…`), `tests/seed.py`, `tests/conftest.py`, `tests/g2db.py`; for context M020, M040 to M080, `test_rls.py`, `test_verify_migration.py`, `mail_helpers.py`.
- EVIDENCE.md §9 to §12, after my own findings were formed.
- Raw run `10-full-suite-stage-m080.txt`: all `test_guards.py` items PASSED, 841 passed in total. By file date it is later than the last change to M030 and `test_guards.py`.
- Database-free: `test_guards.py` and `test_privileges.py`: 97 passed, 209 deselected. Every guard test needs a database, so this run says nothing about guard behaviour.
- No database, Docker or Git write was used. "By reading" below means not executed.

## Findings

| ID | Severity | Verdict it affects | Finding | In EVIDENCE.md? |
|---|---|---|---|---|
| L-1 | Low | Quality | `tests/test_guards.py:370-371`: no test deletes a session whose absolute lifetime has passed while its idle time has not | No. §11.3 says criterion 4 "Met" without this limit |
| L-2 | Low | Specification | `migrations/030_guards.sql:175-180`: `current_send_event_id` may change alone. No test pins this, and it is weaker than the ADR's literal wording | No. SQL comment only; §9.4 describes the rule but not this case |
| L-3 | Low | Specification (records) | `migrations/030_guards.sql:268-270`: `sessions:insert_initial_state` is in no ADR guard table and is not listed as a deviation | No. Missing from §9.4 |
| I-1 to I-6 | Info | | See below | I-1 partly, I-2 partly, others no |

### L-1: the absolute-expiry branch of `sessions:delete_live` is not isolated

- **Rule:** a session may be deleted only if expired or revoked (§2.8.8.3). M030 line 276 uses `LEAST(idle_expires_at, absolute_expires_at)`.
- **Gap:** line 370 expires idle only. Line 371 expires **both**, so idle alone already permits it.
- **Scenario (by reading):** replace the `LEAST(…)` with `OLD.idle_expires_at`. All tests still pass, but a session past its absolute limit with a later idle time can no longer be deleted by the cleanup job.
- **Fix:** add `assert seed.delete(db, "sessions", seed.session(db, u, absolute_expires_at=ago("1 s"))) == 1` (the seed's idle time is 1 hour ahead).
- The SQL itself is correct. The failure would block cleanup; it would not let a live session be deleted.

### L-2: the send fields do not strictly "change only together"

- **Rule:** "`current_send_event_id`, `token_key_id`, `token_expires_at` change only together" (§2.8.5.5).
- **Implementation:** requires a new event ID and all three set or all NULL. It accepts `{current_send_event_id: <new>}` with key and expiry unchanged.
- **My judgement:** the reason in the comment is sound. A resend under the same active key must be possible, and the new event ID already gives a new token. The remaining effect is that a resend that forgets to renew `token_expires_at` is accepted.
- **Fix:** record it in §9.4 as a proposed wording change to §2.8.5.5, and add a permitting test for a new event ID with the same key.

### L-3: one extra rule is not recorded

- Refusing a session inserted with `revoked_at` set is reasonable. It matches the column grant in §2.8.8.4, which leaves that column out.
- Plan §3.3 says "Exactly the tables in ADR-005", and plan §6 criterion 8 asks for every deviation. §9.4 lists the other stricter rules but not this one.
- **Fix:** add it to §9.4 and to the proposed §2.8.8.3 amendment.

### Info

- **I-1.** `outbox_events.created_at` comes from the inserter. §10.4 I-2 records the future case. The past case is not recorded: an email event inserted with a `created_at` over 24 hours old can be deleted at once by the relay. `mail_prepare` would skip it anyway, so `nexus_app` only suppresses its own email. Cover both with the insert guard proposed there.
- **I-2.** `invitations.expires_at` is not guarded, so an expired invitation can be extended and its old hash still looks up as `pending`. Not a broken rule: ADR §2.8.2 f makes acceptance check `token_expires_at`, which the guard fixes per send. This makes the open §10.4 L-5 more relevant. The extension itself is not recorded.
- **I-3.** DATABASE_DESIGN §4.8 calls `mail_provider_message_id` and `mail_completed_generation` "write-once". The guard enforces that only once `mail_completed_at` is set, as §2.8.5.5 says. `mail_mark_sent` writes all four together, so there is no current path to misuse it.
- **I-4.** `consumed_at` and `superseded_at` must be database times. An application clock slightly behind the server raises `*_backdated`. Worth a line in the ADR amendment, for Phase 2 code.
- **I-5.** The replica-mode test exercises one rule on `auth_tokens`; the other six tables are covered by `tgenabled = 'A'`. This meets the plan row; TESTING line 141 is broader.
- **I-6.** Guards list the immutable columns, so a column added later is unguarded by default. Phase 2 needs a check for that.

## Recorded dispositions I re-judged

| EVIDENCE.md item | My judgement |
|---|---|
| §9.2 M-1 (back-dating) | Closed. Lines 125-130; tests at 226-233 include 1 microsecond and `-infinity` |
| §9.2 M-1b (time zone) | Closed. Both intervals are in hours; test at 216-223 |
| §9.2 M-2 (invitation made valid again) | Closed for `accepted_at` and `revoked_at`. For expiry see I-2 |
| §9.2 L-3 (resend keeps hash) | Closed. Lines 181-183; test at 294-302 |
| §9.2 accepted: a transaction open for 7 days | Agree, minor |
| §9.4 stricter rules | Agree with each; incomplete (L-2, L-3) |
| §10.4 L-2 (M080 and narrowed triggers) | Closed. M080 checks `tgattr`, with a test |
| §11.3 criterion 4 "Met" | Agree at rule level, with the limit in L-1 |

## Plan test table

| Plan row | Status |
|---|---|
| `test_trigger_catalog` | Met. Exact comparison of all user triggers in both schemas, so "sorts last" follows |
| `test_outbox_insert_initial_state` | Met. All ten columns, one at a time |
| `test_outbox_transitions` | Met. 29 cases; each immutable, completion and lease column separately |
| `test_outbox_delete_window` | Met. All three email types, both sides of 24 hours, completed, non-email |
| `test_auth_tokens_rules` | Met, split into six tests |
| `test_invitations_hash_rules` | Met. All three mail owners used directly; through `mail_record_token` in Task 6 |
| `test_identity_table_rules` | Met, split into four tests; gap L-1 |
| `test_guard_fires_in_replica_mode` | Met, with a control showing that an ordinary trigger is bypassed |
| `test_runtime_cannot_alter_guards` | Met. Three runtime roles, seven tables, every SQLSTATE is 42501 |
| Runtime roles again in Task 4 | Met. `test_rls.py`, `test_guards_stop_granted_runtime_operations` |
| RED before the migration | Recorded in §9.1 (60 failed, 6 passed); the raw output was not saved |

## Criterion 4: rejecting and permitting test per rule

| Table | Rules | Rejecting | Permitting |
|---|---|---|---|
| `outbox_events` (8) | insert_initial_state, delete_pending_email, identity_immutable, dispatch_generation_step, completion_write_once, lease_frozen, lease_generation_step, send_generations_append_only | all | all |
| `auth_tokens` (10) | insert_initial_state, insert_expiry, delete_retention, identity_immutable, four `*_write_once`, two `*_backdated` | all | all |
| `invitations` (10) | insert_initial_state, identity_immutable, token_hash_replace, token_hash_clear, token_hash_set, send_fields_mail_owner, send_fields_together, send_fields_keep_hash, accepted_at and revoked_at write-once | all | all; L-2 case not pinned |
| `users` (2), `tenants` (1), `user_credentials` (2) | insert rules, email_verified_at_write_once, identity_immutable | all | all |
| `sessions` (4) | insert_initial_state, delete_live, identity_immutable, revoked_at_write_once | all | all; L-1 branch not isolated |

## ADR §2.8.6.2 properties

Ownership, invoker rights, no table access, `EXECUTE` revoked, pinned `search_path`, `ENABLE ALWAYS`, name order, `current_user` and not session settings, row-local comparison: all met in M030, and each has a test or an M080 assertion.

## Not checked

- Guard behaviour in a live database; I relied on the raw run.
- Whether the applied M030 equals the file today (the ledger checksum covers it).
- The correctness of M040 to M080, beyond how they meet the guards.

## Requested live checks (optional; no verdict depends on them)

As `nexus_migrator`, in one rolled-back transaction, with the `db` fixture:

1. **L-1:** run the assertion in the L-1 fix. Expected: 1 row deleted. Then replace `LEAST(…)` in `guard_sessions` with `OLD.idle_expires_at` and repeat. Expected: `guard:sessions:delete_live`, while the existing `test_sessions_rules` still passes.
2. **L-2:** on an invitation being sent with no hash, `seed.update(db, "invitations", i, current_send_event_id=uuid.uuid4())`. Expected: 1 row updated.
