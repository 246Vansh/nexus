# G2 prototype evidence

## 1. Environment

| Item | Value |
|---|---|
| PostgreSQL image | `postgres:18.7-trixie@sha256:64c8b0d31e4ab6ea665e8426ea406a94bf52de3c05b3a4a8bf713704eefa9328` (linux/amd64; `PostgreSQL 18.7 (Debian 18.7-1.pgdg13+5)`, verified by the user) |
| Container runtime | Docker in WSL Ubuntu-22.04, run by the user (with sudo); tests run from Windows Python against `127.0.0.1:55432` |
| Python | uv-managed CPython 3.14.10. **Deviation:** the plan's 3.14.11 is not yet available in any uv release; 3.14.10 is used (`.python-version`, `requires-python = "==3.14.*"`) |
| uv | 0.12.13 (used as installed; `UV_PYTHON_DOWNLOADS=never`, interpreter passed explicitly) |
| Asyncio pytest plugin | `pytest-asyncio` (ruling R3), strict mode; the single plugin |
| Storage | `tmpfs` at `/var/lib/postgresql` (PG18 data root), no volumes; `down` leaves nothing |
| Network | host `127.0.0.1:55432` -> container 5432 only |
| Server flags | `password_encryption=scram-sha-256`; `log_connections=receipt,authentication,authorization` (PG18 takes a stage list; this records every connection attempt, authentication and authorization so the later superuser-session log review has the user and time of each session); `log_disconnections=on` |
| Credentials | random `secrets.token_urlsafe(32)` per run via `scripts/gen_env.py` into git-ignored `.env` |

Locked packages (from `uv.lock`; `celery` is locked only, no Celery code exists):

| Package | Version |
|---|---|
| amqp | 5.4.2 |
| billiard | 4.3.2 |
| celery | 5.7.0 |
| click | 8.5.1 |
| click-didyoumean | 0.3.1 |
| click-plugins | 1.1.1.2 |
| click-repl | 0.4.1 |
| colorama | 0.4.6 |
| greenlet | 3.5.6 |
| iniconfig | 2.3.1 |
| kombu | 5.7.0 |
| packaging | 26.4 |
| pluggy | 1.7.0 |
| prompt-toolkit | 3.0.53 |
| psycopg | 3.3.10 |
| psycopg-binary | 3.3.10 |
| pygments | 2.21.0 |
| pytest | 9.2.0 |
| pytest-asyncio | 1.5.0 |
| python-dateutil | 2.9.0.post0 |
| pyyaml | 6.0.4 |
| six | 1.17.0 |
| sqlalchemy | 2.1.10 |
| typing-extensions | 4.16.0 |
| tzdata | 2026.6 |
| tzlocal | 5.4.5 |
| vine | 5.1.0 |
| wcwidth | 0.9.6 |

Notes:
- `celery` approved for locking only (companion item C1 not implemented).
- The container-log review for item 4 (superuser sessions carrying only harness statements) needs `docker logs`, which only the user can run; it is performed later from log output the user supplies. Task 1 provides the fixture-level guarantees only: `runtime_conn` allow-list `nexus_app` / `nexus_outbox_relay` / `nexus_mailer` checked before connecting, then `current_user = role` and `NOT rolsuper` after; `harness_conn` fails unless the test carries `privileged_harness`.

### Phase A status
Suite collects (30 tests, no import errors): `uv run pytest --collect-only -q`. RED/GREEN results are recorded below in Phase B.

### Accepted risks and hardening decisions (fix round 1)
- F5: the superuser password is in the container environment, readable only by root in WSL (`docker inspect`, `/proc/1/environ`). Accepted. The user must never paste `docker inspect` or `docker compose config` output.
- F8: optional hardening (`cap_drop`, `read_only`) not applied; `no-new-privileges` is kept.
- F9: tmpfs pages may be swapped to the WSL2 swap file. Accepted for throw-away random data.
- Server auth: `--auth-host=scram-sha-256 --auth-local=scram-sha-256` at initdb; `log_line_prefix` records user, database and application_name (`g2-bootstrap`, `g2-migrator`, `g2-harness`, `g2-runtime`) for the superuser-session log review.
- Password setting: `apply.py` sends only client-side SCRAM verifiers, with `log_statement=none` and `log_min_error_statement=panic` in that session.
- Superuser connections: `admin_conn` is refused under pytest unless the test carries `privileged_harness` (conftest autouse gate).

### `.env` file ACL (observed with `icacls .env`, no secrets in this output)
```
.env BUILTIN\Administrators:(F)
     NT AUTHORITY\SYSTEM:(F)
     DESKTOP-TCJGVC1\Admin:(F)
```
The file is created 0600 and, on Windows, `gen_env.py` removes inheritance on this one file and grants only the current user, SYSTEM and Administrators, then verifies. Before this, the inherited ACL also granted read to `CodexSandboxUsers`. No other file or folder ACL was touched.

## 2. RED run (before `bootstrap/00_cluster.sql` exists)

Run against the fresh container (commit `5af4f73`), `.env` unchanged. The three passing tests need no database. Each error is for the expected reason: `nexus_g2` does not exist (harness/runtime connections), or the login role does not exist (PostgreSQL reports a missing role as a password authentication failure). No harness bug: all 27 errors are connection-time.

| Outcome | Test | Reason |
|---|---|---|
| PASSED | `tests/test_roles.py::test_runtime_fixture_refuses_superuser` |  |
| PASSED | `tests/test_roles.py::test_harness_conn_requires_marker` |  |
| PASSED | `tests/test_roles.py::test_admin_conn_gated_without_marker` |  |
| ERROR | `tests/test_roles.py::test_server_version` | database "nexus_g2" does not exist |
| ERROR | `tests/test_roles.py::test_login_roles_not_privileged` | database "nexus_g2" does not exist |
| ERROR | `tests/test_roles.py::test_owner_roles_nologin_noinherit` | database "nexus_g2" does not exist |
| ERROR | `tests/test_roles.py::test_memberships_exact` | database "nexus_g2" does not exist |
| ERROR | `tests/test_roles.py::test_no_runtime_role_reaches_owner[nexus_invitation_lookup-nexus_app]` | database "nexus_g2" does not exist |
| ERROR | `tests/test_roles.py::test_no_runtime_role_reaches_owner[nexus_invitation_lookup-nexus_outbox_relay]` | database "nexus_g2" does not exist |
| ERROR | `tests/test_roles.py::test_no_runtime_role_reaches_owner[nexus_invitation_lookup-nexus_mailer]` | database "nexus_g2" does not exist |
| ERROR | `tests/test_roles.py::test_no_runtime_role_reaches_owner[nexus_mail_prepare_owner-nexus_app]` | database "nexus_g2" does not exist |
| ERROR | `tests/test_roles.py::test_no_runtime_role_reaches_owner[nexus_mail_prepare_owner-nexus_outbox_relay]` | database "nexus_g2" does not exist |
| ERROR | `tests/test_roles.py::test_no_runtime_role_reaches_owner[nexus_mail_prepare_owner-nexus_mailer]` | database "nexus_g2" does not exist |
| ERROR | `tests/test_roles.py::test_no_runtime_role_reaches_owner[nexus_mail_token_owner-nexus_app]` | database "nexus_g2" does not exist |
| ERROR | `tests/test_roles.py::test_no_runtime_role_reaches_owner[nexus_mail_token_owner-nexus_outbox_relay]` | database "nexus_g2" does not exist |
| ERROR | `tests/test_roles.py::test_no_runtime_role_reaches_owner[nexus_mail_token_owner-nexus_mailer]` | database "nexus_g2" does not exist |
| ERROR | `tests/test_roles.py::test_no_runtime_role_reaches_owner[nexus_mail_complete_owner-nexus_app]` | database "nexus_g2" does not exist |
| ERROR | `tests/test_roles.py::test_no_runtime_role_reaches_owner[nexus_mail_complete_owner-nexus_outbox_relay]` | database "nexus_g2" does not exist |
| ERROR | `tests/test_roles.py::test_no_runtime_role_reaches_owner[nexus_mail_complete_owner-nexus_mailer]` | database "nexus_g2" does not exist |
| ERROR | `tests/test_roles.py::test_no_runtime_role_reaches_owner[nexus_token_consume_owner-nexus_app]` | database "nexus_g2" does not exist |
| ERROR | `tests/test_roles.py::test_no_runtime_role_reaches_owner[nexus_token_consume_owner-nexus_outbox_relay]` | database "nexus_g2" does not exist |
| ERROR | `tests/test_roles.py::test_no_runtime_role_reaches_owner[nexus_token_consume_owner-nexus_mailer]` | database "nexus_g2" does not exist |
| ERROR | `tests/test_roles.py::test_runtime_settings[nexus_app]` | password authentication failed for user "nexus_migrator" |
| ERROR | `tests/test_roles.py::test_runtime_settings[nexus_outbox_relay]` | password authentication failed for user "nexus_migrator" |
| ERROR | `tests/test_roles.py::test_runtime_settings[nexus_mailer]` | password authentication failed for user "nexus_migrator" |
| ERROR | `tests/test_roles.py::test_runtime_settings[nexus_migrator]` | password authentication failed for user "nexus_migrator" |
| ERROR | `tests/test_roles.py::test_harness_conn_with_marker_is_allowed` | database "nexus_g2" does not exist |
| ERROR | `tests/test_roles.py::test_no_predefined_role_membership[nexus_app]` | database "nexus_g2" does not exist |
| ERROR | `tests/test_roles.py::test_no_predefined_role_membership[nexus_outbox_relay]` | database "nexus_g2" does not exist |
| ERROR | `tests/test_roles.py::test_no_predefined_role_membership[nexus_mailer]` | database "nexus_g2" does not exist |

