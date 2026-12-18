# Independent review: Task 7, `auth_consume_token`, and the invitation lookup (2026-12-16)

## 1. What I read and ran

- **Specification:** parent plan Global Constraints, Review Focus, §2, §3.1 to §3.3, Task 4 lookup row, Task 7, Task 8, §6, §7; ADR-005 §2.3, §2.4, §2.8.2 a), e), f), §2.8.6.2, §2.8.6.4, §2.8.8.1, §2.8.8.2, §2.8.8.4; DATABASE_DESIGN §4.5, §4.9; TESTING §5.5, §10.
- **Implementation:** M070, M080, and the parts of M020 to M060 they depend on; `bootstrap/00_cluster.sql` (role lines); `spec/privileges.yaml`.
- **Tests:** `test_token_consumption.py`, `test_verify_migration.py`, `test_interleavings.py`, `seed.py`, `mail_helpers.py`, `conftest.py`; parts of `test_rls.py`, `test_guards.py`, `test_privileges.py`.
- **Evidence, read after forming my findings:** EVIDENCE §8.5, §9.4, §10 to §12; raw run `10-full-suite-stage-m080.txt`. It shows all 14 Task 7 tests, all 13 M080 tests and `test_consume_expiry_is_checked_after_the_wait` passed (841 in total). The SHA-256 of both migration files equals the ledger value in `09-catalog-after.txt`, so the files I read are the ones applied.
- **Ran:** database-free selection of `test_apply_unit.py` and `test_privileges.py` (247 passed) and a collection of the Task 7 and M080 tests. No database, no Docker, no Git writes.

"Proved" means shown by the text or the raw output. "Inferred" means reasoned, not run.

## 2. Findings

No High. No Medium.

| ID | Sev. | Finding | In EVIDENCE? |
|---|---|---|---|
| T7-1 | Low | **The lookup ignores `token_expires_at`.** `070:25-28` decides `expired` from `expires_at` only, and the owner has no grant on `token_expires_at` (`070:87`). *Scenario:* the link's expiry passes and the invitation's does not; the lookup says `pending`, then the §2.8.2 f) acceptance update matches 0 rows. No access is gained if the caller runs that update. §2.8.2 a) says the two times are equal for each send, but no constraint or guard enforces it. *Fix:* grant the column and treat the earlier time as the expiry, or enforce equality. Proved by reading. | Yes: §10.4 L-5, SC-4, T-6. I agree with Low. The record does not mention that §2.8.2 a) already requires equality |
| T7-2 | Low | **Invitation acceptance is never exercised.** No test runs lookup, context switch, the conditional update of §2.8.2 f), and the membership insert. The only `accepted_at` writes in the tests are superuser setup or guard tests. Plan §7 (`OQ-34` row) says the baseline implements "the §2.4 lookup plus a conditional update by `nexus_app`", and TESTING §10 asks for concurrent acceptance. *Scenario:* a grant, policy or guard that blocks acceptance would not be noticed before Phase 2. *Fix:* live check LC-3. Proved by search. | **No** |
| T7-3 | Low | **A reset submission scans the whole `auth_tokens` table.** For `password_reset` the lock (`070:52-58`) filters on `user_id`, which has no index (`020:68-84`). An unknown hash gives a NULL user but the scan still runs, so an unauthenticated request costs time proportional to the table. ADR §2.8.8.2 states "one indexed lookup either way". *Fix:* index `auth_tokens (user_id)`, and return NULL at once when the hash is not found. Missing index proved; the plan is inferred (LC-1). | **No** |
| T7-4 | Low | **No test of a token superseded while consumption waits.** TESTING §10 asks for it. The expiry and eight-way tests do not cover it. *Scenario:* a later edit that reads `superseded_at` before the lock would pass every test. The present code is right: the `UPDATE` at `070:60-66` takes a new snapshot after the lock. *Fix:* LC-2. | **No** |
| T7-5 | Low | **Removing `ORDER BY a.id` (`070:57`) fails no test**, although it is the fix for the recorded deadlock (§10.4 L-1). `test_concurrent_consumption_of_two_reset_tokens` depends on timing. *Fix:* the deterministic test in LC-4. | Yes: §11.1 I-4, rated Info. I rate it Low, because a fix has no regression test |
| T7-6 | Info | The reset lock takes every reset token of the user, including consumed and superseded ones. It can therefore still deadlock (40P01) with a `nexus_app` clean-up `DELETE` or an unordered supersession `UPDATE`. §2.8.6.4 item 5 makes this retryable. Locking only live rows would narrow it. Inferred. | Only the two-consumer case |
| T7-7 | Info | The function locks and then updates; ADR §2.8.6.4 and §2.8.8.2 describe one conditional `UPDATE`. The deviation is needed: a waiting `UPDATE` is not re-evaluated if the lock holder changed nothing. It meets plan §3.2 ("first statement locks"). The ADR text needs the amendment. | Yes: §10.2, §10.4 I-6. Agreed |
| T7-8 | Info | A reset token inserted by a transaction still open during consumption stays valid. It is equivalent to a request made just after the reset. | Yes: §11.1 I-2. Agreed |
| T7-9 | Info | `test_invalid_input_uniform` merges two planned tests. It would also pass without the purpose list and the length check (`070:45-48`), because table `CHECK`s make such rows impossible. Those checks are redundant, so this is not a gap in protection. | Merge not recorded |
| T7-10 | Info | The lookup test stores only one hash, and never calls the function inside another tenant's context. Reading shows both cases are right: `token_hash` is unique and the role policy is `USING (true)`. | No |
| T7-11 | Info | M070 omits the closing `DO` assertion of the ownership bracket. | Yes: §8.5; `000_constants.md` records the owner's decision of 2026-12-16 |

