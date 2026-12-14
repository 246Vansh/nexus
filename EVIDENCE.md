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

> **Superseded by §8.8 (SC-1).** The value and material described below are the pre-fix-round lock (later `8361359c…5eaf`). The current lock, `b3905696…e7dd`, and its material are described in §8.8.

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

### 8.7 Step 10: independent reviews (plan §7), round 1 — 2026-12-13

**Status: NOT APPROVED. Step 10 is open.** Four Medium findings are open (SC-1, CQ-1, CQ-2, CQ-3), and the live-database half of the security review could not run (SR-1). No fix round has been started; no repository file other than this section was changed. ADR-005 is unchanged and **Proposed**.

**Reviewers.** Three fresh subagents, none of which implemented any reviewed SQL or code, each given the spec, the plan and the range `e48e079..3c4332f` (security reviewer: also the whole Task 1 bootstrap at `e48e079`), and no implementer reasoning. All were read-only: no repository edit, no docker command, no `.env` access.

| Reviewer | Model | Verdict |
|---|---|---|
| Security (D2b) | Opus | CHANGES REQUIRED — no High/Medium code defect found, but live catalog verification impossible (SR-1) |
| Spec compliance | session default | YAML content APPROVED; lock CHANGES REQUIRED (SC-1) |
| Code quality | session default | FIX ROUND (CQ-1, CQ-2, CQ-3) |

**Database availability.** At review time `127.0.0.1:55432` refused every TCP connection (checked by the controller and by each reviewer; no docker command was run by anyone). Both full-suite runs by reviewers (`uv run pytest -W error -q`) gave **206 passed, 227 errors**; every error was `psycopg.OperationalError ... Connection refused`, and the 206 passes are the no-database tests. The Step 9 GREEN result (433 passed, §8.3) was therefore **not independently reproduced**. Whether the container stopped or only its port forward was lost is not known; if the container restarted, the tmpfs cluster (stage M020) is gone.

#### Findings (round 1)

| ID | Sev | Title | Affected | Evidence | Remediation |
|---|---|---|---|---|---|
| SR-1 | Medium (process, blocks approval) | Live database privileges not independently compared with the spec | — | Port 55432 refused (above); none of ACLs, owners, `pg_default_acl`, RLS/policies/triggers, row-type `typacl`, `pg_parameter_acl`, ledger rows were observed by the reviewer | Restore the DB (user, sudo); run the reviewer's read-only probe as `nexus_migrator` and the full suite; security reviewer re-checks |
| SC-1 (= SR-2) | **Medium** (spec reviewer; security reviewer rated Low — higher rating kept) | Final-spec lock binds ACL entries only: not object owner, `security_definer`, `since` stage order, or the existence of objects with no grants | `tests/privspec.py:552-584` (`final_lock_material`); `spec/privileges.yaml:253-284` | In-memory YAML mutations left the digest `8361359c…5eaf` unchanged for: `mail_prepare`/`auth_consume_token` definer→false; all 7 guard functions deleted; `guard_users` owner→`nexus_app` or →definer; `mail_prepare_result` deleted/re-owned; `template0` or `nexus_meta` deleted; `nexus_meta` owner→`nexus_app`; all `nexus_app` grants moved `M050`→`M020` (breaks guards-before-grants); `tasks` scope tenant→global; a column dropped from `columns:`. Provisional contract lines lock owner+definer, approved objects do not | One canonical line per object in the lock material (database, schema, table+columns, function owner/definer/args, type owner), plus `since`; test that every table grant's `since` is after the guard (M030) stage; mutation tests for each case above; regenerate the lock in the same commit |
| CQ-1 | Medium | §4.3 "every relation classified" enforced only for `nexus` tables (`relkind r,p`); the full effective-privilege result is discarded | `tests/test_privileges.py` `test_every_table_classified`, `test_effective_check_excludes_only_owners` | An unmodelled view/matview/foreign table in `nexus`, or an extra table in `nexus_meta`, is not asserted absent; `_, skipped = privspec.effective_mismatches(...)` drops the mismatch set | Assert catalog relations (all `RELKINDS_ACL`, both schemas) == YAML tables; add an unfiltered migrator-connection `diff(expected_acl, actual_acl)` empty-both-ways test; assert the returned mismatches are empty |
| CQ-2 | Medium | Table/column raw comparison is filtered to the 9 roles + PUBLIC | `tests/test_privileges.py` `test_grant_matches_spec` (`GRANTEES = g2db.ALL_ROLES + (PUBLIC,)`) | A `nexus` table grant to any other grantee (e.g. a `pg_*` role) is in no test case on the migrator connection; caught only incidentally by harness-test full diffs | Same unfiltered full-set diff as CQ-1 |
| CQ-3 | Medium | `m020_stage` guard covers 3 tests; ≥6 more run the real `migrate()` on (copies of) the real `migrations/` and would commit at the wrong stage | `tests/test_migrations.py`: `test_applied_migration_missing_rejected`, `test_failed_migration_leaves_no_trace` (×2), `test_failed_owner_transfer_leaves_no_trace` (×2), `test_pgoptions_session_state_cannot_split_a_migration`, `test_migrate_rerun_is_noop`, final `apply.migrate()` in `test_advisory_lock_serialises_runs` | On a freshly bootstrapped cluster (empty ledger), the copy without 010 has 020 as sole pending file; B0 already created `nexus`, so 020 commits; afterwards every real migrate fails "010_schema: out of order" and only a container rebuild recovers | Apply `m020_stage` (or "every real file already in the ledger") to every test that calls `migrate()` on the real directory or a copy of it |
| L-3 (= CQ-4, SR-3 part) | Low — **confirmed real** | Static owner-transfer rule matches `OWNER TO` only at statement end | `scripts/apply.py:304` `_OWNER_TO = r"\bOWNER TO (\S+)$"` | Accepted without DB: `ALTER TABLE nexus.tasks OWNER TO nexus_app, ADD COLUMN zz int;`, `... OWNER TO nexus_mail_prepare_owner, ALTER COLUMN id SET NOT NULL;`, `... OWNER TO nexus_app, ENABLE ROW LEVEL SECURITY;`. Not exploitable today: PostgreSQL needs migrator SET ROLE to the target (42501 for login roles) and target `CREATE` on `nexus` (only inside a bracket, where only full `ALTER FUNCTION/TYPE nexus.…` matches are allowed); `test_ownership_matches_spec` detects after commit | `finditer` on `\bOWNER\s+TO\s+(\S+)` anywhere; fail closed on any `OWNER TO` other than the allowed forms; add both cases to `test_owner_transfer_bracket_rejected`; fold ownership drift into the SEC-L4 gate |
| L-6 | Low — **confirmed real** | Provisional lookup contract line carries no argument count | `tests/privspec.py:574` | Line is `contract|function|nexus_invitation_lookup|True|EXECUTE=nexus_app|grantable=False`; changing `args` `bytea`→`bytea, text` or `""` leaves the lock unchanged. ADR-005 §2.4 says the function takes only the token hash | Add `nargs=1` (and `bytea` once O-1 is approved) to the contract line; regenerate the lock |
| L-7 | Low (impact Info) — **confirmed real, fails safe** | Unicode case-folding in scanner role/privilege matching | `scripts/apply.py` patterns using `re.I`, `.lower()`/`.upper()` | Accepted: role `nexus_toKen_consume_owner` (Kelvin sign), `GRANT ſELECT`. PostgreSQL downcases ASCII only, so these name a nonexistent role or are a syntax error and the file rolls back | `re.ASCII` on every pattern; reject non-ASCII outside quoted constructs (fail closed) |
| SEC-L4 | Low for Task 2; **mandatory blocker before M060** — confirmed unimplemented | No pre-commit block on a persistent schema `CREATE` | `scripts/apply.py:473-484` (`_migrate`: file → xid check → ledger insert); `tests/owner_transfer.py:14-27` | Scanner accepts `DO $$ BEGIN EXECUTE 'GRANT CREATE ON SCHEMA nexus TO nexus_app'; END $$;` and the `nexus_meta` variant; bracket assertion checks `nexus` only, not `nexus_meta`. Current M010/M020 contain no DO/EXECUTE/CREATE grant (read); live "no non-owner CREATE" re-check blocked by SR-1 (§8.3 recorded it at Step 9) | Implement §13 as written, plus: effective `CREATE` (`has_schema_privilege`) as well as ACL entries; bracket assertion also covers `nexus_meta`; consider running the full oracle diff + ownership check in-transaction before the ledger insert (SR-3) |
| SR-3 | Low | Static scanner accepts several statements the oracle only catches after commit | `scripts/apply.py:299-360` | Accepted (no DB): `GRANT … WITH GRANT OPTION`; `GRANT USAGE ON SCHEMA nexus_meta TO nexus_app`; `GRANT SELECT ON nexus_meta.schema_migrations TO nexus_app`; `ALTER DEFAULT PRIVILEGES … GRANT EXECUTE ON FUNCTIONS TO PUBLIC`; `ALTER TABLE nexus.tasks DISABLE ROW LEVEL SECURITY`; `CREATE TRIGGER` on the ledger. Depends on a trusted migration author; not a privilege escalation | Make the SEC-L4 gate run the full oracle diff (plus ownership) before the ledger insert |
| SR-4 | Low/Info | Plan §4.3 promised an EVIDENCE record of row-type/array-type `typacl`; none exists | plan §4.3; EVIDENCE §8 | `grep typacl EVIDENCE.md` → nothing; likely NULL (PUBLIC USAGE) on 9 row types + arrays; no data access | Record them live (needs DB) or record explicit acceptance |
| SC-2 | Low | YAML header says "COMPLETE FINAL" matrix; prototype scope (9 tables) not stated | `spec/privileges.yaml:1-5` | `audit_events`/`task_activity` and provisional business rows other than `tasks` are absent, legitimately per parent plan §2 | State scope in the YAML header and EVIDENCE §8.5 |
| SC-3 | Low | EVIDENCE §8.5/§8.6 (deviations, interpretations, D8) not written | EVIDENCE | Step 12 not run | Step 12 |
| CQ-5 | Info | At M020 the raw-ACL halves of the 90 grant cases and the function/type ACL tests compare empty sets | `tests/test_privileges.py` | By design (§4.5); the 433 count does not mean 90 meaningful raw grant comparisons | Note only |
| CQ-6 | Info | Oracle does not inspect objects in schema `public` | `test_no_unexpected_schemas`, `actual_acl` | Only superuser/`pg_database_owner` can create there | Optional: assert `public` holds no relations/functions/types |
| CQ-7 | Info | Grant options and `ON ALL TABLES IN SCHEMA` not rejected statically | `check_owner_transfers` | Oracle `grantable` comparison catches after the fact | None required (see SR-3) |
| SC-4 | Info | T-6 lookup columns omit `invitations.token_expires_at` | `spec/privileges.yaml:237-239` | Recorded interpretation consistent with §2.4 | Confirm when O-1 is resolved (Task 7) |
| SC-5 | Info | Some matrix cells (schema `public`, role attributes, memberships) are enforced by Task 1 tests, not the oracle | `tests/test_server_config.py`, `tests/test_roles.py` | — | None |
| SC-6 | Info | `tasks` minimal (no `updated_at`/`version`/`deleted_at`) | `migrations/020_tables.sql` | Matches plan §3.3 / T-8 | None |
| SR-5 | Info | `nexus_app` has no `statement_timeout`/`lock_timeout`; ADR-005 asks 5 s for the API role | `bootstrap/00_cluster.sql:36-37` | Parent plan specified relay and mailer only; availability only | Track for a later task / Phase 2 |
| SR-6 | Info | `invitations.invited_by_user_id` → global `users`, not a same-tenant membership | `migrations/020_tables.sql:247` | Schema allows a non-member inviter; ADR does not require otherwise | Owner design decision: composite FK to `tenant_memberships(tenant_id, user_id)` |
| SR-7 | Info | `nexus_migrator` `rolinherit = true` (per ADR) | B0:15 | A future grant omitting `WITH INHERIT FALSE` would inherit; `test_memberships_exact` catches any new membership | Keep the test; optionally propose NOINHERIT |
| SR-8 | Info | Migrator owns ledger and tables (can disable RLS, edit ledger, add triggers) | §3.4 | Accepted residual, matches ADR | None |