Summary: `3 passed, 27 errors in 3.78s`

## 3. B0 applied and GREEN

Bootstrap applied with `uv run python scripts/apply.py bootstrap` (output: `bootstrap applied`; passwords set as client-side SCRAM verifiers, nothing logged). Then `uv run pytest -v -rA` on the full suite (role tests, server-config tests, and the database-free unit tests for gen_env and apply.py):

| Outcome | Test | Reason |
|---|---|---|
| PASSED | `tests/test_apply_unit.py::test_create_database_with_other_statement_refused[CREATE/**/DATABASE` |  |
| PASSED | `tests/test_apply_unit.py::test_create_database_with_other_statement_refused[create` |  |
| PASSED | `tests/test_apply_unit.py::test_create_database_with_other_statement_refused[CREATE` |  |
| PASSED | `tests/test_apply_unit.py::test_lone_create_database_accepted[CREATE` |  |
| PASSED | `tests/test_apply_unit.py::test_lone_create_database_accepted[--` |  |
| PASSED | `tests/test_apply_unit.py::test_lone_create_database_accepted[/*` |  |
| PASSED | `tests/test_apply_unit.py::test_other_multistatement_segments_allowed` |  |
| PASSED | `tests/test_gen_env.py::test_acl_accepts_exact_principals` |  |
| PASSED | `tests/test_gen_env.py::test_acl_rejects_lookalikes[DESKTOP-X/Administrator]` |  |
| PASSED | `tests/test_gen_env.py::test_acl_rejects_lookalikes[DESKTOP-X/AdminHelper]` |  |
| PASSED | `tests/test_gen_env.py::test_acl_rejects_lookalikes[OTHERDOM/Admin]` |  |
| PASSED | `tests/test_gen_env.py::test_force_never_writes_unverified_and_keeps_target` |  |
| PASSED | `tests/test_gen_env.py::test_secure_write_replaces_and_leaves_no_temp` |  |
| PASSED | `tests/test_roles.py::test_server_version` |  |
| PASSED | `tests/test_roles.py::test_login_roles_not_privileged` |  |
| PASSED | `tests/test_roles.py::test_owner_roles_nologin_noinherit` |  |
| PASSED | `tests/test_roles.py::test_memberships_exact` |  |
| PASSED | `tests/test_roles.py::test_no_runtime_role_reaches_owner[nexus_invitation_lookup-nexus_app]` |  |
| PASSED | `tests/test_roles.py::test_no_runtime_role_reaches_owner[nexus_invitation_lookup-nexus_outbox_relay]` |  |
| PASSED | `tests/test_roles.py::test_no_runtime_role_reaches_owner[nexus_invitation_lookup-nexus_mailer]` |  |
| PASSED | `tests/test_roles.py::test_no_runtime_role_reaches_owner[nexus_mail_prepare_owner-nexus_app]` |  |
| PASSED | `tests/test_roles.py::test_no_runtime_role_reaches_owner[nexus_mail_prepare_owner-nexus_outbox_relay]` |  |
| PASSED | `tests/test_roles.py::test_no_runtime_role_reaches_owner[nexus_mail_prepare_owner-nexus_mailer]` |  |
| PASSED | `tests/test_roles.py::test_no_runtime_role_reaches_owner[nexus_mail_token_owner-nexus_app]` |  |
| PASSED | `tests/test_roles.py::test_no_runtime_role_reaches_owner[nexus_mail_token_owner-nexus_outbox_relay]` |  |
| PASSED | `tests/test_roles.py::test_no_runtime_role_reaches_owner[nexus_mail_token_owner-nexus_mailer]` |  |
| PASSED | `tests/test_roles.py::test_no_runtime_role_reaches_owner[nexus_mail_complete_owner-nexus_app]` |  |
| PASSED | `tests/test_roles.py::test_no_runtime_role_reaches_owner[nexus_mail_complete_owner-nexus_outbox_relay]` |  |
| PASSED | `tests/test_roles.py::test_no_runtime_role_reaches_owner[nexus_mail_complete_owner-nexus_mailer]` |  |
| PASSED | `tests/test_roles.py::test_no_runtime_role_reaches_owner[nexus_token_consume_owner-nexus_app]` |  |
| PASSED | `tests/test_roles.py::test_no_runtime_role_reaches_owner[nexus_token_consume_owner-nexus_outbox_relay]` |  |
| PASSED | `tests/test_roles.py::test_no_runtime_role_reaches_owner[nexus_token_consume_owner-nexus_mailer]` |  |
| PASSED | `tests/test_roles.py::test_runtime_settings[nexus_app]` |  |
| PASSED | `tests/test_roles.py::test_runtime_settings[nexus_outbox_relay]` |  |
| PASSED | `tests/test_roles.py::test_runtime_settings[nexus_mailer]` |  |
| PASSED | `tests/test_roles.py::test_runtime_settings[nexus_migrator]` |  |
| PASSED | `tests/test_roles.py::test_runtime_fixture_refuses_superuser` |  |
| PASSED | `tests/test_roles.py::test_harness_conn_requires_marker` |  |
| PASSED | `tests/test_roles.py::test_harness_conn_with_marker_is_allowed` |  |
| PASSED | `tests/test_roles.py::test_no_predefined_role_membership[nexus_app]` |  |
| PASSED | `tests/test_roles.py::test_no_predefined_role_membership[nexus_outbox_relay]` |  |
| PASSED | `tests/test_roles.py::test_no_predefined_role_membership[nexus_mailer]` |  |
| PASSED | `tests/test_roles.py::test_admin_conn_gated_without_marker` |  |
| PASSED | `tests/test_server_config.py::test_server_settings[password_encryption-scram-sha-256]` |  |
| PASSED | `tests/test_server_config.py::test_server_settings[log_connections-receipt,authentication,authorization]` |  |
| PASSED | `tests/test_server_config.py::test_server_settings[log_disconnections-on]` |  |
| PASSED | `tests/test_server_config.py::test_server_settings[log_line_prefix-%m` |  |
| PASSED | `tests/test_server_config.py::test_hba_only_scram` |  |
| PASSED | `tests/test_server_config.py::test_login_role_password_is_scram[nexus_app]` |  |
| PASSED | `tests/test_server_config.py::test_login_role_password_is_scram[nexus_outbox_relay]` |  |
| PASSED | `tests/test_server_config.py::test_login_role_password_is_scram[nexus_mailer]` |  |
| PASSED | `tests/test_server_config.py::test_login_role_password_is_scram[nexus_migrator]` |  |
| PASSED | `tests/test_server_config.py::test_no_role_connects_to_other_databases[postgres-nexus_app]` |  |
| PASSED | `tests/test_server_config.py::test_no_role_connects_to_other_databases[postgres-nexus_outbox_relay]` |  |
| PASSED | `tests/test_server_config.py::test_no_role_connects_to_other_databases[postgres-nexus_mailer]` |  |
| PASSED | `tests/test_server_config.py::test_no_role_connects_to_other_databases[postgres-nexus_migrator]` |  |
| PASSED | `tests/test_server_config.py::test_no_role_connects_to_other_databases[postgres-nexus_invitation_lookup]` |  |
| PASSED | `tests/test_server_config.py::test_no_role_connects_to_other_databases[postgres-nexus_mail_prepare_owner]` |  |
| PASSED | `tests/test_server_config.py::test_no_role_connects_to_other_databases[postgres-nexus_mail_token_owner]` |  |
| PASSED | `tests/test_server_config.py::test_no_role_connects_to_other_databases[postgres-nexus_mail_complete_owner]` |  |
| PASSED | `tests/test_server_config.py::test_no_role_connects_to_other_databases[postgres-nexus_token_consume_owner]` |  |
| PASSED | `tests/test_server_config.py::test_no_role_connects_to_other_databases[template1-nexus_app]` |  |
| PASSED | `tests/test_server_config.py::test_no_role_connects_to_other_databases[template1-nexus_outbox_relay]` |  |
| PASSED | `tests/test_server_config.py::test_no_role_connects_to_other_databases[template1-nexus_mailer]` |  |
| PASSED | `tests/test_server_config.py::test_no_role_connects_to_other_databases[template1-nexus_migrator]` |  |
| PASSED | `tests/test_server_config.py::test_no_role_connects_to_other_databases[template1-nexus_invitation_lookup]` |  |
| PASSED | `tests/test_server_config.py::test_no_role_connects_to_other_databases[template1-nexus_mail_prepare_owner]` |  |
| PASSED | `tests/test_server_config.py::test_no_role_connects_to_other_databases[template1-nexus_mail_token_owner]` |  |
| PASSED | `tests/test_server_config.py::test_no_role_connects_to_other_databases[template1-nexus_mail_complete_owner]` |  |
| PASSED | `tests/test_server_config.py::test_no_role_connects_to_other_databases[template1-nexus_token_consume_owner]` |  |
| PASSED | `tests/test_server_config.py::test_nexus_g2_database_privileges[nexus_app]` |  |
| PASSED | `tests/test_server_config.py::test_nexus_g2_database_privileges[nexus_outbox_relay]` |  |
| PASSED | `tests/test_server_config.py::test_nexus_g2_database_privileges[nexus_mailer]` |  |
| PASSED | `tests/test_server_config.py::test_nexus_g2_database_privileges[nexus_migrator]` |  |
| PASSED | `tests/test_server_config.py::test_nexus_g2_database_privileges[nexus_invitation_lookup]` |  |
| PASSED | `tests/test_server_config.py::test_nexus_g2_database_privileges[nexus_mail_prepare_owner]` |  |
| PASSED | `tests/test_server_config.py::test_nexus_g2_database_privileges[nexus_mail_token_owner]` |  |
| PASSED | `tests/test_server_config.py::test_nexus_g2_database_privileges[nexus_mail_complete_owner]` |  |
| PASSED | `tests/test_server_config.py::test_nexus_g2_database_privileges[nexus_token_consume_owner]` |  |
| PASSED | `tests/test_server_config.py::test_public_has_nothing_on_database_or_public_schema` |  |
| PASSED | `tests/test_server_config.py::test_no_role_has_create_or_usage_on_public_schema[nexus_app]` |  |
| PASSED | `tests/test_server_config.py::test_no_role_has_create_or_usage_on_public_schema[nexus_outbox_relay]` |  |
| PASSED | `tests/test_server_config.py::test_no_role_has_create_or_usage_on_public_schema[nexus_mailer]` |  |
| PASSED | `tests/test_server_config.py::test_no_role_has_create_or_usage_on_public_schema[nexus_migrator]` |  |
| PASSED | `tests/test_server_config.py::test_no_role_has_create_or_usage_on_public_schema[nexus_invitation_lookup]` |  |
| PASSED | `tests/test_server_config.py::test_no_role_has_create_or_usage_on_public_schema[nexus_mail_prepare_owner]` |  |
| PASSED | `tests/test_server_config.py::test_no_role_has_create_or_usage_on_public_schema[nexus_mail_token_owner]` |  |
| PASSED | `tests/test_server_config.py::test_no_role_has_create_or_usage_on_public_schema[nexus_mail_complete_owner]` |  |
| PASSED | `tests/test_server_config.py::test_no_role_has_create_or_usage_on_public_schema[nexus_token_consume_owner]` |  |
| PASSED | `tests/test_server_config.py::test_application_names` |  |

