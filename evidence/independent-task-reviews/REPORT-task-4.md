# Independent review: Task 4 (RLS, runtime grants, tenant isolation)

Date: 2026-12-16. Reviewer: fresh agent (Opus 5.5) that wrote none of this work. Read-only; no database, Docker or Git writes.

## Verdicts

- **Specification compliance: APPROVED WITH LOWS**
- **Code quality: APPROVED WITH LOWS**

No High or Medium finding. Five Lows: EVIDENCE.md records one (T4-5) and part of another (T4-3).

## What I read and ran

- Parent plan: Global Constraints, Review Focus, §1 to §5, Task 4, Task 7, §6, §7. ADR-005 §2.1 to §2.4, §2.8, §2.8.1, §2.8.8 (all). TESTING §5.
- `migrations/010` to `050`, `070`, `080`; `060` only where it reads `invitations`. `spec/privileges.yaml`, `tests/test_rls.py`, `test_privileges.py`, `seed.py`, `conftest.py`, `g2db.py`, `test_roles.py`, and the privilege parts of `privspec.py`. The lookup test in `test_token_consumption.py`, and the bypass tests in `test_guards.py`.
- EVIDENCE.md §9 to §12, read after forming the findings below. Raw files 09, 10 and 11.
- **Grant comparison (my own script, not the project's code).** It parsed M050, the YAML, and the ADR §2.8.8.4 Markdown table, for `nexus_app`, `nexus_outbox_relay` and `nexus_mailer`. Result: **118 entries in each, no difference** in SQL against YAML or SQL against ADR. An entry is one role, table, operation and column (or whole table).
- **Database-free tests:** the spec, lock, stage and inventory tests of `test_privileges.py`: 95 passed, 139 deselected.
- **Evidence applies to the current files.** The ledger rows for `040_rls` and `050_runtime_grants` in `09-catalog-after.txt` (lines 490 and 491) have the SHA-256 of the files I reviewed. The policies in that snapshot (lines 332 to 342) equal M040. File 10: 841 passed, including all of `test_rls.py`, the 90 `test_grant_matches_spec` cases and `test_invitation_lookup_function`.

## Findings

| ID | Severity | Where | Finding and failure scenario | Proposed fix | In EVIDENCE.md? |
|---|---|---|---|---|---|
| T4-1 | Low (test) | `tests/test_rls.py:177` | The `INSERT` half of "writing through `member_self_read` is impossible" proves nothing. The test sets `app.user_id = um` but inserts a membership for `ub`. If the policy also allowed `INSERT` (for example `FOR ALL`), its check `user_id = app.user_id` would still refuse that row, so the assertion would still pass. The `UPDATE` assertion (line 175) and the exact catalog test (line 93) do catch a `FOR ALL` policy; a separate insert policy is caught by the catalog test only. *Proved by reading.* | Insert a membership for `um` itself in a third tenant, and expect the row-level security error | No |
| T4-2 | Low (test) | `tests/test_rls.py:317` | `test_migrator_is_subject_to_rls` says the owner sees no `outbox_events` row, but `World` never creates an event. The table is empty, so the check passes even without `FORCE`. `FORCE` itself is covered by `test_rls_enabled_and_forced` and M080. *Proved by reading.* | Create one event before the loop, and confirm that the relay sees it | No |
| T4-3 | Low (spec) | `migrations/050_runtime_grants.sql:40` | ADR §2.8.8.4: "No tenant-owned table grants `DELETE` without a stated reason in its migration." M050 grants `DELETE` on `tasks` and gives no reason. The grant itself is in the matrix (provisional row). Risk: the pattern is copied to real tables without the required decision | Add a one-line reason. M050 is applied and its checksum is locked, so do this at the next rebuild, or record it as a deviation | Partly: T-8 (§8.5) gives a reason for the grant, but not that the migration must state it |
| T4-4 | Low (missing catalog check) | `tests/test_privileges.py` (absent), `tests/test_guards.py:414` | Parent plan §4 item 2 and TESTING §5.5 require a check of `pg_parameter_acl`. No test reads it. A superuser `GRANT SET ON PARAMETER` to an owner role or the migrator would go unnoticed. Rated Low, not Medium, because `test_runtime_cannot_alter_guards` shows that all three runtime roles are refused `SET session_replication_role`, and a migration cannot make this grant without superuser rights. The M020 review compared this catalog once, by hand | Add a test that `pg_parameter_acl` is empty | No |
| T4-5 | Low | `migrations/040_rls.sql:15-23` | `tenant_isolation` has no `TO` clause, so it also applies to the function owners. §2.8.8.1 limits the mail owners to invitations with `current_send_event_id IS NOT NULL`. If `nexus_mailer` sets `app.tenant_id`, the token owner's policies also match that tenant's other invitations. Not reachable today: every `invitations` query in M060 filters on `current_send_event_id = p_event_id` (lines 92, 160, 166, 188). *Inferred from the SQL; not run.* | Keep for the prototype. For Phase 2, use `TO nexus_app, nexus_migrator`, or state the overlap in the ADR | Yes, §9.2 L-2 (kept). I agree: the ADR's own example has no `TO` |
| T4-6 | Info | `migrations/040_rls.sql:44-53`, `030_guards.sql:14-25` | `attempts` and `last_error` are not part of the initial-state checks. `nexus_app` can insert an event with `attempts = 8`, which the test relay's sweep never redispatches. This affects only events the caller creates itself, and the ADR's list omits these columns too | Consider it with the `created_at` amendment (§10.4 I-2) | No; the related `created_at` case is recorded |
| T4-7 | Info | `tests/test_rls.py:114-123` | TESTING §5.2 also expects **inserts** to be refused on a fresh connection without context. Only `SELECT`, `UPDATE` and `DELETE` are tried there. The exact `WITH CHECK` expression is tested, and a comparison with NULL is refused | Add one `tasks` insert | No |

## Task 4 test table

All of these passed in file 10.

| Plan row | Met | Note |
|---|---|---|
| `test_rls_enabled_and_forced` | Yes | Exact map of all nine tables |
| `test_no_context_returns_zero_rows` | Yes | Uses a new connection and asserts that the setting is NULL |
| `test_reused_connection_empty_string_context` | Yes | Asserts that the setting is `''` |
| `test_context_is_transaction_local` | Yes | Commit and rollback, both settings |
| `test_switch_tenant_same_connection` | Yes | A, B, A |
| `test_cross_tenant_write_rejected` | Yes | Also moves an own row to B, and re-reads B's row |
| `test_member_self_read` | Yes, with T4-1 | The exact `cmd` check covers the weak assertion |
| `test_invitation_lookup_function` | Yes | In `test_token_consumption.py`: exact columns, no context, four near-misses including a 31-byte prefix, and zero rows from the table itself. Function not reviewed in depth |
| `test_outbox_app_insert_only` | Yes | Also: `RETURNING` refused, NULL tenant refused inside a context |
| `test_relay_cannot_read_payload` | Yes | All 16 other columns read; all eight other tables refused |
| `test_identity_grants_behaviour` | Yes | All nine forbidden statements, plus permitted ones |
| `test_multi_org_membership_still_works` | Yes | |
| `test_privileges.py` for the runtime roles | Yes | 90 of 90 cases, plus the unfiltered whole-catalog comparison |

## ADR requirements

| Section | Result |
|---|---|
| §2.1 runtime roles | Met. Attributes and memberships are in `test_roles.py` |
| §2.2 transaction-local context | Met for raw connections (`with_tenant`). The `after_begin` hook belongs to Task 5 |
| §2.3 policies | Met. Deviation: `member_self_read` is `TO nexus_app`, where the example has no `TO`. It is stricter and recorded in §9.4; I agree with it |
| §2.3.1 boundary | No test or comment claims more than the ADR does |
| §2.8.1 outbox | Met. The `WITH CHECK` has every condition the ADR lists, and the relay policy is `FOR ALL … USING (true)` |
| §2.8.8.1 owner policies | Met by role, command and expression, with the overlap in T4-5. No policy on `auth_tokens`, `users` or `tenants` |
| §2.8.8.3 identity tables | Met. Multi-organization behaviour is tested |
| §2.8.8.4 matrix, runtime roles | Met: 118 of 118. No `TRUNCATE`, `REFERENCES`, `TRIGGER` or `MAINTAIN`, no grant option. Lows: T4-3, T4-4 |

Parent plan §4 item 1 also puts RLS policies and role attributes in the YAML. They are tested directly instead (§11.4, deviation 8). I agree with accepting that: the checks exist and are exact.

## Would the tests fail if the rule were broken?

By reading, not by running mutations:

- **Grants:** yes, in both directions. `actual_acl` reads table and column ACLs for every grantee, and the effective check also finds privileges gained through membership.
- **Policies:** yes. Role, command, permissive flag and both expressions are compared exactly, so an added, removed or loosened policy fails.
- **`NULLIF` removed:** yes, the reused-connection test gets a cast error.
- **Outbox initial-state conditions in the policy:** by the expression test only, because the guard fires first. The test's docstring says so.
- **Exceptions:** the single assertions in T4-1 and T4-2.

## Not checked

- No live query or mutation was run. Live behaviour rests on files 09 and 10.
- `invitation_lookup`, `auth_consume_token` and the mail functions in depth, the guard rules (Task 3), and pool reuse (Task 5).
- Policy performance (`EXPLAIN`), which the ADR places in Phase 2.

## Requested live checks

Neither is needed for the verdicts.

1. T4-4, as any role: `SELECT parname, paracl::text FROM pg_parameter_acl;` Expected: no rows.
2. T4-1, as `nexus_app`, with a tenant `T` in which user `U` has no membership, rolled back at the end:
   `BEGIN; SELECT set_config('app.user_id', '<U>', true); INSERT INTO nexus.tenant_memberships (id, tenant_id, user_id, role, status, joined_at) VALUES (gen_random_uuid(), '<T>', '<U>', 'member', 'active', now()); ROLLBACK;`
   Expected: 42501, "new row violates row-level security policy".