**Confirmed by review (code/SQL reading; live confirmation pending SR-1):**

- All nine roles have the ADR attributes. Owner roles are NOLOGIN NOINHERIT. Memberships are `INHERIT FALSE, SET TRUE, ADMIN FALSE` (C-4 compliant).
- PUBLIC CONNECT/TEMP are revoked on all four databases, and only the four login roles get CONNECT. No role has database CREATE. Settings are scoped `IN DATABASE nexus_g2`. PUBLIC is revoked on schema `public`. Passwords go as SCRAM verifiers only. A non-fresh cluster is refused.
- M010 uses the global default-ACL form. The SET ROLE fallback leaves no gap. M020 grants nothing and has no RLS, triggers, functions or DO blocks. The tenant tables have `tenant_id NOT NULL` and `UNIQUE (tenant_id, id)`, with no cross-tenant FK path. No BYPASSRLS. No login role other than the migrator owns objects. Runtime roles cannot shadow names: no CREATE on `nexus`/`public`, and no TEMP.
- Ledger: apply and record are atomic. Checksums and missing/changed/out-of-order detection work. The advisory lock comes first in every transaction, and the session state is pinned. Errors give a fixed reason and the SQLSTATE only. The migrate algorithm matches §3.5 (code-quality reviewer).
- YAML against ADR-005 §2.8.8.1–§2.8.8.4 and §2.4: 0 grant discrepancies in either direction (spec and security reviewers, independently). Lock value recomputed = file (`8361359c…5eaf`).
- Task 1 interfaces unchanged: `git diff e48e079..3c4332f -- tests/g2db.py tests/conftest.py scripts/gen_env.py compose.yaml` is empty.
- Secrets: `.env` was never committed, and a history grep finds no password or SCRAM strings.
- D8 minors 1–5: **not security-relevant** (security reviewer, one-line reasons: resource use only; code path uses O_EXCL + 0600 + fchmod before writing, only the POSIX test assertion is weak and Windows ACL is verified; no wide-scope fixture opens `admin_conn`; style; logic correct, readability only).
- Advisory-lock limitations §3.5.3 (L-1..L-8, here AL-n) are distinct from L-3/L-6/L-7. AL-3 (DoS by any connecting role) is accepted as availability-only.

**Reviewer artefacts (outside the repo, scratchpad, not committed):** `catalog_probe.py` (read-only, migrator; to run once the DB is back), `scanner_probe.py`, `lock_probe.py` (no DB, in-memory spec mutation), `lock.txt` (recomputed lock material).

**To close Step 10:** (1) the user restores the DB without changing `.env` (if the tmpfs cluster was lost, recreation needs separate approval); (2) fix round for SC-1, CQ-1, CQ-2, CQ-3, without weakening any test or control; (3) scoped re-reviews and a `-W error` full run; (4) the security reviewer completes the live catalog comparison (SR-1). L-3, L-6, L-7, SR-3, SR-4 remain open Lows; SEC-L4 remains the M060 gate (§13).

### 8.8 Step 10 fix round 1 — SC-1, CQ-1, CQ-2, CQ-3 (2026-12-14)

**Scope.** Only the four Medium findings of §8.7 were fixed. No database was used. No Docker or database command was run, and no container was restarted or recreated. M010/M020 (`migrations/`), `.env`, ADR-005 and `scripts/apply.py` are unchanged: `git diff 05baaae -- migrations scripts .env` is empty. No existing assertion was removed or relaxed. The only edited assertions are two provisional-contract lines, which now also require `|since=M070`, and `test_effective_check_excludes_only_owners`, which gained `assert not mism`.

**How tests were run (database-free).** `tools/nodb_guard.py` (commit `b6223ae`) is a pytest plugin. It replaces `psycopg.connect` with a function that raises before opening any socket, and it deselects every item that requests `migrator`, `oracle`, `harness`, `runtime`, `m020_stage` or `_require_ledger`.

```
PYTHONPATH=tools uv run pytest -p nodb_guard -q -W error -p no:cacheprovider
```