Summary: `90 passed in 3.02s` (at commit `00cb062`). Superseded by the final run in §5: 96 passed at `9574543`.

## 4. Accepted residuals (security review, Phase B)
- L3: temp-file pre-hardening handle race. It requires a local attacker, as another principal, to win a race on a random temp name; the ACL is verified before any secret is written.
- L4: the allowed principal is derived from environment variables (single local account here).
- L5: `check_segments` ignores string literals and dollar quotes; the server rejects CREATE DATABASE inside an implicit transaction anyway, so this fails safe.
- Role settings are stored without `IN DATABASE` scope (roles cannot connect to other databases).
- template0 keeps PUBLIC CONNECT (`datallowconn = false`); the revoke is deferred to the Task 2 bootstrap rebuild.
- Role settings are user-overridable defaults, not a privilege boundary.
- Login roles can change their own password (PostgreSQL cannot revoke this).
- `.gitignore` ignores `.env*` (except `.env.example`), covering any `.env.tmp-<hex>` file left by a hard-killed gen_env.

## 5. Final test run (fix round 2, commit `9574543`)

`uv run pytest -q -W error`, run again by the controller for this evidence update against the running container (bootstrap not re-run, `.env` untouched):

```
96 passed in 2.08s
```

The 96 are the 90 in §3 plus six added in fix round 2:

| Test | Purpose |
|---|---|
| `tests/test_roles.py::test_wide_scope_fixture_cannot_open_admin_conn` | A module-scoped fixture cannot open a superuser connection, even for a marked test |
| `tests/test_apply_unit.py::test_valid_passwords_accepted` | `check_passwords` accepts valid keys |
| `tests/test_apply_unit.py::test_empty_or_short_password_refused_naming_only_key[]` | Empty value refused; message names only the key |
| `tests/test_apply_unit.py::test_empty_or_short_password_refused_naming_only_key[abc123XYZ]` | Short value refused |
| `tests/test_apply_unit.py::test_empty_or_short_password_refused_naming_only_key[xxx…(31)]` | 31-character value refused |
| `tests/test_apply_unit.py::test_missing_password_key_refused` | Missing key refused |

## 6. Server logging verification and connection reconciliation

All log figures in this section come from `docker logs g2-postgres`, which only the user can run (sudo, no docker group). The user ran read-only commands supplied by the controller and pasted their output. The controller did not see the raw log.

### 6.1 Logging verification
- Authentication: every logged authentication used SCRAM-SHA-256. There were no matches for weak methods (`trust`, `md5`, `password`) and no secret values in the log.
- Attribution: `log_line_prefix` is `%m [%p] %q%u@%d/%a ` (source: command line). Each session's application name (`g2-bootstrap`, `g2-migrator`, `g2-harness`, `g2-runtime`) is in the `application_name=` field of its `connection authorized` message and in the `%a` prefix of its `disconnection` line.
- The `%a` prefix shows `[unknown]` on `connection authorized` lines. This is expected: PostgreSQL logs that message before the client's `application_name` setting is applied. The message text still carries the name. No configuration change was made.
- Limit: `log_statement` is off by design (the password session must not log statements), so the log shows **who** held each superuser session and **when**, but not **what** it ran. The "superuser sessions carry only harness statements" check (§1 Notes, item 4) is therefore covered by the fixture guarantees, not by the log.