## 3. Compliance with the plan's test rows

| Row | Result |
|---|---|
| `test_app_cannot_read_hash_or_consume_directly` | Met. Also covers `*`, a `WHERE` on the hash, and writing the hash |
| `test_consume_success_once` | Met. The whole row is compared after the second call |
| `test_wrong_purpose` | Met, both directions |
| `test_expired_superseded_unknown` | Met. "No change" is asserted for `consumed_at` only |
| `test_invalid_purpose_and_null_arguments_uniform` | Met, merged (T7-9) |
| `test_reset_supersedes_others` | Met. Also: verification tokens and other users are untouched. "Same transaction" is shown by the rollback test |
| `test_rollback_leaves_token_unconsumed` | Met, including the superseded token |
| `test_concurrent_consumption` | Met: 8 connections, barrier, both purposes |
| `test_input_must_be_32_byte_hash` | Met, merged: 0, 31, 33 and 4096 bytes |
| Task 4 `test_invitation_lookup_function` | Met: exact columns, near misses, table hidden without context, all four statuses |

| Requirement | Result |
|---|---|
| §3.2: plpgsql, `VOLATILE`, definer, pinned path, not `STRICT`, no dynamic SQL, no user-defined calls | Met |
| §2.8.2 f): conditions and uniform failure | Met for `auth_tokens`. Invitation part untested (T7-2) |
| §2.8.6.4: READ COMMITTED, lock first, monotonic checks | Met. The function never locks an event, so it cannot break the lock order |
| §2.8.8.1: common owner attributes | Met: `00_cluster.sql:18-28`; tested in `test_roles.py` and the privilege oracle |
| §2.8.8.2: signature, purpose list, owner and application grants | Met: `070:37,46,89-91`; `050` gives `nexus_app` no `token_hash` and no `UPDATE (consumed_at)` |
| M080 allow-list: owner, settings, `EXECUTE` grantees | Met, with rejecting tests |

## 4. Does `nexus.invitation_lookup(bytea)` meet each control of ADR-005 §2.4?

**The function meets every control that a database function can meet. Two controls belong to the service and are neither built nor tested here.**

| Control | Answer |
|---|---|
| Owner | **Met.** `NOLOGIN`, not `BYPASSRLS` (`00_cluster.sql:18`); owns the function and its result type (`070:94-95`). The policy is exactly `FOR SELECT … USING (true)` (`040`, `test_policies_exact`). "No other privileges" holds apart from what it needs: schema `USAGE` and `SELECT` on eight columns |
| Signature | **Met.** One `bytea`, compared with `=` (`070:30`). No pattern, prefix or listing. A 31-byte prefix, an empty value and NULL return no row (tested). The length is not checked, which is harmless because stored hashes are always 32 bytes |
| Result | **Met as written:** the six named columns, and at most one row because `token_hash` is unique. **Qualification:** `pending` can be returned for a link past `token_expires_at` (T7-1) |
| `search_path` | **Met.** Pinned as required. The table is schema-qualified; built-ins resolve from `pg_catalog` first |
| Grants | **Met.** Revoked from `PUBLIC`, granted to `nexus_app` only (`070:84-85`). Checked by the ownership test, the oracle and M080 |
| API behaviour | **Not met here; out of prototype scope.** No rate limit exists. The function returns distinct statuses, as §2.4 requires, so the service must make the responses the same |
| What happens next | **Not demonstrated** (T7-2). The function returns the data needed. The verified-email check, context switch and membership insert are untested |
| Review | **Met for the present text.** Hand-written; security reviews in EVIDENCE §10.4 and §11.1, plus this one. Nothing technical enforces review of a later change, and the file is not committed |