| Point | Result |
|---|---|
| Baseline at `05baaae` | 206 passed, 227 deselected (equal to the reviewers' 206 no-database passes) |
| Final, at `ff75b68` | **301 passed, 0 failed, 0 errors, 229 deselected**, under `-W error` |
| Collected | 530 = 433 (Step 9) + 95 new database-free + 2 new database tests |

Per file (database-free): `test_apply_unit` 169, `test_privileges` 97, `test_migration_guard_unit` 25 (new), `test_gen_env` 6, `test_roles` 4.

Every new test was first run RED, failing for the expected reason, before the code that makes it pass was written:

- **SC-1:** 27 of the 29 lock mutations left the digest unchanged, and `grants_before_guards` did not exist.
- **CQ-1/CQ-2:** the new helpers did not exist, and the AST check reported `test_effective_check_excludes_only_owners: mismatches discarded`.
- **CQ-3:** the stub guard raised, and the structural check listed 7 unguarded tests.
- **Hardening:** every negative control failed until its detector existed.

#### Commits

| Commit | Content |
|---|---|
| `b6223ae` | `tools/nodb_guard.py` (database-free runs) |
| `04f1e6a` | SC-1 |
| `49798ff` | CQ-1, CQ-2 |
| `1ba642c` | CQ-3 |
| `ff75b68` | Re-review Lows: hardening of the CQ-1 and CQ-3 structural checks; wording |

#### SC-1: final-spec lock (`tests/privspec.py`, `spec/privileges.final.sha256`)

New lock: `b39056965a052d64053b4c11f2c5d39dffccdbbbaaad0faf4e0599d99cfae7dd` (was `8361359c…5eaf`). Material: 370 lines, 30,900 bytes, LF line ends with a trailing LF, built by `final_lock_material`:

1. **Stage order:** `stages|B0,M010,…,M080`.
2. **ACL entries (239 lines):** `acl|kind|object|column|grantee|privilege|grantable|grantor|since=S`, one per final entry. Entries on provisional (O-1) objects are left out. S is the first stage at which the entry is in force (`entry_stages`), so every grant stage is bound. That covers database, schema, table and column grants, default ACLs and function grants.
3. **Objects (28 lines), whether or not they have grants:**
   - one line per approved database, schema, table, function and type;
   - the owner of each;
   - for tables, scope and the ordered `columns`;
   - for functions, signature and `definer=`;
   - for every object, `since`.
4. **Provisional contracts (2 lines):** these now also carry `since`. Name and arguments are still left out (O-1).
5. **Counts (100 lines):** `count|…`, unchanged.

`grants_before_guards(spec)` lists every table grant block that is in force at or before the stage of the latest `nexus.guard_*` function. It fails closed when there are no guard functions. It returns `[]` on the spec, and the guards are at `M030`.

New tests (`tests/test_privileges.py`):

| Test | Cases | What it checks |
|---|---|---|
| `test_final_lock_covers_objects_and_stages` | 29 | Every §8.7 SC-1 mutation, plus function args/since, type since, database owner/since, schema grant since, owner-role grant since, default-ACL since, column order, table since, provisional since. Each case must change the digest. |
| `test_final_lock_has_one_object_line_per_approved_object` | 1 | One object line per approved object |
| `test_table_grants_follow_guards` | 1 | `grants_before_guards` is empty on the spec; guards at M030 |
| `test_grants_before_guards_detected` | 3 | Grants at the table stage, grants at the guard stage, and one late guard are all flagged |

#### CQ-1 and CQ-2: whole-catalog checks

- **`privspec.object_inventory(conn)`.** Lists everything in `nexus` and `nexus_meta`:
  - every `pg_class` relation of any relkind other than composite types; for indexes, the indexed relation is recorded;
  - every `pg_proc` entry;
  - every `pg_type` entry except table row types and array types;
  - operators, collations, conversions, operator classes and families, the four text-search catalogs, and extended statistics;
  - extensions installed into either schema.
- **`privspec.inventory_mismatches(spec, stage, inventory)`.** Expects exactly the YAML tables, functions and types at the stage. Indexes are allowed only on YAML tables. Anything else is unexpected, including any view, materialized view, foreign table or sequence, and any extra table in `nexus_meta`.
- **`privspec.acl_mismatches(spec, stage, actual)`.** Compares the whole expected state with the whole actual state, with no grantee or object filter.
- **New database tests** (deselected; they need the database):
  - `test_no_unexpected_objects`;
  - `test_full_acl_matches_spec`: an unfiltered `diff`, every grantee including the built-in `pg_*` roles, on the migrator connection.
- **Ineffective assertion fixed.** `test_effective_check_excludes_only_owners` now asserts `not mism` instead of discarding it.
- **New database-free tests:**
  - inventory: clean (1); 16 unexpected kinds or objects; wrong kind or missing (1); stage filtering (1);
  - `test_full_acl_diff_flags_grant_to_any_role` (7): `pg_read_all_data`, `pg_write_all_data`, `pg_maintain`, `pg_monitor`, `pg_database_owner`, `postgres`, and an unlisted role; for each it also shows that the old `GRANTEES` filter misses the grant;
  - missing and any-object diff (1);
  - `test_no_discarded_effective_results` (1), and 8 detector negative controls (after hardening).

#### CQ-3: migration tests cannot move the real sequence (`tests/migration_guard.py`, `tests/test_migrations.py`)

- **The guard logic is now pure:** `before_reason(ledger, files)`, `after_reason(...)`.
- **Before a test runs**, the guard requires all of the following:
  - the ledger is not empty;
  - 010 and 020 are applied;
  - every real file is applied, with its checksum;
  - there is no ledger row without a real file.
- **After the test**, the ledger rows (ID and checksum) and the real files must be exactly as they were before. A probe row such as `900_scs_off`, a removed row, or a changed file fails the test.
- **`m020_stage` now covers all 10 tests that run `migrate()`.** The 7 newly guarded are:
  - `test_migrate_rerun_is_noop`;
  - `test_applied_migration_missing_rejected`;
  - `test_failed_migration_leaves_no_trace` (×2);
  - `test_failed_owner_transfer_leaves_no_trace` (×2);
  - `test_ledger_lock_serialises_runs`;
  - `test_advisory_lock_serialises_runs`;
  - `test_pgoptions_session_state_cannot_split_a_migration`.
- **Structural check (database-free):** `unguarded_migrate_calls` covers every `tests/test_*.py` except the unit modules whose `migrate()` runs on a fake connection. Each of the following is reported:
  - any function or method that references `apply.migrate`, `apply._migrate` or `getattr(apply, …)` without being a test that requests `m020_stage`;
  - any module-level reference;
  - any `from apply import` or aliased `import apply as X`.
- **New tests in `test_migration_guard_unit.py` (25):**
  - guard before-reasons (7) and after-reasons (6);
  - the structural checks (2 modules);
  - 10 negative controls.

#### Independent scoped reviews (fix round 1)

Fresh subagents reviewed the work. None of them wrote the code under review. Each got the original finding and the commit range, not the implementer's reasoning. All were read-only: no repository edit, no database or Docker command, no access to `.env`. Each ran the database-free command and got the same counts.

| Scope | Range | Verdict | Findings |
|---|---|---|---|
| SC-1 (spec) | `05baaae..04f1e6a` | **APPROVED** | No High/Medium/Low. All 13 §8.7 mutations, and about 30 of the reviewer's own, change the digest: role swaps, stage reorder, default-ACL kind/role, grantee swaps, renames, added columns/tables/roles, column→table grant. Unchanged only for set-equivalent changes (column order inside a grant list, a duplicate default-ACL row) and for `version`/`source`. O-1 rules hold. The lock file equals the recomputed digest. Infos: (I-1) `grants_before_guards` checks guard timing, not one guard per table (the lock catches a deleted guard); (I-2) guards are recognised by name prefix; (I-3) docstring wording, **fixed in `ff75b68`**; (I-4) `entry_stages` is O(stages×entries), negligible. |
| CQ-1/CQ-2 (catalog) | `04f1e6a..49798ff` | **APPROVED** (live run still required) | Catalog columns checked against PG 18. At M020, no false positives are expected: PK/unique indexes are on YAML tables, there are no sequences, TOAST is out of scope, and row/array types are excluded. No relevant false negatives. `actual_acl` keeps every grantee, so CQ-2 is closed by the full diff. **Low:** the discarded-result AST check could be bypassed. **Fixed in `ff75b68`.** Infos: operator labels (`format_type` gives `-`, not NULL); a user base type with `CATEGORY 'A'` would be hidden by the array exclusion (exact form: `EXISTS (… typarray = t.oid)`), **open**: it needs the database to verify; rules, triggers and policies are not inventoried; global objects are out of scope; CQ-6 remains optional. |
| CQ-3 (guard) | `49798ff..1ba642c` | **APPROVED** | All 10 `migrate()` tests are guarded. The `test_apply_unit` calls use the `fake` connection. The `test_privileges` probes always roll back. `before_reason` matches `discover` and the `_read_normalised` checksum, and teardown runs after the tests' own cleanup. **Low:** the AST check could be bypassed (aliases, classes, other files). **Fixed in `ff75b68`.** **Low (pre-existing):** a hard kill between commit and cleanup in `test_carried_over_…` would leave `900_scs_off`; the guard then refuses, and real `migrate` needs a manual `DELETE`. Infos: `after_reason` does not check leftover `nexus.zz_*` objects (covered by `_state`, `_exists` and the inventory test); a directory named `*.sql` fails with an error instead of a reason. |
| Hardening | `ff75b68` | **APPROVED** | Every earlier bypass is now caught (checked by running the code); no false positives on the real files; no assertion weakened; the `test_apply_unit` exemption holds today (all 15 migrate tests use `fake`). **Low (open):** the CQ-3 check still misses a rebind (`ap = apply`), `importlib`/`__dict__`/`vars` lookups and a `subprocess` run of `scripts/apply.py`. **Low (open):** the `test_apply_unit.py` exemption is file-wide and not enforced per test. Info: the CQ-1 check matches names, not meaning (`assert m is not None` passes). Info: a section comment was lost, **restored in the EVIDENCE commit**. |

#### Status after fix round 1

- **SC-1, CQ-1, CQ-2, CQ-3 (Medium):** fixed and independently approved, in database-free scope. CQ-1 and CQ-2 also need the two new database tests (`test_no_unexpected_objects`, `test_full_acl_matches_spec`) and `test_effective_check_excludes_only_owners` to pass live. The CQ-1/CQ-2 reviewer also asks for a planted view in `nexus`, a planted table in `nexus_meta` and a `pg_read_all_data` grant, each to be shown failing.
- **Still blocking Step 10:**
  - **SR-1:** the database at `127.0.0.1:55432` is unreachable. The full `-W error` suite (530 tests) and the security reviewer's live catalog comparison have not run. Restoring the database needs the user; recreating the cluster needs separate approval.
- **Open Lows, unchanged by this round:** L-3, L-6, L-7, SR-3, SR-4. SEC-L4 remains the M060 gate (§13).
- **Open from this round:**
  - Low: the hard-kill leftover row, pre-existing;
  - Low: the CQ-3 structural check is still bypassable by a rebind, a dynamic import or a subprocess run; the guard fixture itself is unaffected;
  - Low: the `test_apply_unit.py` exemption is file-wide and not enforced per test;
  - Infos above, none blocking.
- ADR-005 is unchanged and still **Proposed**.

### 8.9 Step 10 fix round 2 — test-harness Lows (2026-12-14)

**Scope.** This round covers the three test-harness Lows that the fix round 1 reviews raised (§8.8 "Open from this round"). Only `tests/` changed. No database was used. No Docker or database command was run, and no container was restarted or recreated. `git diff 38f6251 -- scripts migrations spec bootstrap .env` is empty, so M010/M020, ADR-005 and `scripts/apply.py` are unchanged. No existing assertion was removed or relaxed.

| Point | Result (`PYTHONPATH=tools uv run pytest -p nodb_guard -q -W error -p no:cacheprovider`) |
|---|---|
| Baseline at `38f6251` | 301 passed, 229 deselected |
| After `5a7a59d` | 333 passed, 229 deselected |
| Final, at `c2b19f4` | **340 passed, 0 failed, 229 deselected**; 569 collected (530 + 39 new database-free) |

#### Commits

| Commit | Content |
|---|---|
| `5a7a59d` | Probe-residue cleanup; structural-check hardening; per-test `fake` rule |
| `c2b19f4` | Review Lows: more escape forms; allow-list pinned to statements; docstring |

#### Assessment of the three findings

| Finding (§8.8) | Assessment | Action |
|---|---|---|
| H-1: hard-kill residue of `900_scs_off` | **Real, highest priority.** A kill between the probe's commit and its `finally` cleanup wedges the stage. Every guarded test then refuses (`ledger rows without a real file`), and real `migrate` refuses (`applied migration missing`) until someone runs a manual `DELETE`. | Fixed (below) |
| H-2: structural check bypassable (rebind, `importlib`, `__dict__`/`vars`, subprocess) | Real, Low. The AST check is defence in depth against a *forgotten* guard, and the runtime `m020_stage` guard is unaffected. The fix is cheap and has no false positives on the real files, so it is justified. | Fixed |
| H-3: `test_apply_unit.py` exemption is file-wide | Real, Low. Today all its migrate tests use `fake`, but nothing enforced that, and requesting `fake` without calling `fake(...)` would have reached the real `migrator_conn`. This was proved RED: the call reached `psycopg.connect`, and only `nodb_guard` stopped it. | Fixed: per-test rule plus a runtime refusal |

#### H-1: safe residue cleanup (`tests/migration_guard.py`, `tests/test_migrations.py`)

- **What may be removed.** `MG.PROBES` registers each probe's ID and text; today it holds only `900_scs_off`. `stale_probe_ids(ledger, files)` returns a row only if all of the following hold:
  - the ID is a registered probe;
  - no real migration file has that ID;
  - the stored checksum equals the probe text's checksum (`probe_checksum`, the same formula as `apply.file_checksum`; this is tested, CRLF included).

  Any other unknown row is kept, so `before_reason` still refuses.
- **How it is removed.** `remove_stale_probes(conn, files, apply._take_lock)` runs in one transaction:
  1. It takes the migrate advisory lock first.
  2. It reads the ledger.
  3. It runs `DELETE … WHERE migration_id = %s AND checksum = %s AND applied_by = 'nexus_migrator'`, which must remove exactly one row per stale ID.
  4. It commits.

  On any error, including a lock timeout or an unexpected rowcount, it rolls back and re-raises, so it fails closed with nothing removed.
- **Complete restore.** A probe may contain only `SET` statements (`test_probes_have_no_persistent_effect`), so deleting its ledger row restores the database exactly.
- **Where it runs.**
  - The autouse `_require_ledger` runs it before every `test_migrations.py` test.
  - `m020_stage` now requests `_require_ledger` explicitly, so its "before" baseline is taken after the cleanup.
  - `_cleanup_exploit` uses the same helper. The unconditional ID-only `DELETE` is gone.
  - The probe file is written from `MG.PROBES`.
- **Residual (by design).** `scripts/apply.py` knows nothing about test probes. After a hard kill, real `migrate` refuses until any `test_migrations.py` test runs once, or until someone runs a manual `DELETE FROM nexus_meta.schema_migrations WHERE migration_id = '900_scs_off' AND checksum = <probe checksum>`.

#### H-2 and H-3: structural check (`tests/test_migration_guard_unit.py`, `tests/test_apply_unit.py`)

- **What `_escapes` reports.**
  - `apply` used as a value (`ap = apply`, `vars(apply)`, passed on), or any dunder attribute of it;
  - dynamic loaders (`__import__`, `import_module`, `runpy.*`, `spec_from_file_location`, `SourceFileLoader`, `reload`, …), unless the target is a constant clearly not `apply`;
  - `sys.modules`; `exec`, `eval`, `compile`, `globals` and `locals`;
  - any non-docstring string that can name the module or script: `'apply'` (as in `-m apply`), a string ending in `/apply` or `\apply`, or a string containing `apply.py`.

  Every escape is reported against its enclosing function, or `<module>`.
- **Allow-list.** `ALLOWED_ESCAPES` pins exact `(function, statement)` pairs: the two statements in `_without_rule8` that build the rule-8 mutant. Any other statement is reported, even inside that function.
- **Per-test rule instead of a file exemption.** In `test_apply_unit.py`, every function that reaches migrate must be a test that requests `fake`. From setup on, `fake` replaces `migrator_conn` with a function that refuses, until `fake(...)` installs the fake connection.
- **Checker module.** Only the checker module itself (`SELF`) is skipped, because it holds the negative-control sources. `test_checker_module_never_migrates` checks it for migrate references and aliased imports.

**New database-free tests (39).**

| Area | Count | Tests |
|---|---|---|
| Probe residue | 17 | `stale_probe_ids` (7 cases); cleanup restores the guard but nothing else; 6 fake-connection tests (lock before read and deletion by ID+checksum, nothing to delete, unexpected rowcount, another applier, lock failure, migrate lock key); probe checksum equals `apply.file_checksum`; probes are SET-only; fixture wiring (AST) |
| Escape negative controls | 17 | `rebind`, `vars`, `dunder-dict`, `import-module`, `dunder-import-dynamic`, `runpy`, `subprocess`, `path-to-script`, `module-rebind`, `vars-in-helper`, `sys-modules`, `globals`, `exec`, `dash-m`, `concat-path`; clean cases `clean-docstring-and-import`, `clean-message-text` |
| Per-test `fake` rule and allow-list | 5 | `fake` requested by every migrate test (structural); its negative control; `fake` refuses until installed (runtime, in `test_apply_unit.py`); checker module never migrates; allow-list pinned to statements |

**RED checks.** Each was run with the change reverted, using a scratchpad backup; the repository was restored and verified with `cmp`.

| Reverted | Result |
|---|---|
| (1) `test_migrations.py` | `test_migration_tests_use_the_safe_probe_cleanup` fails |
| (2) The `fake` refusal | The migrate call reached `psycopg.connect` and was blocked by `nodb_guard`, so the test fails |
| (3) `fake` removed from one `test_apply_unit` migrate test | Both structural tests fail |
| (4) The checker from `38f6251` | 10 of the new escape controls fail |

#### Independent review (fix round 2)

A fresh subagent, which did not write the code, reviewed the work read-only. It used no database, Docker or `.env`, and ran only the database-free command, getting the same counts.

| Range | Verdict | Findings |
|---|---|---|
| `38f6251..5a7a59d` | **APPROVED** | Cleanup cannot delete a non-residue row; it holds the advisory lock, so a concurrent migrate cannot interleave; it fails closed. Fixture order is correct and no control was weakened. **Low:** more bypasses (`sys.modules`, `globals()`, `exec`/`eval`, `-m apply`, concatenated paths), **fixed in `c2b19f4`**. **Low:** the allow-list matched by function name, **fixed in `c2b19f4`**. **Infos (open):** the checker module is skipped for escapes; no live database test seeds a residue row; real migrate is healed only by a test run (now documented); concurrent pytest sessions on the shared database are unsupported; the loader rule is conservative (possible false positives, none today). |
| `5a7a59d..c2b19f4` | **APPROVED** | Lows 1 and 2 closed; no false positives on the real files (`'nothing to apply'` is not flagged); no control weakened; the pinned-statement test fails on the `5a7a59d` name-only matching. **Infos (open, accepted):** remaining forms that need deliberate obfuscation: `getattr(sys, 'modules')`, `builtins.exec`, a shell string `python -m apply`, `-m scripts.apply`, split literals (`'app' + 'ly.py'`). The two pinned `_without_rule8` statements expose apply's namespace through `ns`, so a later `ns['migrate']()` in that function is not flagged. All of these need a deliberate edit that code review would see; the runtime `m020_stage` guard and `fake` refusal are unaffected. |

#### Open Lows L-3, L-6, L-7, SR-3, SR-4: exact descriptions and impact

These are unchanged in this round. Each needs either a change to `scripts/apply.py` or `spec/` (and therefore a lock regeneration), or the database. Text is from §8.7.

| ID | Description | Impact |
|---|---|---|
| **L-3** (= CQ-4, part of SR-3) | The static owner-transfer rule matches `OWNER TO` only at the end of a statement: `scripts/apply.py:304` `_OWNER_TO = r"\bOWNER TO (\S+)$"`. The scanner accepts, without a database: `ALTER TABLE nexus.tasks OWNER TO nexus_app, ADD COLUMN zz int;`, `… OWNER TO nexus_mail_prepare_owner, ALTER COLUMN id SET NOT NULL;` and `… OWNER TO nexus_app, ENABLE ROW LEVEL SECURITY;`. | **Low, not exploitable today.** PostgreSQL requires the migrator to `SET ROLE` to the target (42501 for login roles), and the target needs `CREATE` on `nexus`, which it has only inside a bracket where only full `ALTER FUNCTION/TYPE nexus.…` matches are allowed. `test_ownership_matches_spec` detects drift only after commit. Remediation: `finditer` on `\bOWNER\s+TO\s+(\S+)` anywhere; fail closed on any other `OWNER TO`; add both cases to `test_owner_transfer_bracket_rejected`; fold ownership drift into the SEC-L4 gate. Needs an `apply.py` change. |
| **L-6** | The provisional lookup contract line carries no argument count (`tests/privspec.py:574`). The line is `contract\|function\|nexus_invitation_lookup\|True\|EXECUTE=nexus_app\|grantable=False` (it now also carries `since=M070`, §8.8). Changing `args` from `bytea` to `bytea, text`, or to `""`, leaves the lock unchanged, but ADR-005 §2.4 says the function takes only the token hash. | **Low.** A change to the provisional function's signature would not be caught by the final-spec lock until O-1 is approved. Remediation: add `nargs=1` (and `bytea` once O-1 is approved) to the contract line and regenerate `spec/privileges.final.sha256`. |
| **L-7** | Unicode case-folding in scanner role and privilege matching (`scripts/apply.py`: patterns use `re.I` and `.lower()`/`.upper()`). The scanner accepts the role `nexus_toKen_consume_owner` (with a Kelvin sign) and `GRANT ſELECT`. | **Low, impact Info, fails safe.** PostgreSQL downcases ASCII only, so these name a nonexistent role or are a syntax error, and the file rolls back. Remediation: `re.ASCII` on every pattern, and reject non-ASCII outside quoted constructs (fail closed). Needs an `apply.py` change. |
| **SR-3** | The static scanner accepts several statements that the oracle catches only after commit (`scripts/apply.py:299-360`): `GRANT … WITH GRANT OPTION`; `GRANT USAGE ON SCHEMA nexus_meta TO nexus_app`; `GRANT SELECT ON nexus_meta.schema_migrations TO nexus_app`; `ALTER DEFAULT PRIVILEGES … GRANT EXECUTE ON FUNCTIONS TO PUBLIC`; `ALTER TABLE nexus.tasks DISABLE ROW LEVEL SECURITY`; `CREATE TRIGGER` on the ledger. | **Low.** This relies on a trusted migration author and is not a privilege escalation. A bad migration would be committed and then flagged by the oracle tests, not blocked before commit. Remediation: make the SEC-L4 gate run the full oracle diff, plus ownership, in-transaction before the ledger insert. |
| **SR-4** | Plan §4.3 promised an EVIDENCE record of row-type and array-type `typacl`, but none exists (`grep typacl EVIDENCE.md` finds nothing). | **Low/Info.** The ACLs are likely NULL (PUBLIC USAGE) on the 9 row types and their arrays. That gives no data access. Remediation: record them live (needs the database), or record an explicit acceptance. |

#### Status after fix round 2

- **The three test-harness Lows from fix round 1 are fixed** and independently **APPROVED**, in both review rounds. The bypass residuals above are accepted as Info: the check is a lint against a forgotten guard, not a security boundary.
- **Still blocking Step 10:** SR-1. The database at `127.0.0.1:55432` is unreachable, so the full `-W error` suite (now 569 tests) and the live catalog comparison have not run. The new code paths that touch the database (`_require_ledger` cleanup, `_cleanup_exploit`) are covered by fakes and structural tests only; they need one live run.
- **Open Lows:** L-3, L-6, L-7, SR-3, SR-4 (above). SEC-L4 remains the M060 gate (§13).
- ADR-005 is unchanged and still **Proposed**.

### 8.10 Step 10: live catalog review at stage M020 (SR-1) — 2026-12-14

**Status: Step 10 remains open.** This section records the live catalog comparison that SR-1 required (§8.7). It **validates stage M020 only**: the database as built by B0, M010 and M020. It says nothing about M030–M080, whose functions, types, triggers, RLS and grants do not exist yet and must be compared live again when each is applied. ADR-005 is unchanged and still **Proposed**. No earlier section was edited.

**Database state before the review.**
- The user rebuilt the disposable container: the pinned image, a 512 MiB tmpfs, at `127.0.0.1:55432`. `.env` was not changed.
- Bootstrap: `uv run python scripts/apply.py bootstrap` printed `bootstrap applied` (exit 0).
- Migrations: `uv run python scripts/apply.py migrate` printed `applied 010_schema` and then `applied 020_tables` (exit 0).
- Post-apply check (read-only): the ledger holds exactly `010_schema` and `020_tables`, both `applied_by = nexus_migrator`, and both checksums equal `apply.file_checksum` of the files. `nexus` holds exactly the 9 YAML tables.
- The full suite was then reported by the user as **569 passed**. The tests are not taken here as proof of the live catalog; the comparison below was made directly.

**Reviewer and independence.** The review was run by the Claude session that implemented the fix-round-2 test-harness changes (§8.9). That session did not write B0, M010, M020, `scripts/apply.py`, `tests/privspec.py` or `spec/privileges.yaml`. It is therefore independent of the reviewed SQL and of the oracle code, but it is **not** the fresh, no-implementer-reasoning D2b reviewer that plan §7 specifies. Whether this satisfies §7 for SR-1, or a fresh D2b reviewer must repeat the comparison, is for the project owner to decide.

**Method.**
- **Connection:** `nexus_migrator`, with the session forced read-only (`transaction_read_only = on`); every query ended in a rollback. No object, grant, role or row was changed, and no password, `.env` value or connection string was printed.
- **Independence from the oracle:** the queries were written for this review and do not use `tests/privspec.py`. They compare the raw catalog with `spec/privileges.yaml`, filtered to stage M020.
- **Catalogs read:** `pg_namespace`, `pg_class`, `pg_attribute` (column ACLs), `pg_proc`, `pg_type`, `pg_operator`, `pg_collation`, `pg_conversion`, `pg_opclass`, `pg_opfamily`, the four `pg_ts_*` catalogs, `pg_statistic_ext`, `pg_extension`, `pg_trigger`, `pg_policies`, `pg_rules`, `pg_event_trigger`, `pg_publication`, `pg_foreign_data_wrapper`, `pg_foreign_server`, `pg_user_mappings`, `pg_largeobject_metadata`, `pg_language`, `pg_parameter_acl`, `pg_tablespace`, `pg_database`, `pg_default_acl`, `pg_roles`, `pg_auth_members` and `pg_db_role_setting`.
- **Effective privileges:** for all 27 grantees (every role, including each built-in `pg_*` role, and PUBLIC):
  - `has_table_privilege` (SELECT, INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER, MAINTAIN) and `has_any_column_privilege` on every table;
  - `has_schema_privilege` (USAGE, CREATE) on `nexus`, `nexus_meta` and `public`;
  - `has_database_privilege` (CONNECT, CREATE, TEMPORARY) on all four databases.
- **Artefacts:** `live_catalog_review.py` and its output `live_catalog.json`, kept in the session scratchpad and not committed.

**Environment.** PostgreSQL 18.7 (`Debian 18.7-1.pgdg13+5`, x86_64). `current_user` and `session_user` were `nexus_migrator`, in database `nexus_g2`. Ledger: `010_schema` and `020_tables`, both applied by `nexus_migrator`.

#### Results

| # | Area | Result | Evidence |
|---|---|---|---|
| 1 | Object inventory, `nexus` and `nexus_meta` | **PASS** | See "Inventory" below. |
| 2 | Ownership and SECURITY DEFINER | **PASS** | All 10 tables and 25 indexes are owned by `nexus_migrator`. `nexus` and `nexus_meta` are owned by `nexus_migrator`, `public` by `pg_database_owner`, and all four databases by `postgres`. No functions exist, so there are no SECURITY DEFINER functions; the spec expects none before M030/M060. No login role other than the migrator owns an object. |
| 3 | Complete ACLs, all roles including `pg_*` and PUBLIC | **PASS** | See "ACLs" below. |
| 4 | Database and schema privileges | **PASS** | See the table below. |
| 5 | Default privileges | **PASS** | Exactly 12 `pg_default_acl` rows, all global (`defaclnamespace = 0`). The six spec roles (`nexus_migrator` and the five owner roles) each have `f` and `T`, and each ACL is owner-only (`role=X/role` or `role=U/role`), so PUBLIC is revoked. There is no other row. |
| 6 | Unexpected objects, grants or privilege differences | **PASS** | No difference from the spec in either direction: nothing unexpected, nothing missing. Three Info notes follow. |

**Inventory (area 1).**
- `nexus` holds exactly the 9 YAML tables: `auth_tokens`, `invitations`, `outbox_events`, `sessions`, `tasks`, `tenant_memberships`, `tenants`, `user_credentials` and `users`. `nexus_meta` holds only `schema_migrations`.
- There are 25 indexes, all on those 10 tables.
- None of the following exist: views, materialized views, sequences, foreign tables, functions, procedures, standalone types, operators, collations, conversions, operator classes or families, text-search objects, extended statistics, policies, rules, event triggers, publications, foreign-data wrappers, foreign servers, user mappings or large objects.
- The only extension is `plpgsql`, in `pg_catalog`. Schema `public` holds no objects. The only non-system schemas are `nexus`, `nexus_meta` and `public`.
- Triggers: only the 32 internal foreign-key triggers (`RI_ConstraintTrigger_*`, `tgisinternal = true`). There are no user triggers, including on the ledger.
- No user base type hides behind the array-type exclusion. This was checked with `EXISTS (… typarray = t.oid)`, which closes the CQ-1/CQ-2 reviewer's open Info in §8.8.

**ACLs (area 3).**
- `relacl` is NULL on all 10 tables, which means owner only, and no column ACL exists in either schema. This matches the spec at M020: the first table grants come at M050.
- No ACL anywhere carries a grant option.
- **PUBLIC:** no effective privilege on any table, schema or database.
- **The 8 non-migrator `nexus_*` roles:** only the USAGE on `nexus` and the CONNECT on `nexus_g2` that the spec lists. None has a table privilege, schema CREATE, database CREATE or TEMPORARY.
- **`nexus_migrator`:** owner rights on its own objects, USAGE and CREATE on `nexus` and `nexus_meta`, and only CONNECT on `nexus_g2`.
- **Built-in roles:** `pg_read_all_data`, `pg_write_all_data` and `pg_maintain` report SELECT, INSERT/UPDATE/DELETE and MAINTAIN on every table. These come from the roles' built-in definitions, not from ACL entries, and **no role is a member of any of them**. The only `pg_*` memberships are PostgreSQL's built-in `pg_monitor` sub-roles.
- **Role memberships:** exactly 5, `nexus_migrator` in each owner role, each `INHERIT FALSE, SET TRUE, ADMIN FALSE`, granted by `postgres`.
- **Role attributes:** the owner roles are NOLOGIN NOINHERIT. No `nexus_*` role is superuser or has CREATEROLE, CREATEDB, REPLICATION or BYPASSRLS.

**Databases and schemas (area 4).**

| Object | Actual ACL | Spec |
|---|---|---|
| `nexus_g2` | `{postgres=CTc/postgres, nexus_app=c/postgres, nexus_outbox_relay=c/postgres, nexus_mailer=c/postgres, nexus_migrator=c/postgres}` | CONNECT for the 4 login roles; no PUBLIC. Match. |
| `postgres`, `template0`, `template1` | `{postgres=CTc/postgres}` | No PUBLIC CONNECT or TEMPORARY. Match. |
| `nexus` | `nexus_migrator=UC`, plus `=U` for `nexus_app`, `nexus_outbox_relay`, `nexus_mailer`, `nexus_invitation_lookup` and the four other owner roles; grantor `nexus_migrator` | USAGE for 8 roles since M010; no non-owner CREATE. Match. |
| `nexus_meta` | `{nexus_migrator=UC/nexus_migrator}` | No grants. Match. |
| `public` | `{pg_database_owner=UC/pg_database_owner}` | PUBLIC revoked. Match. |

#### Info notes (not spec differences)

1. **SR-4, observed and awaiting explicit acceptance.** All 20 table row types and their array types (10 tables) have `typacl` NULL, which means the default PUBLIC USAGE. Type USAGE gives no access to table data, which stays governed by the table ACLs above. This is the verbatim record that plan §4.3 requires. **SR-4 stays open until the project owner explicitly accepts this state** or requires a change.
2. **Languages.** `plpgsql` and `sql` have `lanacl` NULL, which means the default PUBLIC USAGE (`internal` and `c` are untrusted and have no PUBLIC USAGE). This is not exploitable at M020, because no non-owner role has CREATE on any schema.
3. **RLS is disabled** (`relrowsecurity` and `relforcerowsecurity` false) on all 10 tables, and there are no policies. This matches the M020 design: M020 adds no RLS (§8.7), and the YAML does not stage RLS. RLS must be checked live when the migration that enables it is applied. Separately, **SR-5 (Info) is unchanged**: `nexus_app` has no `statement_timeout` or `lock_timeout`, and only `nexus_outbox_relay` and `nexus_mailer` have role-level `lock_timeout = 2s` and `statement_timeout = 10s`.

#### Not covered by this review

- Objects and grants for stages M030–M080. They do not exist yet.
- Settings of the `postgres` maintenance database, beyond its ACL.
- The scanner and lock-material findings. They are not catalog findings, and this review does not change them.

#### Status after this review

- **SR-1:** the live catalog comparison for **stage M020** has been made, with all six areas PASS (see "Reviewer and independence" for the §7 caveat).
- **Still open:**
  - **SR-3 (Low):** the static scanner accepts statements that the oracle catches only after commit.
  - **L-3 (Low):** `OWNER TO` is matched only at statement end.
  - **L-6 (Low):** the provisional lookup contract line carries no argument count.
  - **L-7 (Low, fails safe):** Unicode case-folding in the scanner.
  - **SR-4 (Low/Info):** observed above; awaiting explicit acceptance.
  - **SEC-L4:** remains unimplemented; it is the mandatory gate before any M060 file (plan §13).
- **Step 10 is not complete.** Nothing in this section closes it, and the Task 2 plan's Step 10 checkbox (plan §11) is unchanged.
- ADR-005 is unchanged and still **Proposed**.

### 8.11 Step 10: D2b-1 fix and independent re-reviews (2026-12-14)

**Status: Step 10 remains open.** This section records the fix for D2b-1 and the two independent re-reviews of it. It is documentation only. No earlier section was edited, ADR-005 is unchanged and still **Proposed**, and the changes below are **uncommitted**.

**The finding.** A fresh D2b security review at stage M020 raised **D2b-1 (Medium): plaintext passwords in pytest tracebacks.** The `tests/g2db.py` connect helpers pass `password=` to `psycopg.connect`, and `pyproject.toml` set no `--tb`. When a connection fails, pytest's default traceback prints psycopg's `conninfo` argument, which contains the password. That includes the `nexus_migrator` password and, from harness tests, the postgres superuser password. No leak was found in EVIDENCE.md or the git history.

**The fix (Option A, the `addopts` route alone).** `tests/g2db.py` is a Task 1 file and was not modified.
- `pyproject.toml`: `addopts = ["--tb=short"]` under `[tool.pytest.ini_options]`.
- `tests/test_tb_password_leak.py` (new), database-free, three tests:
  - `test_project_sets_short_tracebacks`: `--tb=short` is in the pyproject addopts.
  - `test_effective_traceback_options`: the options in effect for the run have `tbstyle == "short"`, `showlocals is False` and `fulltrace is False`.
  - `test_failed_connection_report_hides_password`: an inner pytest run in a subprocess drives the real `g2db.runtime_conn` and the real `psycopg.connect`. Only `load_env` (which returns a random dummy secret, passed in only through an environment variable) and `psycopg.generators.connect_start` (which raises before any socket opens) are replaced. Two positive controls, `--tb=auto` and `--tb=long`, must show the secret. The run with only the project's addopts must not show it, in the terminal output or in the JUnit XML.

**First independent re-review.** A fresh Opus reviewer, given only the finding, the diff and the test results, returned **PASS** with no Medium or High concern. It raised R-1 (Low, residual risk), R-2 (Info) and R-3 (Info). In response, the docstring was corrected to describe both positive controls, and `test_effective_traceback_options` was added for R-2. That reviewer reported running two read-only git commands against its instructions; they changed nothing.

#### Narrow re-review of the regression test changes

A second fresh Opus reviewer re-reviewed `tests/test_tb_password_leak.py` against R-1, R-2 and R-3 and the latest database-free results.

**Verdict: D2b-1 test re-review PASS.** No new High or Medium issue. The reviewer states that what remains is residual risk, not a defect in the fix.

| # | Area | Result | Evidence |
|---|---|---|---|
| 1 | The docstring describes both positive controls | **PASS** | The docstring matches the loop over `("auto", "long")` and the run with no extra options. `psycopg/connection.py:159` looks up `generators.connect_start` through the module attribute, and `g2db.password_for` calls the module-level `load_env()` (`tests/g2db.py:30-41`), so both patches take effect. Line 67 strips `PYTEST_*` from the inner environment and lines 64-65 build the inner `pytest.ini` from the pyproject addopts only, as the docstring says. Nothing in it is wrong. |
| 2 | The effective-option assertions catch `--tb` overrides, `-l` and `--full-trace` | **PASS** | Option dests and defaults match pytest 9.2.0 (`_pytest/terminal.py`: `tbstyle` default `"auto"`; `showlocals` and `fulltrace` store_true, default `False`). Each of these failed the test with the expected message: CLI `--tb=long`, `--tb=auto`, `--tb=line`, `--tb=no`, `--tb=native`, `-l`, `--full-trace`; `-o addopts=`; `-o addopts=--tb=long`; `PYTEST_ADDOPTS` set to `--tb=long`, `-l`, `--full-trace` or `--tb=native`; `-c` with an ini that has no addopts. A probe with a dummy secret showed that the short and native styles leak only when `-l` or `--full-trace` is added, and the test checks both. |
| 3 | No false positives in normal project runs | **PASS** | Passed when run from the project dir and from `tests/` (with and without `-p nodb_guard`), from the nexus root with a path, with a node id, with `-v -k effective` and with `-x -vv`. pytest never rewrites `config.option.tbstyle`, xdist is not installed, and no project code touches these options. |
| 4 | The test fails when the protection is overridden | **PASS, with limits** | On scratch copies: a `tests/pytest.ini` with `addopts=--tb=long` fails ('long'); a `tests/pytest.ini` with no addopts fails ('auto'); a conftest whose `pytest_configure` sets `tbstyle="long"` fails. The limits are listed under "What the protection does and does not do" below. |
| 5 | No new High or Medium security issue | **PASS** | The new test only reads options and has no side effects. Its failure messages print the option namespace, which holds no secrets. The inner probe uses a dummy secret and opens no socket. |

**Database-free result:** `PYTHONPATH=tools uv run pytest -p nodb_guard -q -W error -p no:cacheprovider` gave **343 passed, 229 deselected**. The reviewer reproduced this count with the venv interpreter called directly (same options).

#### What the protection does and does not do

- The **prevention** is the pyproject `addopts = ["--tb=short"]`. It applies to every run unless someone overrides it. Any later option overrides it and brings the leak back: `-l`, `--full-trace`, `--tb=long` or `--tb=auto`, `PYTEST_ADDOPTS`, `-o addopts=`, or a `tests/pytest.ini` that takes precedence.
- `test_effective_traceback_options` **detects** such an override; it **cannot prevent** exposure. It runs as an ordinary test (item 342 of 343 in a full run), and:
  - **If an earlier test fails before the assertion executes, the password may already be in the output.** For example, in a database run with `PYTEST_ADDOPTS="-l -x"`, the first failing database test prints the password and the run stops before the check runs.
  - It does not run at all when it is not selected: with `-k`, `--deselect`, `--ignore`, node ids, or single files of other tests.
  - A conftest that changes the options after the check has run would not be caught. The reviewer rates this as contrived.
- **Password exposure is therefore still possible** when a run overrides the traceback options and a database connection fails.

#### Findings after the narrow re-review

| ID | Severity | Status | Finding | Remediation (as given by the reviewer) |
|---|---|---|---|---|
| R-1 | Low | **Open**, partly mitigated | Any later option switches off the traceback protection (see above). The new test flags this, but only after the fact. | A sanitising wrapper in the g2db connect helpers (catch `psycopg.Error`, re-raise role and SQLSTATE `from None`); this needs a ruling, because `g2db.py` is a Task 1 file. Otherwise, a documented note: never use `-l`, `--full-trace` or `--tb=long` against the database. |
| N-1 | Low | **Open** | The effective-options check detects but does not prevent, and runs only when selected. `-k`, `--deselect`, node ids, other single files and `-x` stops skip it. | Move the same three assertions into a session-start hook (`pytest_configure` or `pytest_sessionstart` in `tests/conftest.py` or a plugin) that raises `pytest.UsageError`, so the check runs first in every run. This needs a ruling if `conftest.py` is frozen. |
| R-2 | Info | **Closed** | The regression test checked the config file, not the options in effect. Closed by `test_effective_traceback_options`; every override in area 2 now fails. | – |
| R-3 | Info | **Open**, unchanged | `test_project_sets_short_tracebacks` matches the literal token `"--tb=short"`, so `--tb short` would fail falsely. It cannot cause a leak. | None needed. |
| N-2 | Info | **Open** | `tbstyle == "short"` also rejects native, line and no, which do not leak without `-l` or `--full-trace`. A false failure only; it fails closed. | Optional: accept `{"short", "line", "no", "native"}`. Keeping it strict is also fine. |
| N-3 | Info | **Open** | If a future g2db refactor bypassed the patched `load_env`, a real password could appear in the positive-control output, which is printed when that assertion fails. The patch takes effect today. The reviewer did not test whether default verbosity truncates that output. Not introduced by this change. | Optional: in the inner test, assert that the patched value was used, or remove the secret from the outer assertion messages. |

#### Reviewer scope and compliance

- **Given:** `tests/test_tb_password_leak.py`, the `addopts` line in `pyproject.toml`, findings R-1 to R-3 word for word, and the latest database-free results. It was told not to trust the implementer's comments or docstrings.
- **Confirmed by the reviewer:**
  - It modified no project file and created no files in the project. Scratch work was kept in a separate scratchpad directory, and it ran with `PYTHONDONTWRITEBYTECODE=1`.
  - It ran no git commands.
  - It ran no database tests and connected to no database: every run used `-p nodb_guard` or only `tests/test_tb_password_leak.py`.
  - It did not open, read, grep or copy `.env` or any secrets file, used dummy secrets only, and printed none.
  - It reported breaking no rules.

#### Status after this section

- **D2b-1:** fixed with Option A and **PASS** after the independent re-reviews. It remains subject to the open Lows R-1 and N-1.
- **Still open from earlier sections:** SR-3, L-3, L-6, L-7, SR-4 and the SEC-L4 gate before M060 (§8.10).
- **Step 10 is not complete.** Nothing in this section closes it, and the Task 2 plan's Step 10 checkbox (plan §11) is unchanged.
- ADR-005 is unchanged and still **Proposed**.

### 8.12 Correction to §8.10: the 569-passed run and the lock-timing tests (2026-12-14)

**Status: Step 10 remains open.** This section is an append-only correction and supplement to §8.10. §8.10 is not edited and its record stands as written. ADR-005 is unchanged and still **Proposed**. The `tests/test_migrations.py` change described below is **uncommitted** at the time of writing (HEAD `cea3de0`).

#### What the 569-passed run used

§8.10 records that "the full suite was then reported by the user as **569 passed**". That run used an **uncommitted working-tree version** of `tests/test_migrations.py`, in which the two lock tests had a host-clock tolerance:

- `SKEW_S = 1.0` had been added after `test_advisory_lock_serialises_runs` failed with a host-measured wait of about 4.7 s against the 5 s bound (the database's lock timeout itself had not misbehaved).
- Both `test_ledger_lock_serialises_runs` and `test_advisory_lock_serialises_runs` asserted `TIMEOUT_S - SKEW_S <= elapsed <= TIMEOUT_S + 3`, with `elapsed` measured by the host's `time.monotonic()`. The lower bound was therefore 4.0 s, not the committed 5.0 s.
- `SKEW_S` was never committed. The run also predates the three D2b-1 tests (§8.11), which is why it counted 569 tests, not the 572 collected now.

#### Why that result does not verify the current timing assertions

- The `SKEW_S` version is no longer in the working tree. The current assertions measure the timeout bounds on a different clock (see below), so the 569-passed run says nothing about them.
- The `SKEW_S` lower bound accepted any lock timeout from 4.0 s to 5.0 s. The live `'4500ms'` case below shows this concretely: the host measured 4.232 s and 4.236 s, which the `SKEW_S` version would have **passed**.
- The 569-passed result remains a record of that run only. It is **not** evidence that the full suite passes with the current implementation, and **no full-suite run, live or database-free, has been made with the current `tests/test_migrations.py`**.

#### Current timing implementation (uncommitted)

Both tests now measure the timeout bounds with the server's `clock_timestamp()`, read on the lock-holding connection just before and just after the migrate call. PostgreSQL's `lock_timeout` is decided by that same clock. The host clock is kept only for a liveness bound.

| Assertion | Clock | Purpose |
|---|---|---|
| `server_elapsed >= TIMEOUT_S` (5 s) | server | migrate waited the full configured bound (catches fail-fast or a shorter timeout) |
| `server_elapsed <= TIMEOUT_S + 3` | server | the timeout in effect is not longer than configured, and there are no retry loops |
| `elapsed <= TIMEOUT_S + 10` | host | liveness only; it tolerates container clock steps |

- **The other checks are unchanged:** the lock-timeout error, the advisory wait observation, `lock_timeout = 0` on a fresh session, the unchanged ledger state, and the final `nothing to apply`.
- **Bounded execution:** a helper, `_run_bounded`, runs `apply.migrate` in a worker thread with a 15 s host bound. On timeout it cancels only the worker's own backend, using psycopg's `cancel_safe()` on the connection the worker opened, so it never targets the lock holder or any other session. It waits a bounded time for the worker to finish, then fails with `lock_timeout was not applied`. It never uses a blocking executor context manager.
- **Cleanup:** in both tests, the lock-holding connection is always closed in `finally`, even if its rollback fails.

**Why the clock was changed.** During the wait, the container's clock in this Docker Engine inside Ubuntu WSL2 setup does not keep pace with the host's: over about 5 s, the host consistently measured about 0.4 s less than the server, and in some runs the host measured about 7 s while the server measured about 5.1 s. Measuring the host clock against a server-defined timeout produced false failures (the original strict bound) or a weakened guarantee (`SKEW_S`). The mechanism is consistent with the container clock running fast and being stepped back by time-sync. That explanation is a hypothesis, not separately verified.

#### Live verification of the current implementation (2026-12-14)

**Preconditions, checked before and after every step** (read-only transaction as `nexus_migrator`; no password printed):
- PostgreSQL 18.7 (`Debian 18.7-1.pgdg13+5`). The uptime grew continuously from 1:45 to 2:13, so the server was not rebuilt or restarted.
- The ledger held exactly `010_schema` (`a3e5c1b9…e35a304e`, applied 05:20:04.987 UTC) and `020_tables` (`0bced9e5…802af57a`, applied 05:20:05.030 UTC), both applied by `nexus_migrator`. `nexus` held 9 tables.
- There were no other `nexus_migrator` sessions, no lock waiters of any role, no advisory locks and no locks on the ledger table.

**Method.** Only the two lock tests were run, each time with an outer 120 s `timeout`. Overrides of `apply.MIGRATE_LOCK_TIMEOUT` were applied by scratch pytest plugins after collection, so `TIMEOUT_S` stayed 5.0; this was printed in each run. The plugins also recorded both elapsed values, logged every `nexus_migrator` connection and every cancel call, and listed any executor threads still alive after each test. They were kept in the session scratchpad and not committed. No project file was modified, and no migration was applied.

**1. Real hang (`MIGRATE_LOCK_TIMEOUT = '0'`, timeout disabled), each test run separately.**

| Test | Outcome (expected: fail with "lock_timeout was not applied") | Cancel calls | Executor threads after |
|---|---|---|---|
| ledger lock | `Failed: migrate still waiting after 15s: lock_timeout was not applied (cancel sent to worker backend 26536; worker finished)`, 15.41 s | 1, on worker pid 26536 only | none |
| advisory lock | `Failed: … (cancel sent to worker backend 26679; worker finished)`, 15.46 s | 1, on worker pid 26679 only | none |

No main-thread connection was cancelled, including the lock holder and the watcher.

**2. GREEN (`'5s'`): both tests together, 10 consecutive runs.** Every run gave `2 passed`, and no executor threads remained after any test. Times are in seconds.

| Run | Ledger: server | Ledger: host | Advisory: server | Advisory: host |
|---|---|---|---|---|
| 1 | 5.112 | 4.717 | 5.084 | 4.691 |
| 2 | 5.083 | 4.691 | 5.099 | 4.706 |
| 3 | 5.093 | 4.699 | 5.081 | 4.689 |
| 4 | 5.130 | 4.734 | 5.078 | 6.991 |
| 5 | 5.099 | 4.705 | 5.075 | 4.684 |
| 6 | 5.074 | 4.683 | 5.078 | 4.686 |
| 7 | 5.093 | 4.700 | 5.078 | 4.686 |
| 8 | 5.087 | 4.695 | 5.083 | 4.691 |
| 9 | 5.083 | 4.691 | 5.104 | 7.034 |
| 10 | 5.077 | 4.685 | 5.103 | 4.709 |

- **Server:** 5.074–5.130 s. All 20 values are ≥ 5.0 and ≤ 8.0.
- **Host:** 4.683–7.034 s. All 20 values are ≤ 15.0.
- **18 of the 20 host values are below 5.0 s.** The original strict host-clock lower bound would have failed them.

**3. Negative cases (both tests together, each case run separately).**

| Case | Simulates | Expected | Ledger test | Advisory test |
|---|---|---|---|---|
| `'9s'` | timeout longer than the contract | fails at `server_elapsed <= TIMEOUT_S + 3`; no cancel | failed at line 290: server 9.125 s, host 8.421 s | failed at line 342: server 9.102 s, host 8.400 s |
| `'4500ms'` | timeout shorter than the contract | fails at `server_elapsed >= TIMEOUT_S`; no cancel | failed at line 289: server 4.586 s, host 4.232 s | failed at line 341: server 4.591 s, host 4.236 s |

- No cancel call was logged in either case: migrate finished inside the 15 s bound.
- The earlier assertions passed first in every run: the lock-timeout error, and in the advisory test, the advisory wait observation.

**Cleanup after every step:** no executor threads, no leftover `nexus_migrator` sessions, no lock waiters, no advisory locks and no locks on the ledger table. The ledger was identical to the first snapshot (ids, checksums, `applied_at`, `applied_by`), and `nexus` still held 9 tables.

#### Not verified, and open

- **No full suite with the current implementation.** It has not been run live or database-free. The latest full database-free count, **343 passed, 229 deselected** (§8.11), predates the current `tests/test_migrations.py`. After the change, only `tests/test_migrations.py` and `tests/test_migration_guard_unit.py` were run database-free (**63 passed, 16 deselected**).
- **Low residual risks noted in the code review of `_run_bounded`:**
  - If the cancel fails and the worker stays alive, the test still fails in bounded time, but the worker may outlive the test. It is released when the holder closes, and at process exit Python waits for it.
  - The connection wrapper is installed for the whole process while the helper runs, which is safe only because the tests run one at a time (no xdist).
  - The advisory watcher still matches any `nexus_migrator` backend waiting on an advisory lock, not the worker's exact pid.
- **Step 10 is not complete,** and the Task 2 plan's Step 10 checkbox (plan §11) is unchanged. ADR-005 is unchanged and still **Proposed**.