### 6.2 Reconciling `g2-harness` connections and disconnections
At first the log showed more `g2-harness` `connection authorized` lines than `disconnection` lines: 719 against 420, a gap of 299. The controller confirmed that no harness session was still open (`pg_stat_activity` showed only the controller's own check session). The user then ran the read-only reconcile script (`reconcile-harness.sh`). For each `g2-harness` authorized backend, keyed by PID, it looks for that PID's `disconnection` line and, failing that, its startup `FATAL`. It masks quoted names as `"*"` and prints no statement text. Its output, as the user reported it:

```
g2-harness authorized=812
with_disconnection=513
FATAL_during_startup=299
neither=0
All 299 startup failures: FATAL: database "*" does not exist
```

Explanation:
- PostgreSQL writes `connection authorized` after authentication, before it looks up the requested database. A missing database then ends the backend with `FATAL` before the session's disconnection logging is set up. So these backends have an authorized line but no `disconnection` line.
- `g2-harness` connections only ever target `postgres` (the `admin_conn` default, which always exists) or `nexus_g2` (`harness_conn`) (`tests/g2db.py`). So the masked database can only be `nexus_g2`, which did not exist before B0 was applied. This matches the RED run in §2, where every harness connection failed with `database "nexus_g2" does not exist`.
- The gap stayed at exactly 299 between the two readings (719/420, then 812/513), although 93 more harness sessions ran in between and all of them disconnected normally. So no startup failures happened after bootstrap.
- 299 = 13 × 23, and each pre-bootstrap full run makes 23 failing harness connections (§2). This is consistent with 13 runs before bootstrap. The number of runs is not independently confirmed.
- `neither=0`: every authorized `g2-harness` backend either disconnected normally or failed at startup on the missing database. No harness session leaked or went unexplained.

Limits of the reconciliation: backends are paired by PID, so a reused PID would merge two sessions into one entry. The container runs in its own PID namespace and has started on the order of a thousand backends, so PID reuse is unlikely, but the script does not rule it out. The counts cover the log up to the moment the user ran the script. The controller's later test run (§5) is not included.

## 7. Task 1 check against the approved plan

Plan: `docs/superpowers/plans/2026-12-12-g2-security-prototype.md`, Task 1.

| Plan item | Status | Evidence |
|---|---|---|
| Files: `compose.yaml`, `pyproject.toml`, `.env.example`, `bootstrap/00_cluster.sql`, `scripts/apply.py`, `tests/conftest.py`, `tests/test_roles.py` | Done | All present at `9574543`; `.env.example` tracked, `.env*` otherwise ignored |
| Interface `runtime_conn(role)` (autocommit configurable; refuses superuser) | Done | `tests/g2db.py`: allow-list before connecting, `current_user` and `NOT rolsuper` checked after (ruling R2) |
| Interface `migrator_conn()` | Done | `tests/g2db.py` |
| Interface `harness_conn()` (needs `privileged_harness`) | Done, signature differs | `harness_conn(request)`: it takes the pytest request to read the marker. The gate is also enforced inside `admin_conn` |
| Interface `wait_until_blocked(pid)` | Done, signature differs | `wait_until_blocked(harness, pid, timeout=10.0)`: it polls on the caller's harness connection. Not exercised until a later task |
| Step 1: the 8 tests in the plan table | Done | All 8 present (30 parametrised cases in `test_roles.py`, plus the server-config and unit tests) |
| `test_server_version` (>= 180007) | Pass | §5 |
| `test_login_roles_not_privileged` | Pass | §5 |
| `test_owner_roles_nologin_noinherit` | Pass | §5 |
| `test_memberships_exact` | Pass | §5 |
| `test_no_runtime_role_reaches_owner` (15 cases) | Pass | §5 |
| `test_runtime_settings` (read committed, `search_path = nexus`, relay/mailer `lock_timeout` 2s and `statement_timeout` 10s) | Pass | §5 |
| `test_runtime_fixture_refuses_superuser` | Pass | §5 |
| `test_no_predefined_role_membership` | Pass | §5 |
| Step 2: RED fails at connection | Done | §2: 3 passed, 27 errors, all at connection time |
| Step 3: `00_cluster.sql` (B0) and `apply.py` | Done | `a4c7639`; schema `nexus` deferred to Task 2 (ruling R1) |
| Step 4: GREEN | Done | §3 (90 at `00cb062`), §5 (96 at `9574543`) |
| Step 5: record results in `EVIDENCE.md` | Done | §1–§7. Results are in §2–§6, not only §1 |

Reviews: Phase A security review approved for container start after fix round 1 (`e0d1528`). Phase B task review approved; Phase B security review approved with no Critical, High or Medium findings. Fix round 2 (`9574543`) approved on scoped re-review.

### Carried to Task 2 (not done in Task 1)
- `CREATE SCHEMA nexus AUTHORIZATION nexus_migrator` goes into the cluster-admin bootstrap (ruling R1).
- `REVOKE CONNECT ON DATABASE template0 FROM PUBLIC` and `IN DATABASE nexus_g2` scoping of role settings, applied at the Task 2 bootstrap rebuild (ruling R14).
- Any future GRANT to `nexus_migrator` must say `WITH INHERIT FALSE`.
- Default privileges must cover the owner roles.
- Deferred minors from review: the eager migrator fixture; a weak POSIX `--force` test; wide-scope fixture finalizers running under the item's gate state (hypothetical); the private `_gate_open` read in conftest.
- ADR-005 stays **Proposed**.

## 8. Task 2: schema, tables, ledger and privilege oracle

Plan: `docs/superpowers/plans/2026-12-12-g2-task2-schema-and-privilege-oracle.md` (revision 2). Branch `g2-task2` from `e48e079`.

### 8.1 R1: RED (current Task 1 cluster, untouched)

Command: `uv run pytest -q -W error -rA`, run once against the live Task 1 cluster (`127.0.0.1:55432`, `.env` unchanged, no bootstrap or migrate run, no DDL or DCL issued). The tests, YAML, placeholder lock and stubs come from Task 2 Step 2.

```
125 failed, 98 passed, 146 errors in 11.54s
```

369 tests were collected: the 96 Task 1 tests plus 273 new ones (`test_apply_unit.py` +111, `test_privileges.py` 148, `test_migrations.py` 12, `test_server_config.py` +2).

**Passed (98).**

- The 96 Task 1 tests (`test_roles.py` 31, `test_server_config.py` 47, `test_apply_unit.py` 12, `test_gen_env.py` 6).
- `test_privileges.py::test_no_temp_privilege` and `test_privileges.py::test_migrator_has_no_database_create`. These properties already hold on the Task 1 cluster (no `TEMPORARY` or `CREATE` on `nexus_g2` for anyone), and both tests are ordinary `has_database_privilege` checks.

**Failed or errored (271), by reason.** Every reason is one that plan §5 R1 names. The DB-backed oracle and ledger tests check readiness first (fixture `oracle` in `test_privileges.py`, autouse fixture `_require_ledger` in `test_migrations.py`), so they stop at the missing schema before any `privspec` stub or mutation runs. "No tables" and "no default ACL" are covered by that first reason, because schema `nexus` does not exist. The `privileged_harness` mutation tests all errored in that fixture, before their harness connection opened, so no statement was sent and nothing needed rolling back.

| Test | Cases | Outcome | Reason |
|---|---|---|---|
| `test_apply_unit.py::test_checksum_normalises_line_endings` | 1 | FAILED | `NotImplementedError` (stub) |
| `test_apply_unit.py::test_discover_orders_and_rejects_duplicates` | 1 | FAILED | `NotImplementedError` |
| `test_apply_unit.py::test_plan_pending_after_applied` | 1 | FAILED | `NotImplementedError` |
| `test_apply_unit.py::test_plan_rejects_changed_missing_out_of_order` | 1 | FAILED | `NotImplementedError` |
| `test_apply_unit.py::test_transaction_control_in_migration_rejected` | 72 | FAILED | `NotImplementedError` |
| `test_apply_unit.py::test_scanner_accepts_quoted_and_commented_keywords` | 14 | FAILED | `NotImplementedError` |
| `test_apply_unit.py::test_scanner_splits_correctly` | 1 | FAILED | `NotImplementedError` |
| `test_apply_unit.py::test_scanner_fails_closed` | 10 | FAILED | `NotImplementedError` |
| `test_apply_unit.py::test_static_check_runs_before_any_db_access` | 1 | FAILED | `NotImplementedError` |
| `test_apply_unit.py::test_advisory_lock_is_first_in_every_transaction` | 1 | FAILED | `NotImplementedError` |
| `test_apply_unit.py::test_migrate_sets_own_lock_timeout` | 1 | FAILED | `NotImplementedError` |
| `test_apply_unit.py::test_missing_ledger_rejected_after_lock` | 1 | FAILED | `NotImplementedError` |
| `test_apply_unit.py::test_concurrent_ledger_change_detected` | 2 | FAILED | `NotImplementedError` |
| `test_apply_unit.py::test_failure_rolls_back_file_and_ledger` | 1 | FAILED | `NotImplementedError` |
| `test_apply_unit.py::test_xact_id_change_detected` | 1 | FAILED | `NotImplementedError` |
| `test_apply_unit.py::test_migrate_refuses_wrong_identity` | 2 | FAILED | `NotImplementedError` |
| `test_privileges.py::test_spec_rejects_bad_entries` | 10 | FAILED | `NotImplementedError` |
| `test_privileges.py::test_expected_acl_stage_filtering` | 1 | FAILED | `NotImplementedError` |
| `test_privileges.py::test_owner_exclusion_rules` | 1 | FAILED | `NotImplementedError` |
| `test_privileges.py::test_spec_loads_and_validates` | 1 | ERROR (setup, fixture `spec`) | `NotImplementedError` |
| `test_privileges.py::test_final_spec_lock` | 1 | ERROR (setup) | `NotImplementedError` |
| `test_privileges.py::test_stages_monotonic` | 1 | ERROR (setup) | `NotImplementedError` |
| `test_privileges.py::test_final_stage_is_complete_matrix` | 1 | ERROR (setup) | `NotImplementedError` |
| `test_privileges.py::test_oracle_parametrisation_nonempty` | 1 | ERROR (setup) | `NotImplementedError` |
| `test_privileges.py::test_grant_matches_spec` | 90 | ERROR (setup, fixture `oracle`) | schema `nexus` missing |
| `test_privileges.py::test_default_acl_revokes_public` | 12 | ERROR (setup) | schema `nexus` missing |
| `test_privileges.py::test_schema_acl_matches_spec` | 2 | ERROR (setup) | schema `nexus` missing |
| `test_privileges.py::test_every_table_classified`, `test_spec_columns_match_catalog`, `test_tenant_tables_have_tenant_id_and_composite_unique`, `test_no_sequences_or_identity`, `test_no_unexpected_schemas`, `test_users_created_at_column`, `test_users_created_at_defaults_on_insert`, `test_ledger_acl_matches_spec`, `test_database_acl_matches_spec`, `test_function_acl_matches_spec`, `test_type_acl_matches_spec`, `test_effective_check_excludes_only_owners`, `test_type_exclusions_are_only_row_and_array_types`, `test_no_public_acl`, `test_default_acl_representation_matches`, `test_ownership_matches_spec` | 16 | ERROR (setup) | schema `nexus` missing |
| `test_privileges.py` `privileged_harness` tests: `test_owner_exclusion_does_not_hide_wrong_owner`, `test_new_function_gets_no_public_execute`, `test_new_type_gets_no_public_usage`, `test_definer_composite_return_callable_without_type_usage`, `test_oracle_distinguishes_table_and_column_grants`, `test_oracle_detects_unexpected_grant`, `test_oracle_detects_missing_grant`, `test_oracle_detects_grant_option`, `test_oracle_detects_membership_privilege` | 9 | ERROR (setup, before the harness connection) | schema `nexus` missing |
| `test_migrations.py`: `test_ledger_rows_match_files`, `test_migrate_rerun_is_noop`, `test_changed_checksum_rejected`, `test_applied_migration_missing_rejected`, `test_out_of_order_rejected`, `test_failed_migration_leaves_no_trace` (2), `test_ledger_lock_serialises_runs`, `test_advisory_lock_serialises_runs`, `test_runtime_roles_cannot_reach_ledger` (3) | 12 | ERROR (setup, fixture `_require_ledger`) | schema `nexus_meta` missing |
| `test_server_config.py::test_template0_public_connect_revoked` | 1 | FAILED | `template0` PUBLIC `CONNECT`/`TEMPORARY` present |
| `test_server_config.py::test_role_settings_scoped_to_nexus_g2` | 1 | FAILED | unscoped settings for `nexus_app`, `nexus_mailer`, `nexus_migrator`, `nexus_outbox_relay` |

Totals: `NotImplementedError` 128 (111 + 12 failed, 5 setup errors); schema `nexus` missing 129; schema `nexus_meta` missing 12; `template0` PUBLIC `CONNECT` present 1; unscoped settings 1. That is 271, with no other reason. The output contains no secret and no SQL text from the product code.

`spec/privileges.final.sha256` holds a placeholder at this commit (controller ruling P1). It is computed in Step 4 from the implemented `expected_acl(spec, "M080")` (§8.1.2).

### 8.1.1 Phase U: unit GREEN (no database)

`tests/privspec.py` and the `scripts/apply.py` ledger, scanner and migrate functions are implemented (Step 4). The cluster is unchanged. Nothing in this phase connected to the database: `migrate()` ran only against the fake connection in `test_apply_unit.py`, which `g2db.migrator_conn` is patched to return.

Command (the no-DB `test_privileges.py` tests are named explicitly, so no DB-backed test is collected):

```
uv run pytest -q -W error -rA tests/test_apply_unit.py \
  tests/test_privileges.py::test_spec_loads_and_validates tests/test_privileges.py::test_spec_rejects_bad_entries \
  tests/test_privileges.py::test_final_spec_lock tests/test_privileges.py::test_stages_monotonic \
  tests/test_privileges.py::test_final_stage_is_complete_matrix tests/test_privileges.py::test_expected_acl_stage_filtering \
  tests/test_privileges.py::test_oracle_parametrisation_nonempty tests/test_privileges.py::test_owner_exclusion_rules
```

```
140 passed in 2.25s
```

- `test_apply_unit.py`: 123, that is the 12 Task 1 cases plus 111 new ones (72 transaction-control rejections, 14 scanner acceptances, 10 fail-closed cases, and the checksum, discover, plan, lock-order, lock-timeout, missing-ledger, concurrent-change, rollback, transaction-ID and identity tests).
- `test_privileges.py` (no DB): 17, namely `test_spec_loads_and_validates`, `test_spec_rejects_bad_entries` (10 cases), `test_final_spec_lock`, `test_stages_monotonic`, `test_final_stage_is_complete_matrix`, `test_expected_acl_stage_filtering`, `test_oracle_parametrisation_nonempty` and `test_owner_exclusion_rules`.
- `tests/test_gen_env.py` (no DB, Task 1) was also re-run: `6 passed`.

Expected-state sizes from `expected_acl(spec, stage)`: B0 4; M010 to M040 24 (4 database, 8 schema `USAGE`, 12 default-ACL self-entries); M050 142; M060 221; M070 and M080 240.

### 8.1.2 Final-spec lock (`spec/privileges.final.sha256`)

Value: `bbb602885c581b52e241ef14da26239a070a99e80883e39440e286788880537a`

Computed in Step 4 from the implemented oracle, per plan §4.4 and controller ruling P1, by `privspec.final_lock_digest(load_privilege_spec())`. To re-derive it:

```
uv run python -c "import sys; sys.path.insert(0, 'tests'); import privspec; print(privspec.final_lock_digest(privspec.load_privilege_spec()))"
```

The canonical material (`privspec.final_lock_material`) is UTF-8 text with LF line ends and a trailing LF, 340 lines and 25,057 bytes:

1. One line per entry of `expected_acl(spec, "M080")`: `acl|kind|object|column|grantee|privilege|grantable|grantor`, with `None` rendered as an empty field and `grantable` as `False`. The lines are sorted as strings. There are 240: 197 column, 14 table, 12 default ACL, 8 schema, 5 function and 4 database entries.
2. Then one line per (grantee, YAML table): `count|grantee|table|n`, where `n` is the number of table- and column-level entries. Tables are in sorted order, and grantees follow the spec's `roles` order, then `PUBLIC`. That is 10 tables × 10 grantees = 100 lines, including zero counts.
3. The SHA-256 hex digest of that text is the lock.

Checked without a database: removing one column from a final grant changes the digest. Changing only a `since` does not, because the lock covers the final state; per-stage expectations are covered by `test_stages_monotonic` and `test_final_stage_is_complete_matrix`.

### 8.1.3 Fix round 1: security finding M1 and ruling R-L2 (no database)

**M1, session state carried between migration transactions.**

Every migrate transaction now runs in this order:

1. `pg_catalog.set_config('lock_timeout', …, true)`;
2. `pg_catalog.pg_advisory_xact_lock(…)`;
3. `SET LOCAL standard_conforming_strings = on` and `SET LOCAL search_path = pg_catalog, pg_temp`;
4. one check query: `current_user` = `nexus_migrator`, `standard_conforming_strings` = `on`, `search_path` = `pg_catalog, pg_temp`;
5. then the ledger, and in a per-file transaction, the file.

If the check fails, migrate raises `MigrationError("session state check failed …")`. The reason is fixed and carries no values, the transaction rolls back, and nothing executes. The pre-flight transaction applies the same pin and check.

Every catalog function, relation and operator that `apply.py` uses is schema-qualified (`pg_catalog.*`, `OPERATOR(pg_catalog.=)`, `::pg_catalog.text`). This covers the identity query too.

The server lexes the whole file before it executes any of it. So a `SET` left by an earlier migration, by `PGOPTIONS`, or by a role setting can no longer change how the file is lexed, and cannot shadow the lock or the transaction-ID backstop.

**R-L2, error output.** Database errors are now reported as the migration ID, the SQLSTATE and a fixed reason, for example `030_x: migration failed, database error (SQLSTATE 22012)` or `lock timeout (SQLSTATE 55P03)`. `diag.message_primary` is no longer used, because it can echo SQL fragments or values.

**Constraint for Step 8 and every later migration.** Files run with `search_path = pg_catalog, pg_temp`, so M010, M020 and all later migrations must schema-qualify every object they create or reference (`nexus.<table>`, `nexus_meta.<table>`, `nexus.<type>`). An unqualified `CREATE TABLE` would target `pg_catalog` and fail. A file may still `SET` within its own transaction. The next transaction re-pins the session.

**Tests:**

- Unit tests, with the fake connection:
  - `test_session_state_pinned_and_checked_in_every_transaction`;
  - `test_wrong_session_state_rejected_before_execution` (pre-flight and per-file);
  - `test_catalog_calls_are_schema_qualified`;
  - `test_error_output_is_sqlstate_and_fixed_reason_only` (a fake error whose `message_primary` contains SQL text is never printed);
  - `test_advisory_lock_is_first_in_every_transaction` and `test_missing_ledger_rejected_after_lock`, updated for the pin-then-check order.
- Integration tests in `test_migrations.py`, written now; they first run at GREEN:
  - `test_carried_over_session_state_cannot_split_a_migration`: the reviewer's two-file exploit, `900_scs_off` then `901_exploit`;
  - `test_pgoptions_session_state_cannot_split_a_migration`: the same file under `PGOPTIONS` `standard_conforming_strings=off` and `search_path=nexus,pg_catalog`.

  Both expect SQLSTATE 42601 for the exploit file, no `nexus.zz_exploit`, and no ledger row for it. Cleanup removes the session-only `900_scs_off` ledger row, so the database ends as it began.
- `test_failed_migration_leaves_no_trace` now expects SQLSTATE `22012` and `2D000`, not the message text.

Command and output:

```
uv run pytest -q -W error tests/test_apply_unit.py <the 8 no-DB test_privileges.py functions, as in s8.1.1>
145 passed in 1.82s
```

That is `test_apply_unit.py` 128 (123 + 5 new) and `test_privileges.py` no-DB 17. `tests/test_gen_env.py`: 6 passed. Full collection: 376 tests.

### 8.1.4 Revision 3 corrections R3-1 to R3-4 (no database)

Requested by the project owner after Steps 1–5 (plan §10, revision 3). The container and the database were not touched. No database command was run. The DB-backed tests below are written, but they run for the first time at R2/GREEN, after the separately approved rebuild (D1).

**R3-1, ownership-transfer bracket (finding C1 / I-1).**

- A non-superuser `ALTER FUNCTION|TYPE … OWNER TO r` needs `r` to hold `CREATE` on the schema, and the owner roles hold only `USAGE`. Each transfer therefore runs inside `GRANT CREATE ON SCHEMA nexus TO r; ALTER … OWNER TO r; REVOKE CREATE ON SCHEMA nexus FROM r;`, followed by a `DO` assertion that no role other than the schema owner holds `CREATE` on `nexus`. All of it is in the file's one transaction (plan §3.5.2).
- `apply.check_owner_transfers` enforces the bracket statically. It runs in `migrate` step 2, before any lock or ledger access.
- `tests/owner_transfer.py` holds the canonical text and the probe objects.
- `test_definer_composite_return_callable_without_type_usage` (D6) now transfers ownership through the bracket.
- **DB tests written, not yet run:**
  - `test_owner_transfer_requires_temporary_create` (negative control, `42501`);
  - `test_owner_transfer_bracket_transfers_ownership`;
  - `test_owner_transfer_grant_invisible_to_other_sessions`;
  - `test_no_persistent_create_on_schemas`;
  - `test_failed_owner_transfer_leaves_no_trace` (2 cases, real `migrate()`).

**R3-2.** The plan's §3.5 now documents the session pin (`search_path = pg_catalog, pg_temp`), the schema-qualification constraint and the fixed-reason message forms, as implemented in fix round 1 (§8.1.3). Code is unchanged for R3-2.

**R3-3.** `nexus.invitation_lookup(bytea)` and `nexus.invitation_lookup_result` are marked `name_provisional: O-1`. The final-spec lock now excludes the ACL entries of provisional objects. In their place it records only the ADR-005 §2.4 contract line, `contract|function|nexus_invitation_lookup|True|EXECUTE=nexus_app`.

- Lock at `e867fa9`: `4e9d063c…2c57` (was `bbb60288…537a`). It was superseded by the follow-up fix below.
- Lock material: 340 lines, 25,029 bytes. That is 239 `acl` lines (4 function entries instead of 5), 1 `contract` line and 100 `count` lines.

**R3-4.** The advisory-lock coverage limits L-1 to L-8 are in plan §3.5.3, and a pointer is in `migrations/000_constants.md`. Code is unchanged for R3-4.

Command and output:

```
uv run pytest -q -W error tests/test_apply_unit.py tests/test_gen_env.py <the 10 no-DB test_privileges.py functions:
  the 8 in s8.1.1 + test_final_lock_excludes_provisional_names + test_spec_rejects_bad_provisional_marker>
190 passed
```

That is `test_apply_unit.py` 160 (128 + 32 owner-transfer cases), `test_gen_env.py` 6, and the no-DB `test_privileges.py` tests 24 (17 + 6 + 1). Full collection: 419 tests.

**Automated security review of `e867fa9` (two findings, both fixed in the follow-up commit):**

1. **High, parser differential.** `check_owner_transfers` used a deny-list (`CREATE`/`ALL`) on the privilege words. PostgreSQL also accepts a privilege spelled as a quoted identifier (`GRANT "create" ON SCHEMA nexus …`), and the scanner sees that only as a placeholder, so it passed. **Fix:** an allow-list (`SELECT INSERT UPDATE DELETE REFERENCES TRIGGER TRUNCATE USAGE EXECUTE`, with column lists ignored). Anything else, including a quoted word, is rejected, except the exact bracket grant. Four new rejected cases and one new accepted case cover it.
2. **Medium, lock weakening.** Provisional types contributed nothing to the lock, so a grant or owner change on one was invisible. **Fix:** every provisional function or type now adds a name-free contract line holding its owner, its definer flag, its grants (or `none`) and `grantable=False`. Three new lock cases cover it.

- New lock: `8361359c07800e3a6267c317172fac2b9a2d3469ba6a1d50fc6f315d52385eaf`. The lock material is 341 lines and 25,105 bytes.
- Run with the same command as above: **198 passed**. That is `test_apply_unit.py` 165, `test_gen_env.py` 6, and the no-DB `test_privileges.py` tests 27.

**Automated review of `a033621` (Medium, parser differential, incomplete fix).** Checked, and not exploitable as described. The scanner replaces comments and quoted constructs with space-padded markers, and then collapses whitespace to single ASCII spaces, so `GRANT`, the privilege list and `ON` always reach the regex with single spaces between them. Unicode whitespace is not whitespace to PostgreSQL, so the server rejects such a statement as a syntax error.

The fail-closed suggestion was taken anyway. A statement containing `GRANT` with no readable `GRANT … ON` list, including a role-membership grant, is now rejected (plan §3.5.2 rule 8). Two new rejected cases cover it. Run: **200 passed** (`test_apply_unit.py` 167, `test_gen_env.py` 6, the no-DB `test_privileges.py` tests 27).

**Independent focused security review of `ddf23fa`** (a fresh Opus reviewer, read-only, no database): **no open High or Medium.**

- **Verified by test run and probes.** It ran `test_apply_unit.py` (167 passed) and about 36 crafted statements through `check_owner_transfers`, with no database. No bypass was found. Role-membership grants are rejected in every form tried: quoted and `U&` names, comments, tabs, newlines, `WITH ADMIN/INHERIT/SET`, `GRANTED BY`, and `CREATE SCHEMA … GRANT`. Object grants are caught by the allow-list.
- **Static acceptances the server rejects anyway:** `GʀANT` (Unicode small-capital R) is a syntax error in PostgreSQL. `DO` bodies are opaque by design, and the run-time gate SEC-L4 (plan §13) covers them.
- **No false positives on the M010/M020 forms** in plan §3.2 and §3.3. The error message is a fixed reason with a line number only.
- **Low, test coverage.** The `quoted-create-odd-spacing` case is caught by the existing allow-list rule, so it does not exercise the new rule. Only `role-membership-grant` does. Suggested addition: `GRANT/**/r\nTO x WITH ADMIN OPTION;`, expecting "without a readable privilege list". Not applied: code changes were out of scope for this round.
- **Info, existing behaviour:**
  - `REVOKE GRANT OPTION FOR …` is rejected with a misleading reason. It fails closed, and no migration needs it.
  - `… WITH GRANT OPTION` on an allow-listed privilege is accepted statically. The oracle detects a grant option at run time. A static rule is optional.

**Rule 8 coverage fix, `419e779` (test-only).** This closes the Low from the `ddf23fa` review. Two tests were added to `tests/test_apply_unit.py`:

- `test_rule8_rejects_role_membership_grant_with_comment_and_newline` uses `GRANT/**/nexus_mail_prepare_owner\nTO nexus_app WITH ADMIN OPTION;`. It asserts rule 8's exact message, `line 1: GRANT statement without a readable privilege list is not allowed`.
- `test_rule8_is_the_only_rule_that_rejects_it` builds a mutant from the live `check_owner_transfers` source with only rule 8's `raise` removed. The mutant accepts the statement, so no other rule rejects it. A count guard fails the test if rule 8's code changes.

Run, no database: `test_apply_unit.py` 169 passed. With the command in this section, **202 passed** (169, plus `test_gen_env.py` 6, plus the no-DB `test_privileges.py` tests 27).

**Independent focused review of `419e779`** (a fresh Opus reviewer, read-only, no database): **no open High or Medium.**

- **Verified by test run and probes:**
  - The commit is test-only: `tests/test_apply_unit.py`, 31 lines added.
  - 169 passed, and the `rule8` tests also pass on their own.
  - The real function rejects the statement with rule 8's unique reason, and the mutant accepts it.
  - The mutant uses a copied namespace, so the module's state is not changed.
  - The count guard catches drift in rule 8's code. `_OWNER_TO` does not match `…_owner\nTO`.
- **Low (optional, not applied).** The mutant's second check (`G + A`) proves only the unclosed-bracket rule survives the edit. Adding `GRANT ALL ON SCHEMA nexus TO x;` would show the allow-list survives too.
- **Info:**
  - The mutant's traceback line numbers are offset.
  - `import inspect` sits in the middle of the file.
  - The live-source mutant is preferred over copying the rules' regexes into a table.

### 8.2 Step 6 rebuild and Step 7 (bootstrap and R2)

**Step 6 (run by the user, 2026-12-12).** The user ran `down` and `up` with the same `.env` and reported the result:

- `g2-postgres` healthy;
- image `postgres:18.7-trixie@sha256:64c8b0d3…9328`;
- port bound to `127.0.0.1:55432` only;
- data on a 512 MiB `tmpfs`;
- 0 project volumes.

No `docker inspect` or `compose config` output was shared.

**Bootstrap.** `uv run python scripts/apply.py bootstrap` printed `bootstrap applied` (exit 0).

**R2, stage B0** (ledger empty, no migration `.sql` files):

```
uv run pytest -q -W error -rA -p no:cacheprovider \
  --deselect tests/test_migrations.py::test_out_of_order_rejected \
  --deselect tests/test_migrations.py::test_changed_checksum_rejected \
  --deselect tests/test_migrations.py::test_carried_over_session_state_cannot_split_a_migration
27 failed, 403 passed, 3 deselected in 32.64s
```

**Deviation from plan §5 R2: three tests were deselected.** They are written for stage M020. At B0, with an empty ledger and no migration files, the temporary migration directory each one builds would hold only its own probe file, so `migrate()` would **commit** it:

- `015_late` would leave `nexus.zz_late` and a ledger row.
- A comment-only `010_schema` would be recorded, which would make the real M010 fail later as "changed checksum".
- `900_scs_off` would add a ledger row that its cleanup then deletes.

These are unrelated database changes. All three run at GREEN (Step 9), where the ledger holds `010_schema` and `020_tables`.

**Passed (403).** All Task 1 tests pass: `test_roles.py`, `test_server_config.py`, `test_gen_env.py` (86), and `test_apply_unit.py` (169, including its 12 Task 1 cases). The bootstrap and security checks that pass include:

- **C-2 and C-3:** `test_template0_public_connect_revoked`, `test_role_settings_scoped_to_nexus_g2`, `test_memberships_exact`.
- **C-1 and ownership:** `test_ownership_matches_spec`, `test_migrator_has_no_database_create`, `test_no_temp_privilege`.
- **Ledger and D-X1:** `test_ledger_acl_matches_spec` and `test_schema_acl_matches_spec[nexus|nexus_meta]` (ACL and effective `USAGE`/`CREATE`), `test_database_acl_matches_spec`, `test_no_public_acl`, and `test_runtime_roles_cannot_reach_ledger` ×3 (`42501`).
- **Oracle:** `test_function_acl_matches_spec`, `test_type_acl_matches_spec`, `test_effective_check_excludes_only_owners`, `test_no_unexpected_schemas`, `test_no_sequences_or_identity`.
- **Migrate on the real database:**
  - `test_migrate_rerun_is_noop`;
  - `test_ledger_lock_serialises_runs` and `test_advisory_lock_serialises_runs` (the lock-timeout bound held);
  - `test_failed_migration_leaves_no_trace` ×2 (`22012`, `2D000`);
  - `test_pgoptions_session_state_cannot_split_a_migration` (`42601`, no commit).
- **R3-1 on the database, first run:**
  - `test_owner_transfer_requires_temporary_create` (`42501` without the bracket);
  - `test_owner_transfer_bracket_transfers_ownership`;
  - `test_owner_transfer_grant_invisible_to_other_sessions`;
  - `test_no_persistent_create_on_schemas`;
  - `test_failed_owner_transfer_leaves_no_trace` ×2 (`42883`, `22012`).

**Failed (27). Each needs M010 or M020:**

| Test(s) | Count | Reason |
|---|---|---|
| `test_default_acl_revokes_public[<role>-<kind>]` | 12 | "no default ACL for <role>/<kind>" (M010) |
| `test_every_table_classified`, `test_spec_columns_match_catalog`, `test_tenant_tables_have_tenant_id_and_composite_unique`, `test_users_created_at_column`, `test_users_created_at_defaults_on_insert` | 5 | "no tables" / "<table>: no table" (M020) |
| `test_owner_exclusion_does_not_hide_wrong_owner`, `test_oracle_distinguishes_table_and_column_grants`, `test_oracle_detects_unexpected_grant`, `test_oracle_detects_membership_privilege` | 4 | `UndefinedTable` on `nexus.tasks`/`tenants`/`users` (M020) |
| `test_new_function_gets_no_public_execute`, `test_new_type_gets_no_public_usage` | 2 | PUBLIC `EXECUTE`/`USAGE` still granted: no default ACL (M010) |
| `test_definer_composite_return_callable_without_type_usage` (D6) | 1 | `(True, True) == (False, False)`: PUBLIC, and so `nexus_mailer`, still has type `USAGE` with no default ACL (M010). The bracket transfer inside it succeeded. |
| `test_oracle_detects_missing_grant` | 1 | Empty diff: `nexus_mailer` holds no schema `USAGE` to revoke before M010 |
| `test_ledger_rows_match_files` | 1 | `[] == ['010_schema', '020_tables']` (no migrations applied) |
| `test_applied_migration_missing_rejected` | 1 | `FileNotFoundError`: `010_schema.sql` does not exist yet, so `migrate` is never called |

**Residue check after R2.** This was a read-only query as `nexus_migrator`:

- ledger: 0 rows;
- relations in `nexus`/`nexus_meta`: 2 (the ledger table and its primary-key index);
- functions: 0; standalone types: 0;
- `pg_default_acl`: 0 rows;
- `zz*` roles: 0;
- both schemas are owned by `nexus_migrator`, with `nspacl` NULL (owner only).

The database is at stage B0, as bootstrap left it.

**Owner decision (2026-12-12, after Step 7).** The stage-specific test selection is approved: the three M020-only tests are deselected at B0, and GREEN runs the complete suite. Recorded in plan §5.1 (revision 3.2). Guard: those three tests now use the `m020_stage` fixture in `tests/test_migrations.py`. Before the body, it **fails** unless every real migration file is applied, with matching checksums, and `010_schema` and `020_tables` are in the ledger. After the body, it checks that the real `migrations/*.sql` files are unchanged. A run at the wrong stage therefore fails before `migrate()` is called, and cannot commit a probe migration. The R2 record above is unchanged.

### 8.2.1 Step 8: M010 and M020

**M010 form (plan §3.2 fallback).** The probe ran as `nexus_migrator` in a rolled-back transaction, one savepoint per statement:

- `ALTER DEFAULT PRIVILEGES FOR ROLE <r> REVOKE EXECUTE ON FUNCTIONS` / `REVOKE USAGE ON TYPES FROM PUBLIC` **succeeded for `nexus_migrator`**.
- The same statement **failed with SQLSTATE 42501 for all five owner roles**, because the migrator's memberships are `SET TRUE, INHERIT FALSE`.
- The fallback `SET ROLE <owner>; ALTER DEFAULT PRIVILEGES REVOKE …; RESET ROLE` **succeeded for all five**, as a second rolled-back probe. It produced global rows (`defaclnamespace = 0`) holding only the self-entry, for example `{nexus_mail_prepare_owner=X/nexus_mail_prepare_owner}` (`f`) and `{…=U/…}` (`T`). After `RESET ROLE`, `current_user` was `nexus_migrator`.
- After the rollback, `pg_default_acl` had 0 rows.
- **M010 therefore uses `FOR ROLE nexus_migrator` for the migrator and the `SET ROLE` fallback for the owners.** No membership changed.

**Before applying:**

- Both files pass `check_no_transaction_control` and `check_owner_transfers` (25 and 13 statements, LF).
- A rolled-back dry run ran them exactly as `migrate` does (lock, session pin, one string per file): 9 tables and 12 default-ACL rows, with `current_user` back to `nexus_migrator`. After the rollback: 0 objects, 0 default-ACL rows, ledger empty.
- The `m020_stage` guard was shown at B0: the three M020-only tests each failed in the fixture ("requires stage M020 or later…"), before `migrate()` was called. Ledger 0 rows, `nexus.zz_late` absent.
- **Independent pre-apply review** (a fresh Opus reviewer, read-only, no database) returned **"Approve to apply"**, with no High or Medium. It checked:
  - M010 against plan §3.2: 8 `USAGE` grantees, no grant on `nexus_meta`, the fallback ending in `RESET ROLE`, and the session role correct for the ledger insert;
  - M020 table by table against plan §3.3 and §3.3.1, including the column order parsed against `spec/privileges.yaml`, `UNIQUE (tenant_id, id)` on the three tenant tables, I-2, I-4, I-5, I-6 and OQ-30 = 8;
  - full schema qualification, and the regex escapes under `standard_conforming_strings = on`.

  It also left:

  - **Low:** the M010 comment cited a missing EVIDENCE section. Before applying, the comment was changed to point here (§8.2.1), and this record was added.
  - **Info:**
    - `apply.py` does not re-check `current_user` after a file runs (defence in depth for future migrations);
    - the foreign keys use the default `NO ACTION`;
    - `UNIQUE (identity_provider_id, subject)` is `NULLS DISTINCT`.

**Apply.**

```
uv run python scripts/apply.py migrate
applied 010_schema
applied 020_tables
uv run python scripts/apply.py migrate
nothing to apply
```

A read-only check followed: the ledger rows are `010_schema` and `020_tables`, both with `applied_by = nexus_migrator`, and each stored checksum equals `file_checksum` of the committed file. The database is at stage M020. GREEN (Step 9) has not been run.

### 8.3 Step 9: GREEN (stage M020)

**Command.** The complete suite ran with nothing deselected (plan §5 row G, §5.1):

```
uv run pytest -q -W error -rA -p no:cacheprovider
433 passed in 34.65s
```

- **Passed:** 433. **Failed:** 0. **Errors:** 0. **Skipped:** 0. **xfail:** 0. **Warnings:** 0. With `-W error`, any warning would have failed the run.
- **Plan count:** 96 Task 1 tests + 337 new tests = 433.

**Tests that failed at B0 now pass.** These include:

- the three deferred `m020_stage` tests: `test_changed_checksum_rejected`, `test_out_of_order_rejected`, `test_carried_over_session_state_cannot_split_a_migration`;
- all 27 expected B0 failures from §5.1, among them:
  - `test_ledger_rows_match_files` and `test_applied_migration_missing_rejected`;
  - the 12 `test_default_acl_revokes_public` cases;
  - `test_new_function_gets_no_public_execute` and `test_new_type_gets_no_public_usage`;
  - D6 `test_definer_composite_return_callable_without_type_usage`;
  - `test_every_table_classified` and `test_spec_columns_match_catalog`.

**Migration checksums.** `file_checksum` was computed before and after the run. Both values were identical, and each matches the stored ledger checksum:

- `010_schema`: `a3e5c1b9e0bd8d7ea7040867bbd4cb85fa6fd251344764281cfb61e4e35a304e`
- `020_tables`: `0bced9e5bc93204ee96faa67ce7518230b8e61d292dc81c92e3e790c802af57a`

The `m020_stage` guard checked this itself, before and after each deferred test.

**Database state afterwards.** This was a read-only check as `nexus_migrator`:

- **ledger:** `010_schema` and `020_tables`, both with `applied_by = nexus_migrator`, checksums equal to the files;
- **tables in `nexus`:** exactly the 9 tables, all with 0 rows;
- **objects:** 0 functions, 0 standalone types, 0 `zz*` relations, 0 `zz*` roles;
- **default ACLs:** 12 `pg_default_acl` rows;
- **schema `CREATE`:** held by no non-owner on `nexus` or `nexus_meta`;
- **oracle:** `privspec.diff(expected_acl(spec, 'M020'), actual_acl)` is empty both ways.

The tests left no residue, and the database is at stage M020. M010 and M020 were not modified, and Step 10 has not been started.