**What the specification leaves undefined**

1. The function's name, argument type and result type (open item O-1).
2. Which time decides `expired`: `expires_at`, `token_expires_at` or the earlier. Also the clock and the boundary. The code uses `expires_at <= clock_timestamp()`.
3. The order when several states apply. The code uses accepted, revoked, expired, pending.
4. Whether accepting or revoking clears `token_hash`. If it does, the lookup returns no row instead of `accepted` or `revoked`.
5. The result for a NULL or wrong-length argument. The code returns no row.
6. The exact source columns. §2.8.8.4 says only "minimal columns"; the code adds `token_hash`, `accepted_at` and `revoked_at`.
7. How emails are compared. `users.email` must be lower case; `invitations.email` need not be.
8. What happens when the tenant is suspended. The function does not report it.
9. That the result can be stale, since nothing is locked. Acceptance must repeat every check. The §2.8.2 f) update does not check `expires_at`, and it has the lock-wait weakness of T7-7.

For `auth_consume_token`, the ADR also does not say whether a disabled user's token may be consumed. The code allows it.

## 5. Requested live checks (none blocks the verdicts)

- **LC-1 (T7-3),** as the harness superuser, then roll back:
  `BEGIN; INSERT INTO nexus.users (id,email,display_name,status) VALUES ('00000000-0000-0000-0000-0000000000aa','lc1@example.test','x','active'); INSERT INTO nexus.auth_tokens (id,user_id,purpose,outbox_event_id,key_id,expires_at) SELECT gen_random_uuid(),'00000000-0000-0000-0000-0000000000aa','password_reset',gen_random_uuid(),'k1',now()+interval '1 hour' FROM generate_series(1,100000); ANALYZE nexus.auth_tokens; EXPLAIN (ANALYZE, BUFFERS) SELECT 1 FROM nexus.auth_tokens a WHERE a.purpose='password_reset' AND a.user_id=(SELECT t.user_id FROM nexus.auth_tokens t WHERE t.token_hash=sha256('none') AND t.purpose='password_reset') ORDER BY a.id FOR UPDATE; ROLLBACK;`
  Expected: a sequential scan over all rows.
- **LC-2 (T7-4):** a first `nexus_app` connection sets `superseded_at = now()` on a delivered token and stays open. A second calls `auth_consume_token`; confirm it waits; commit the first. Expected: NULL, and `consumed_at` NULL. Run for both purposes.
- **LC-3 (T7-2):** as `nexus_app`, call the lookup without context. In the returned tenant's context run `UPDATE nexus.invitations SET accepted_at = clock_timestamp() WHERE id = :id AND token_hash = :h AND accepted_at IS NULL AND revoked_at IS NULL AND token_expires_at > clock_timestamp()` and insert the membership. Run it on two connections at once. Expected: 1 row and 0 rows, one membership, and the lookup then says `accepted`.
- **LC-4 (T7-5):** create and deliver reset token `UUID(int=2)` first, then `UUID(int=1)`. The harness locks token 1. Consume token 2 and confirm it waits. `SELECT … WHERE id = <token 2> FOR UPDATE SKIP LOCKED` from a third session must return the row. Without `ORDER BY` it should return nothing.

## 6. Not checked

Live behaviour, query plans, mutation runs, `scripts/apply.py`, and the service-side controls. I relied on the saved raw output for live results.

## 7. Verdicts

- **Specification compliance: APPROVED WITH LOWS** (T7-1, T7-2, T7-3, T7-4)
- **Code quality: APPROVED WITH LOWS** (T7-3, T7-4, T7-5)
