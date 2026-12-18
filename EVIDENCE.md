# G2 prototype evidence

**Current status: §15 (prototype accepted 2026-12-17; gate G2 still open).** Earlier sections record what was true when they were written.

## 1. Environment

| Item | Value |
|---|---|
| PostgreSQL image | `postgres:18.7-trixie@sha256:64c8b0d31e4ab6ea665e8426ea406a94bf52de3c05b3a4a8bf713704eefa9328` (linux/amd64; `PostgreSQL 18.7 (Debian 18.7-1.pgdg13+5)`, verified by the user) |
| Container runtime | Docker in WSL Ubuntu-22.04, run by the user (with sudo); tests run from Windows Python against `127.0.0.1:55432`. The runs of 2026-12-15 recorded in §8.13 to §11 used the Python in WSL instead (`.venv/bin/python`) |
| Python | uv-managed CPython 3.14.10. **Deviation:** the plan's 3.14.11 is not yet available in any uv release; 3.14.10 is used (`.python-version`, `requires-python = "==3.14.*"`). The WSL interpreter is also 3.14.10 |
| uv | 0.12.13 (used as installed; `UV_PYTHON_DOWNLOADS=never`, interpreter passed explicitly) |
| Asyncio pytest plugin | `pytest-asyncio` (ruling R3), strict mode; the single plugin |
| Storage | `tmpfs` at `/var/lib/postgresql` (PG18 data root), no volumes; `down` leaves nothing |
| Network | host `127.0.0.1:55432` -> container 5432 only |
| Server flags | `password_encryption=scram-sha-256`; `log_connections=receipt,authentication,authorization` (PG18 takes a stage list; this records every connection attempt, authentication and authorization so the later superuser-session log review has the user and time of each session); `log_disconnections=on` |
| Credentials | random `secrets.token_urlsafe(32)` per run via `scripts/gen_env.py` into git-ignored `.env` |

Locked packages (from `uv.lock`; `celery` was locked only at that point; C1 was added later, §10):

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
- `celery` approved for locking only (companion item C1 not implemented). *Superseded: C1 was requested and built on 2026-12-15, §10.*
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
- Role settings are stored without `IN DATABASE` scope (roles cannot connect to other databases). *Superseded by the Task 2 bootstrap: they are now set `IN DATABASE nexus_g2`.*
- template0 keeps PUBLIC CONNECT (`datallowconn = false`); the revoke is deferred to the Task 2 bootstrap rebuild. *Superseded: done there.*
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
- Limit: `log_statement` is off by design (the password session must not log statements), so the log shows **who** held each superuser session and **when**, but not **what** it ran. The "superuser sessions carry only harness statements" check (§1 Notes, item 4) is therefore not proved by the log. The fixture gate limits which tests can open a superuser session; what those tests run was checked only by reading them (§11.3).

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

- A non-superuser `ALTER FUNCTION|TYPE … OWNER TO r` needs `r` to hold `CREATE` on the schema, and the owner roles hold only `USAGE`. Each transfer therefore runs inside `GRANT CREATE ON SCHEMA nexus TO r; ALTER … OWNER TO r; REVOKE CREATE ON SCHEMA nexus FROM r;`, followed by a `DO` assertion that no role other than the schema owner holds `CREATE` on `nexus`. All of it is in the file's one transaction (plan §3.5.2). *M060 and M070 later omitted the `DO` assertion: §8.5.*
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

### 8.5 Interpretations and deviations (written 2026-12-15; plan §3.3, §4.1, §10)

**D-X1 (deviation from ADR-005 §2.8.8.4).** The migration ledger is in its own schema, `nexus_meta`, owned by `nexus_migrator`. The ADR lists only "the application schema" for the migrator. Proposed amendment, verbatim from the plan: "The migrator also owns a tooling schema (`nexus_meta`) that holds the migration ledger. No other role holds any privilege on it."

**D7 (deviation from DATABASE_DESIGN §1).** `users` has `created_at` but no `updated_at`, because the matrix grants no role `UPDATE (updated_at)` on it. Proposed DATABASE_DESIGN §4.2 amendment: add `created_at`, and state that there is no `updated_at`.

**Ownership transfers (deviation from plan §3.5.2).** M060 and M070 use the temporary schema-`CREATE` bracket, but **without its closing `DO` assertion** that no role except the schema owner holds `CREATE` on `nexus`. The plan and `migrations/000_constants.md` require that assertion in every file that transfers ownership. No reason was recorded when the files were written; the omission was found on 2026-12-15 (§11.4).

- **What covers it now:** the static check rejects an unclosed bracket, and the SEC-L4 gate in `scripts/apply.py` checks schema `CREATE` on `nexus` and `nexus_meta` before every commit.
- **What is not covered:** the same SQL applied by another tool, such as `psql` or Alembic in Phase 2, has neither check.
- **Disposition: open, for the project owner.** Either add the assertion to M060 and M070 (a migration change, so a database rebuild), or amend the plan so that the gate replaces it and require an equivalent gate in Phase 2.

**Scope of the oracle (SC-2).** `spec/privileges.yaml` covers the prototype's nine application tables and the ledger. It omits `audit_events`, `task_activity` and every business table except `tasks`, as parent plan §2 allows. The YAML header still says "COMPLETE FINAL" without this limit. That half of SC-2 is open, because it needs a change to a `spec/` file.

**Interpretations.** The plan lists I-1 to I-6 as "recorded, no approval needed". "Inferred" marks a reason that no document states; it was derived from the design on 2026-12-15.

| # | Choice | Reason | Outcome |
|---|---|---|---|
| I-1 | Email `event_type` values are the purpose names; no `CHECK` on `event_type` | Inferred: the table also carries business event types, which the prototype does not define. The mail functions accept only the three purposes (ADR §2.8.4.3, condition 1) | Kept |
| I-2 | No foreign key on `auth_tokens.outbox_event_id` | Inferred: the relay deletes old events, and a foreign key would block that or affect the token. `UNIQUE (outbox_event_id)` keeps the link one to one | Kept |
| I-3 | The slug blocklist is application-level | Inferred: DATABASE_DESIGN gives an open-ended list ("`admin`, `api`, `www`, …") without saying where it is enforced | Kept. The database does not enforce it, so Phase 2 must |
| I-4 | "Printable ASCII" means `0x21` to `0x7E`, so a space is refused | **No reason documented** | Kept. A provider message ID with a space would be `rejected`. **Open:** check against the chosen provider |
| I-5 | The invitation `role` uses the membership set | Inferred: an accepted invitation becomes a membership, and DATABASE_DESIGN gives no separate set | Kept |
| I-6 | A 32-byte `CHECK` on `invitations.token_hash` | Inferred: the same check as on `auth_tokens.token_hash`; `mail_record_token` writes both | Kept |
| T-1 | `sessions` `SELECT` lists every column | Owner ruling D5, column-by-column grants | Kept |
| T-2 | `sessions` `INSERT` lists every column except `revoked_at` | The matrix excludes that column; ruling D5 | Kept |
| T-3 | A bare "S I U (D)" in the matrix is table-level | The matrix names columns where it limits them, and names none here | Kept |
| T-4 | `outbox_events` `INSERT` for `nexus_app` is table-level | As T-3. The RLS `WITH CHECK` and the guard limit the values | Kept. I-2 in §10.4 (a future `created_at`) is open |
| T-5 | The relay's `SELECT` is a column list without `payload`; its `DELETE` is table-level | The matrix excludes `payload`; PostgreSQL has no column-level `DELETE` | Kept |
| T-6 | The lookup's minimal columns are the §2.4 result columns plus `token_hash`, `accepted_at` and `revoked_at` | The added columns are needed for the exact match and the status | Kept for the prototype. **Open** with O-1, SC-4 and L-5 in §10.4: `token_expires_at` is not included |
| T-7 | Function owners get the exact §2.8.8.1 column lists | ADR §2.8.8.1 is the authoritative list | Kept |
| T-8 | `tasks`: `nexus_app` S I U D, table-level | A provisional table that stands for the tenant-owned business tables, which have S I U D in the matrix | Kept, provisional |
| T-9 | Grant stages: runtime M050, mail M060, lookup and token consumption M070, schema `USAGE` M010 | Follows the parent plan's migrations, so the guards (M030) and RLS (M040) exist before the runtime grants | Kept |

The round 1 spec review compared the YAML with the ADR and found no grant difference (§8.7). It did not record a separate verdict for each row above.

### 8.6 Deferred minors (D8), still outstanding

1. Eager migrator fixture.
2. Weak POSIX `--force` test.
3. Wide-scope fixture finalizers run under the item's gate state.
4. `conftest.py` reads the private `_gate_open`.
5. Walrus readability in `apply.py`.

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

**Reviewer and independence.** The review was run by the Claude session that implemented the fix-round-2 test-harness changes (§8.9). That session did not write B0, M010, M020, `scripts/apply.py`, `tests/privspec.py` or `spec/privileges.yaml`. It is therefore independent of the reviewed SQL and of the oracle code, but it is **not** the fresh, no-implementer-reasoning D2b reviewer that plan §7 specifies. Whether this satisfies §7 for SR-1, or a fresh D2b reviewer must repeat the comparison, is for the project owner to decide. **Decided 2026-12-15:** it does not satisfy §7. The results stay as supplemental evidence, and Step 10 stays open (§11.4).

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

1. **SR-4, observed and awaiting explicit acceptance.** All 20 table row types and their array types (10 tables) have `typacl` NULL, which means the default PUBLIC USAGE. Type USAGE gives no access to table data, which stays governed by the table ACLs above. This is the verbatim record that plan §4.3 requires. **SR-4 stays open until the project owner explicitly accepts this state** or requires a change. **Accepted 2026-12-15 (§11.4).**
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

### 8.13 Gate SEC-L4: remediation, independent review and verification (2026-12-15)

**Database reset record.** `g2-postgres` was found stopped, with its tmpfs data gone. With the user's approval it was started as root (`docker start`; not recreated) at 13:39:01 UTC, then bootstrapped and migrated as the normal user: `bootstrap applied`, `applied 010_schema`, `applied 020_tables`, rerun `nothing to apply`. No other reset had been made at that time; later ones are in §9.3.

**Defects found and fixed**

| Finding | Severity | Fix |
|---|---|---|
| F1: code planted by a file (deferred or ledger trigger, default, policy, holdable cursor) ran after the gate and granted `CREATE` | per plan §13 | ledger `INSERT`, then `SET CONSTRAINTS ALL IMMEDIATE`, then `SET TRANSACTION READ ONLY` (verified), then the gate, then commit; the pre-flight transaction is rolled back |
| F2: a file could replace the gate's named prepared statement | per plan §13 | `prepare_threshold = None` before the first query |
| Review 1, finding 1: two lexing mismatches hid a top-level `COMMIT` from the static scanner, so a grant committed before the gate ran | **High** | the scanner reads whole identifiers and refuses continued escape strings; each statement is sent alone over the extended protocol, where the server refuses several commands (42601) |
| Review 1, finding 3: a killed test could leave a policy whose grant the next run committed | Low | `remove_stale_probes` rolls back when nothing is stale. Planted objects still need `_scrub_secl4`; later tests refuse to run until then |
| Review 1, finding 4: `1$a$` was misread | Info | fixed with finding 1 |
| Review 2, A: U+00A0, U+0085 and U+3000 counted as whitespace | Low | the server's whitespace list is used where statements are split. Other pattern matches in the scanner still use Python's list; the final review found this only refuses more |
| Review 2, B: a file could change how its own later statements are read | Low | `standard_conforming_strings` and `client_encoding` are pinned before every file statement |

**RED.** F1/F2, live: 10 failed, 26 passed; every attack committed a `CREATE` grant to `nexus_app`. Hidden `COMMIT`: 6 of 6 cases failed. Review 2 A and B: 8 failed.
**GREEN.** Full live suite: **642 passed**. Database-free: **369 passed, 273 deselected**.

**Mutation checks** (in memory, one protection removed at a time; tests that then fail): drain 7; seal 9; seal check 2; gate moved first 6; pre-flight rollback 6; named statements 2; gate 29; extended protocol 17; continuation rule 4; token start after `$` 2; whitespace list 3; re-pinned lexing 4.

**Independent review.** One Opus reviewer, given the diff and tests, reviewed twice. Round 1: one High and one Medium open. Round 2, after the fixes: no High, and no Medium except finding 2 below; it included a differential fuzz of about 1.05 million texts. Fixes A and B came after round 2. They follow its recommendations and have their own tests, but that reviewer has not seen them; the final G2 review must cover them.

**Accepted risk (project owner, 2026-12-15).** Review 1, finding 2, Medium: PostgreSQL's autovacuum can run code planted by a migration, for example through an expression index, shortly after commit, as the table owner. The accepted limitation is therefore *any code planted by a migration, including code autovacuum runs by itself*. The privilege oracle is also run some time after each stage. When the question was put to the owner it said code could not practically fix this. Round 2 corrected that: the gate could refuse indexes and extended statistics that depend on user-defined functions, operators or types. That is not implemented and remains an option.

**Deviations from plan §13.** The gate runs after the ledger `INSERT`, not before it, so that ledger triggers and defaults are seen. Errors from the drain, the seal and `COMMIT` carry only the SQLSTATE, not the migration ID.

**Known limits.** `CREATE RULE … DO ALSO (a; b)` and a top-level `SELECT` of a type without binary output are refused (fail closed). A migration that writes during `COMMIT` fails.

### 8.14 Step 11: session reconciliation (2026-12-15)

The controller read `docker logs` as root, as the user approved. From the 13:39 start to about 14:16 UTC: 5,809 authorized sessions (1,335 `g2-harness`, 4,399 `g2-migrator`, 23 for each runtime role, 5 `g2-bootstrap`, 1 `psql`), each with a disconnection line, no reused PID, and all by SCRAM-SHA-256. One `FATAL` (`protocol synchronization was lost`, `nexus_migrator`) falls in the reviewer's experiments; its exact cause was not traced. A plain `docker logs` stops at 12:50 UTC, the end of the previous run, so the entries were read with `--tail`; a damaged log file after the unclean stop is the likely cause, not confirmed. `log_statement` is off, so the log shows who connected, not what ran.

### 8.15 Step 12: Task 2 status

SEC-L4 conditions 1 to 4 (plan §13) are met, with the accepted risk above. The Task 2 checks pass at stage M020, but **Task 2 is not fully accepted: Step 10 is open**. The independent review it waited for is now done (§12.2); ticking it is the owner's decision. ADR-005 stays **Proposed** and OQ-22 stays **Open**.

## 9. Tasks 3, 4 and 5: guards, RLS, runtime grants, pool reuse (2026-12-15)

### 9.1 RED and GREEN

| Task | RED (before the migration or code) | GREEN |
|---|---|---|
| 3, M030 | 60 failed, 6 passed (`tests/test_guards.py`) | 66 passed; full suite 708 |
| 4, M040 and M050 | 3 failed, 13 errors, 3 passed (`tests/test_rls.py`) | 19 passed |
| 5 | collection error: no `pool_harness` | 10 passed; full suite 737. With the `after_begin` hook removed, 8 of 10 fail |

Two oracle tests that gave `nexus_app` a privilege it now really has use `nexus_mailer` instead (no table privilege at any stage). Ledger tests take the expected migration list from the real files.

**Task 5 result (ADR-005 §5, risk 2).** The `after_begin` hook on the sync session class fires through `AsyncSession` for every transaction: after a commit, a rollback and a `pool_pre_ping` reconnect. This covers one session at a time. It says nothing about concurrent resolvers sharing a session, so **OQ-22 stays Open**.

### 9.2 Independent security review, round 1 (Opus; not involved in the implementation)

No High. Two Medium and four Low:

| Finding | Severity | Disposition |
|---|---|---|
| M-1: `nexus_app` could back-date `superseded_at`, then delete a token inside its retention period and re-insert it (ADR D3) | **Medium** | Fixed in M030: `consumed_at` and `superseded_at` cannot be set earlier than the transaction start |
| M-2: accepted and revoked invitations could be made valid again, against §2.8.6.4 requirement 3 | **Medium** | Fixed in M030: both columns are write-once |
| L-1: policy expressions were not tested | Low | Fixed: `test_policy_expressions_exact` |
| L-2: `tenant_isolation` has no `TO` clause, so it also applies to function owners | Low | Kept as the ADR states it. Functions filter on the send event or the token hash and never rely on this policy |
| L-3: a resend could keep the old hash | Low | Fixed in M030: changing the send fields requires a cleared hash |
| L-4: a runtime role can change its own role settings and password | Low | Residual risk: PostgreSQL has no simple revoke. Proposed: check role settings at application start |

RED for the fixes: 5 failed, 86 passed. GREEN after the rebuild: full suite **743 passed**.

**Round 2 (same reviewer).** M-2, L-1 and L-3 closed. M-1 was not fully closed: **M-1b, Medium**. `interval '7 days'` is calendar arithmetic in the session's time zone, which any role can set; a POSIX zone that jumps back within the week made the retention period end in the past, so `nexus_app` could delete a live token. Fixed with `interval '168 hours'`, the fix the reviewer had already tested live. RED: 1 failed, 71 passed (`test_delete_guards_ignore_session_time_zone`); GREEN: 92 passed (guards and RLS). The applied fix itself was not sent back to that reviewer; the Task 6 and 7 reviewer is asked to confirm it.

Accepted by that review as minor: a transaction held open for 7 days could supersede a token with its own start time and then delete it.

### 9.3 Database reset record

| When (UTC) | Action | Reason |
|---|---|---|
| 2026-12-15 14:39 | `docker restart g2-postgres` as root (approved), then bootstrap and M010 to M050 | M030 changed after it had been applied; the ledger locks its checksum |
| 2026-12-15 14:47 | same | M030 changed again (M-1b) |
| 2026-12-15 15:30 | same, then M010 to M080 | M060, M070 and M080 changed after their review |

### 9.4 Deviations and proposed ADR-005 amendments (proposals only; ADR-005 is unchanged and **Proposed**)

- §2.8.5.5 and §2.8.6.2: add the M-1, M-2 and L-3 rules to the guard tables.
- §2.3: `member_self_read` is `TO nexus_app`; the ADR example has no `TO` clause.
- Guards stricter than the tables: `id` is immutable on `invitations`, `sessions` and `user_credentials`; lease holder and expiry change only with a +1 claim (§2.8.5.2); `mail_send_generations` keeps its order; the three send fields change together, with a new event ID, and are all set or all NULL.
- `invitations.current_send_event_id` is not unique. A unique index is proposed; see the Task 6 evidence.
- `test_invitation_lookup_function` (parent plan Task 4) runs with Task 7, because the function belongs to M070.

## 10. Tasks 6, 7, 8 and C1 (2026-12-15)

### 10.1 RED and GREEN

| Task | RED | GREEN |
|---|---|---|
| 6, M060 | 19 failed, 2 passed | 21 passed |
| 7, M070 | 11 of 12 failed in `tests/test_token_consumption.py` | 12 passed |
| 8, interleavings | 3 failed before M070 | 14 passed, three runs in a row |
| M080 | 8 failed (no file) | 8 passed |
| C1 | no worker signal handlers: 5 failed. Engine created in the parent: 2 failed | 5 passed, twice |

Full live suite at stage M080: **799 passed**. Database-free: **369 passed, 430 deselected**.

### 10.2 Defects found while building

- **Lock waits (design defect in the M060 and M070 drafts, fixed before they were applied).** When an `UPDATE` waits for a row lock whose holder then changes nothing, PostgreSQL does not evaluate its conditions again. A lease or token that ran out during the wait would have passed. `mail_record_token` and `auth_consume_token` now lock the row first and read the clock afterwards. (For the record's own expiry in `mail_record_token` this was wrong until the fix in §10.4.) Weakening either one in the live database makes `test_reclaim_during_record_token` or `test_consume_expiry_is_checked_after_the_wait` fail. Proposed ADR-005 §2.8.6.4 amendment: state this rule.
- Three test defects were corrected after they failed: a search-path-dependent comparison, a worker that asked before the lease had ended, and the mailer's own 2 s `lock_timeout` ending the wait early.

### 10.3 Deviations

- `test_prepare_called_once_per_call_form`: the plan expects the forbidden `(f()).*` form to raise the lease generation by more than 1. The live lease makes the later calls `busy`, so the hazard shows as a `prepared` row without its other fields. The test asserts that.
- The superuser harness does more than observe. With the guard off for one transaction (`backdate`, `tests/mail_helpers.py`), it sets values that the guards refuse to every role: on events, `created_at`, `dispatched_at`, the lease expiry and the send generations; on tokens, `created_at`, `expires_at`, `consumed_at`, `superseded_at` and `purpose`; on invitations, the accepted, revoked and expiry times. All of this is test setup.
- The operator cancellation (`_runbook`, `tests/test_interleavings.py`) runs its two `UPDATE` statements **as the superuser**. It is an operator path, not an application path, but these tests do not show that a less privileged role can perform it.
- Two invitations that name the same send event: recording fails with 23505 and stores nothing (`test_two_invitations_sharing_an_event_store_nothing`). A unique index on `current_send_event_id` is proposed.
- The invitation lookup's name, argument and result type are still placeholders (open item O-1).
- C1 is in `prototypes/g2-celery-engine`, outside this repository, and uses this project's virtual environment. It creates a synchronous engine, which is the ADR's model for Celery.

### 10.4 Independent security review of M060 to M080 (Opus; a different reviewer from §8.13 and §9.2)

No High. The `168 hours` fix in M030 (M-1b) was confirmed live. Findings:

| Finding | Severity | Disposition |
|---|---|---|
| M-1: `mail_record_token` computed the record's expiry before its lock wait. If the lock holder changed nothing, an expired token or invitation still got `send`; consuming it later was refused | **Medium** | Fixed as the reviewer proposed and tested: the row is locked by its own statement first |
| L-1: two live reset tokens of one user, consumed at once, could deadlock (40P01) | Low | Fixed: all of the user's reset tokens are locked in id order |
| L-2: M080 accepted a guard trigger narrowed to some columns | Low | Fixed. M080 now also checks RLS enabled and forced, and each definer function's settings and EXECUTE grantees |
| L-3: 13 of 46 weakened versions of the functions passed the tests | Low | Fixed: tests for every invalid record state, the window condition on `busy`, and verification not superseding reset tokens |
| L-4: `mail_prepare` reads the clock before its lock wait | Low | Kept and documented in M060: it can only shorten the lease, or accept an event at the very end of its window |
| L-5: the lookup says `pending` although `token_expires_at` has passed | Low | Open, for the owner: the ADR grants the lookup no access to that column. Acceptance must check it (§2.8.2 f). Proposed: grant the column or keep the two times equal |
| I-2: `nexus_app` can insert an event with a future `created_at`, whose delivery window then never ends | Info | Open. Proposed ADR amendment: a guard on insert |
| I-1: some failures raise an error instead of the uniform result that ADR §2.8.3, control 6, asks for. None gave extra access (live) | Info | Open. Not listed here until 2026-12-15 |
| I-5: `p_worker_id` has no length limit; 10 MB was accepted (live) | Info | Open. Not listed here until 2026-12-15 |
| I-3, I-4: mailers share one trust domain, and a caller can roll back after seeing a result | Info | By design in the ADR |
| I-6: both functions lock first and then update, where the ADR asks for one conditional `UPDATE` | Info | Deviation, needed for the lock-wait rule in §10.2 |

RED: 8 failed, 73 passed. GREEN after the rebuild: full suite **825 passed**. These fixes were not sent back to this reviewer; the final reviewer is asked to check them.

## 11. Final review and status (2026-12-15)

### 11.1 Final independent SQL security review (Opus; reviewed no earlier task)

**No High or Medium open.** The five fixes that no reviewer had seen were each verified. 37 hostile migration files left no `CREATE` at commit, and about 40 hostile statements per runtime role broke no boundary. Open findings:

| Finding | Severity | Disposition |
|---|---|---|
| L-1: any runtime role can commit `ALTER DEFAULT PRIVILEGES GRANT CREATE ON SCHEMAS TO PUBLIC` for itself. It grants nothing usable, but the SEC-L4 gate then refuses every later migration, and only that role or a superuser can undo it | Low, availability | **Open.** Recovery: as that role, `ALTER DEFAULT PRIVILEGES REVOKE CREATE ON SCHEMAS FROM PUBLIC`. Not changed, because a gate change now would be unreviewed. Proposed: limit rule 4 to roles that can create a schema |
| L-2: §8.5 and §8.6 were missing, although the plan said they were written | Low, records | Written; §8.5 was incomplete and was corrected again after §11.4 |
| L-3: `invitations.current_send_event_id` is not unique, and the event's tenant is not compared with the invitation's. An event of tenant A linked only from an invitation of tenant B is mailed, to B's own invitee. Two links fail closed | Low | **Open.** Proposed: a partial unique index; a tenant match needs an ADR change, because the prepare owner cannot read `outbox_events.tenant_id` |
| I-1: `mail_prepare` returns no `user_id` for invitations, even if the invitee has an account (ADR §2.8.2 b, field 6) | Info | Deviation: retries must derive the same token, and the invitee may register in between |
| I-2: a reset token created in a transaction still open when an older one is consumed stays valid | Info | Open. Proposed: document it, or lock the user row |
| I-4: removing only the `ORDER BY` in `auth_consume_token` fails no test | Info | Open |
| I-5: runtime roles can create large objects (PostgreSQL default) | Info | Residual risk |

### 11.2 Log reconciliation after §8.14

Read as root with `docker logs --tail`, from 14:01 to 15:56 UTC. The first row overlaps §8.14. Every session has a disconnection line, no PID was reused within a run, and every login used SCRAM-SHA-256.

| Run started (UTC) | Sessions | `postgres` sessions |
|---|---|---|
| 13:39 (from 14:01) | 12,398 | 1,021 `g2-harness` |
| 14:39 | 5,125 | 136 `g2-harness`, 5 `g2-bootstrap`, 1 `psql` |
| 14:48 | 16,252 | 2,799 `g2-harness`, 5 `g2-bootstrap`, 1 `psql` |
| 15:30 | 3,697 | 640 `g2-harness`, 5 `g2-bootstrap`, 1 `psql` |

Other `FATAL` lines are backends that tests ended on purpose, and one lost protocol synchronization during the final review (not traced). The first and last rows were corrected on 2026-12-15: the first count had put one `psql` session of the image's own start-up in the wrong row.

**What this does and does not show.**

- The log shows who connected and when, **not which SQL ran**. All superuser sessions in it use those three names.
- The fixture gate limits which tests can open a superuser session through the project's helpers. It does not limit what a marked test then runs, and a direct `psycopg.connect` would bypass it. That no application path ran as the superuser rests on reading the tests.
- **Superuser use outside pytest**, where the gate does not apply: scripts of the reviews in §9.2, §10.4 and §11.1, and two of the controller's own scripts, `dbg.py` and `mutfn.py`. Some of these scripts replaced function bodies for mutation checks and then restored them. The log cannot separate these sessions from pytest's, because both are named `g2-harness`.
- **Not fully reconciled:** runs before 13:39 UTC on 2026-12-15, including the 96, 433 and 569 test runs and the lock-timing runs in §8.12.
- The controller extracted the log as root. Nobody else has checked that the extraction is complete.

**Delayed privilege check** (owner's condition, §8.13): `test_privileges.py` and `test_roles.py`, 265 passed at 15:55, more than 25 minutes after M080.

### 11.3 Acceptance criteria (parent plan §6)

| # | Status |
|---|---|
| 1 Tests on the pinned versions | Met (newer run with saved raw output: 841 passed, §12.1): 825 passed (PostgreSQL 18.7, psycopg 3.3.10, Python 3.14); C1 5 passed; database-free 369 passed. Tested on the working tree on top of `4724b8c`; M030 to M080 and their tests are not committed |
| 2 Privileges equal the specification | Met |
| 3 No superuser in application paths | **Met** for the final suite and C1, confirmed by the audit in §11.4. Basis: reading the tests, plus logs from 13:39 to 15:56 UTC on 2026-12-15, with the limits in §11.2 |
| 4 Guard rules tested both ways | Met |
| 5 Context, policies, lookup | Met, one session at a time |
| 6 Forced interleavings | Met |
| 7 SQL security review | Met |
| 8 Deviations recorded | **Partly met** (§11.4) |

**Not all eight criteria are met.** The final review rated 3 and 8 "partly met". The controller then marked both as met, which was premature for 8. The audit in §11.4 rated 3 met and 8 partly met. The additions made after that audit have not been independently checked.

### 11.4 Evidence audit and project owner decisions (2026-12-15)

A fresh Opus auditor, who had done none of the earlier work, checked criteria 3 and 8 by reading only, with no database access. It found no new exploitable defect.

**Criterion 3: Met.** Its own recount gave the totals now in §11.2. It also worked out how many superuser sessions the marked tests should open: 165 for the final 825-test run and 32 for the delayed check. The log has exactly those numbers. This proves the number of sessions, not their content.

**Criterion 8: Partly met.** The deviations below were missing from this record. None has been decided.

| # | Deviation | Reason and effect | Disposition |
|---|---|---|---|
| 1 | M060 and M070 omit the bracket's `DO` assertion | §8.5 | **Open**, §8.5 |
| 2 | `mail_prepare` takes the lease **before** it looks for the linked record. If the record is missing or invalid, the event keeps the raised lease generation, is closed as `skipped`, and the caller gets `skip` | **The ADR is ambiguous.** §2.8.4.3, condition 5, allows a lease only if the linked record exists, all in one `UPDATE`. §2.8.5.4, item 2, says conditions on other tables are not part of the atomic claim and are re-checked by `mail_record_token`. The code follows the second. Claim and closure are one transaction, so no usable lease remains. `test_prepare_closes_event_of_invalid_record` asserts this behaviour | **Open.** Proposed amendment: remove condition 5 from the claim, and state that an event without a valid record is closed as `skipped`. The alternative is to change the SQL |
| 3 | `track_functions = 'pl'` (ADR §2.8.3, control 6) is not set in the compose file, bootstrap, migrations or scripts. The comparison of call counts with dispatched events, and its alert, do not exist either | No reason was recorded. Effect: an unusual number of mail function calls would not be noticed. The preventive checks do not depend on it | **Open.** Needs a server setting and monitoring, or an amendment that moves it to a later phase |
| 4 | Tasks 3 to 8 and C1 had **no separate spec-compliance review and no separate code-quality review**, and one session implemented them instead of a fresh implementer per task (parent plan §8, rule 2) | No reason was recorded and the owner has not waived it. These tasks had security reviews instead (§9.2, §10.4, §11.1); C1 had only a light check in the final review | **Open.** Run the reviews, or the owner accepts their absence |
| 5 | `mail_record_token` returns `mismatch` for a hash that is not 32 bytes, and `skip` when 8 generations have already been authorized to send | The ADR defines neither case. Both store nothing and allow no send | **Open.** Proposed amendment: define both |
| 6 | One database serves many test sessions; parent plan §5 asks for one per session | Each rebuild needs a container restart, which the user approves. Tables are truncated between tests | Recorded; not decided |
| 7 | The main lease-boundary test sets the lease expiry directly; the plan asks for a 2 s lease and a wait | Inferred: faster and exact at the boundary. Tests in `test_interleavings.py` do wait for a lease and a record to expire | Recorded; not decided |
| 8 | `spec/privileges.yaml` holds no role attributes, memberships or RLS policies, which parent plan §4, item 1, lists | Other tests check them (`test_roles.py`, `test_rls.py`); SC-5 noted part of this | Recorded; not decided |
| 9 | The operator cancellation is tested as the superuser | §10.3 | Recorded; not decided |

**`OQ-30` placeholders used.** These are prototype values, **not decisions**; `OQ-30` stays **Open**.

| Value | Placeholder | Where |
|---|---|---|
| Mail lease | 30 s | M060 |
| Delivery window | 24 h | M030, M060, test relay |
| Maximum send generations per event | 8 | M020 `CHECK`, M060 |
| Maximum dispatch attempts | 8 | Test relay only |
| Redispatch interval | 5 min | Test relay only |
| Token retention | 7 days, written as 168 hours | M030 |

Token lifetimes, resend limits and key rotation are also part of `OQ-30`. The prototype sets no value for them.

**Project owner decisions, 2026-12-15**

- **SR-1: not closed.** The live M020 catalog review (§8.10) is **not** fully independent, because the session that ran it had also changed the test harness. Its results stay as supplemental evidence. *(That review has since been done by an independent reviewer: §12.2.)* **Step 10 stays open** until a genuinely independent reviewer meets the D2b requirement of the Task 2 plan (§7). The later reviews in this file are not claimed to meet it.
- **SR-4: accepted residual.** The default PUBLIC `USAGE` on the 20 automatically generated types (the row type and array type of each of the 10 tables) is accepted. It gives no access to the data in those tables. The acceptance covers only these 20 types and **does not authorize broader PUBLIC privileges on future custom types**.

**Older Low findings**

| ID | Disposition |
|---|---|
| L-3: `OWNER TO` is matched only at the end of a statement | **Fixed later, §12.4.** When this was written: the code is unchanged (`_OWNER_TO`, `scripts/apply.py`), and the SEC-L4 gate does not check table ownership. PostgreSQL's own rules and the ownership test after commit still limit it (§8.9) |
| L-6: the provisional lookup contract has no argument count | **Retained, open.** Tied to O-1 |
| L-7: Unicode case-folding in the scanner | **Fixed later, §12.4.** Failed safe before (§8.9) |
| SR-3: the scanner accepts some statements that only the oracle catches, after commit | **Retained, open.** The SEC-L4 gate closes only the schema-`CREATE` part, not the statements listed in §8.9 |
| SR-4: PUBLIC `USAGE` on row and array types | **Closed as an accepted residual** (above) |
| R-1: a later pytest option can switch off the password protection in tracebacks | **Fixed later, §12.4.** Until then: do not use `-l`, `--full-trace`, `--tb=long` or `--tb=auto` against the database |
| N-1: the check for such options detects but does not prevent | **Fixed later, §12.4** |

**Task 2 plan file (corrected 2026-12-15).** Its Step 10 box is now unticked, and its status line now says that Task 2 is not fully accepted. SR-1 and the independent D2b review were **open** at that time (now: §12.2). The SEC-L4 gate does not replace that review.

### 11.5 Open decisions

- **ADR-005** stays **Proposed**. Accepting it is a separate decision by the project owner. Adopting **`auth_consume_token`** (the Proposed §2.8.8.2) is decided with it.
- **OQ-22** (concurrent use of one `AsyncSession`): **Open**, gate G3. Nothing here may be cited as closing it.
- **OQ-30** (timing values and limits): **Open**.
- **OQ-33** (RLS on `users` and `tenants`): **Open**. The optional experiment E1 was not run.
- **OQ-34** (a function for invitation consumption): **Open**. The optional experiment E2 was not run.
- **O-1** (the invitation lookup's name, argument and result type): open.
- **Step 10:** open, for the owner to close. SR-1: the independent review is completed (§12.2).
- The G2 gate also needs decisions outside this prototype (§12.7).
- The deviations in §11.4, the retained Lows, and the open findings and proposed amendments in §8.5, §9.2, §9.4, §10 and §11.1.

## 12. Closure sprint (2026-12-15 to 2026-12-16)

**Later decisions, reviews and status: §13.** Where an earlier section differs from this one, this one applies; where §13 differs, §13 applies.

### 12.1 Evidence register

All paths are under `evidence/`. `SHA256SUMS` there lists every file except itself. A scan found none of the five current `.env` passwords in any text file listed here.

| Path | Content |
|---|---|
| `independent-d2b-initial-review/` | Package, scripts and raw output of the first independent D2b review (29 files, identical to the reviewer's originals), plus `REPORT-initial-d2b-review.md` |
| `independent-m020-review/` | The M020 follow-up: build record, queries, raw comparison, planted-object runs, clean-up and before/after state (41 files, identical to the originals), plus `REPORT-m020-follow-up.md` |
| `task2-acceptance/01-r1-red.txt` | Raw R1 run: 125 failed, 98 passed, 146 errors |
| `task2-acceptance/02-unit-green.txt` | Raw phase U run: 140 passed |
| `task2-acceptance/03-r2-stage-b0.txt` | Raw R2 run at stage B0: 27 failed, 403 passed, 3 deselected |
| `task2-acceptance/04-…`, `05-green-stage-m020.txt` | Checksums before GREEN, and the raw GREEN run at stage M020: 433 passed |
| `task2-acceptance/06-*` | The original `reconcile-harness.sh`, the saved server logs, the wrapper that applies the script to them, and its output |
| `task2-acceptance/07-…`, `08-…` | RED and GREEN for the fixes in §12.4 |
| `task2-acceptance/09-*` | Read-only catalog snapshot script, with its output before and after the full run |
| `task2-acceptance/10-full-suite-stage-m080.txt` | Raw full live run at stage M080: **841 passed** |
| `task2-acceptance/11-*` | Raw C1 run: **5 passed**, and the catalog snapshot after it |
| `task2-acceptance/12-…` | Full report of the re-review of the fixes in §12.4 |
| `independent-task-reviews/` | *Added later.* Brief and reports of the reviews of Tasks 3 to 8 and C1 (§13.2), and the C1 fix with its runs (§13.3) |
| `l6-lock/` | *Added later.* RED, GREEN, live run, diffs, catalog snapshot and review report for L-6 (§14.2) |
| `adr-005-wording/` | *Added later.* Diffs, final hash and report of the ADR-005 wording review (§14.6). It approves the wording, not the ADR |
| `closure-audit/` | *Added later.* Report of the independent closure audit (§14.8), and the `uv` checks (§14.3) |
| `final-acceptance/OWNER-DECISION.md` | *Added 2026-12-17.* The owner's final acceptance of the prototype, word for word (§15) |

**Where these files come from.** The three reports are the reviewers' own text, extracted byte for byte from the stored session transcripts; nothing was reconstructed. Files 01 to 05 are the original outputs of 2026-12-12, found in the scratch folders of those sessions; their counts match §8.1, §8.1.1, §8.2 and §8.3. They were not under version control before this, so their file dates and their agreement with those sections are the only proof of origin.

**Still not available:** the server log of the 2026-12-12 and 2026-12-14 clusters, and the raw output of the 569, 642, 743, 799 and 825 runs. Run 10 replaces the 825 result.

### 12.2 SR-1, A-1 and the independent D2b review

- **SR-1: independent M020 review completed.** A reviewer who had done none of the implementation compared a live database at stage M020 with the specification, using their own queries: **0 missing, 0 unexpected**. This is the review that the owner's decision in §11.4 asked for. The database was a temporary cluster built from the same image digest and the unchanged bootstrap, M010 and M020 files (`r-hashes.txt`, `r-m020-comparison.txt`, `r-after-m020.txt`).
- **A-1: live detection demonstrated.** The project's own tests detected a planted view in `nexus`, a planted table in `nexus_meta`, and `SELECT` grants to `pg_monitor` and `pg_read_all_data` (`r-a1-summary.txt`). Nothing in the suite repeats this. Only `test_no_unexpected_objects` and `test_full_acl_matches_spec` catch these cases, so they must not be deselected.
- **Temporary container removed:** `07-cleanup.txt` shows `g2-m020-tmp: gone`, port 55433 free and no volume left. The port was closed again when checked on 2026-12-15.
- **`g2-postgres` unchanged by that review:** `02-g2-postgres-before.txt` and `08-g2-postgres-after.txt` are identical (stage M080).
- **D2b gate:** the reviewer has no open High or Medium finding, apart from the formal closure of SR-1. The SEC-L4 Medium counts as accepted by the owner (§8.13).

**Step 10 stays unticked.** The review work is done. The reviewer leaves closing it to the owner, who must also accept or schedule the remaining Lows (§12.5).

### 12.3 Task 2 acceptance criteria (Task 2 plan §8)

| # | Status | Evidence |
|---|---|---|
| 1 | **Met** | The named tests for C-1 to C-5 passed at M020 (file 05). C-6: both the round 1 reviewer and the D2b reviewer found no D8 item security-relevant. C-7: ADR-005 is Proposed |
| 2 | **Met** | File 05: 433 passed with `-W error`, nothing deselected, including the 96 Task 1 tests |
| 3 | **Met** | Files 01 and 03. The raw R1 reasons add up to the recorded 271: schema `nexus` missing 129, `NotImplementedError` 128, schema `nexus_meta` missing 12, `template0` 1, unscoped settings 1. R2 has exactly the 27 failures that plan §5.1 names |
| 4 | **Met**, independently supported | Zero missing and zero unexpected at M020; all 90 role/table cases passed there (`r-m020-comparison.txt`, `r-a1-0-start.txt`) |
| 5 | **Met** | The five mutation tests passed live at M020 (file 05) and at M080 (file 10) |
| 6 | **Met** | Files 05 and 10; the spec reviewer approved the YAML (§8.7) and the lock (§8.8) |
| 7 | **Met** | All named ledger, lock and scanner tests passed live at M020 (file 05) and at M080 (file 10) |
| 8 | **Met** | The composite-return test and the owner-transfer tests passed live at M020 (file 05) and at M080 (file 10) |
| 9 | **Ready, waiting for Step 10** | No reviewer has an open High or Medium. The box is the owner's to tick (§12.2) |
| 10 | **Met**, with the limit below | `neither=0` and `FATAL_during_startup=0` in every server run in the saved logs (`06-reconcile-result.txt`) |
| 11 | **Not met as written** | Deviation statement in §12.6; accepted by the owner on 2026-12-16 (§13.1) |

**Criterion 10, limit.** The script's counting part ran unchanged on saved logs, not on `docker logs`, so no root access was needed. It ran once per server start, because process IDs start again with each one. At stage M020 (13:39 to 14:15 UTC on 2026-12-15) it gives `authorized=1335 with_disconnection=1335 neither=0`. The log of the cluster on which GREEN first ran (2026-12-12) no longer exists, so that run itself is not covered. Runs after 15:56 UTC are not covered either.

**Why the full suite and C1 were run again.** The raw output of the earlier runs had not been saved, and `scripts/apply.py` and `tests/conftest.py` changed in §12.4. The catalog before and after is identical except for one line: the size of the empty table `users` went from 8192 to 0 bytes, because the tests truncate it. The server was not restarted (start time 2026-12-15 15:30:12 UTC).

### 12.4 Findings closed

| ID | Result |
|---|---|
| L-3 | **Fixed** in `check_owner_transfers`: `OWNER TO` is now found anywhere in a statement |
| L-7 | **Fixed** in the same function: a non-ASCII character outside quotes and comments is refused |
| R-1, N-1 | **Fixed** in `tests/conftest.py`: pytest stops before any test if `--tb=long`, `--tb=auto`, `-l` or `--full-trace` is in effect, from any source. Known limits: `--noconftest` or `--confcutdir`, combined with such an option, skips the check, and `--pdb` shows values when asked. Do not use them against the database |
| A-1 | **Closed** by the demonstration in §12.2 |
| A-2 | **Closed: cause found.** The three catalog rows were rewritten by the final reviewer's scripts (§11.1). `dos.py` (15:43 UTC) changed and restored two settings of `nexus_mailer`. `mut.py` (15:47 UTC) replaced and restored `mail_record_token` and `auth_consume_token`. That order matches the transaction IDs. The reviewer's catalog snapshots from before and after are identical, and the D2b review found all function bodies equal to the files |

RED: 12 failed, 203 passed (file 07). GREEN: 385 passed database-free (file 08), 841 passed live (file 10). All eight real migration files are still accepted. The scanner now also lets through two forms that PostgreSQL itself should reject as syntax errors (`OWNER TO nexus_migrator,<word>` and `OWNER TO ,…`; not run on a server). No grant, role, migration or ADR changed.

**Independent re-review.** A fresh Opus reviewer who wrote none of it confirmed **L-3 and L-7 closed, and R-1 and N-1 closed for the options named** (`task2-acceptance/12-REPORT-fix-re-review.md`). It compared the old and new checks on 400,000 random inputs and found no bypass in valid top-level `OWNER TO` statements. Its one new Low, the limits above, was handled as it proposed: the test's description was narrowed and the limits are recorded here. It used no database.

It also noted that the scanner accepts `CREATE SCHEMA … AUTHORIZATION nexus_app`, and `SET ROLE` outside a bracket, both before and after this change. These belong to SR-3 (§12.5). `nexus_migrator` has no `CREATE` on the database (`test_migrator_has_no_database_create`), so it cannot create a schema.

### 12.5 Findings and questions that stay open

"Recommended" is the controller's proposal. **When this table was written, none of these had been decided. The owner has since decided the items in §13.1;** the others are still open.

| Item | Recommended disposition | Owner and condition |
|---|---|---|
| L-6: the lock does not cover the lookup's arguments | Defer with O-1. The fix changes the spec lock | Project owner, when O-1 is decided |
| SR-3 and A-4: a migration can commit a bad grant or a planted function; the oracle finds it only afterwards | Accept for the prototype. For Phase 2, require the full privilege comparison inside the migration transaction. This is the same class as the accepted SEC-L4 limitation | Project owner; before the first Phase 2 migration |
| A-3: the SEC-L4 tests commit hostile objects and clean up afterwards; a hard kill could leave them | Accept for this disposable database. Later tests refuse to run until it is cleaned. Never run this suite against a shared database | Project owner |
| M060 and M070 have no bracket assertion (§8.5) | Amend the plan: the SEC-L4 gate replaces it here, and Phase 2 needs an equivalent gate. Adding the assertion needs a database rebuild | Project owner |
| `mail_prepare` takes the lease before it looks for the record (§11.4, 2) | Amend ADR-005: remove condition 5 from the claim; an event without a valid record is closed as `skipped`. The code and its test already do this | Project owner, with ADR-005 |
| `track_functions` is not set (§11.4, 3) | Defer to Phase 2 together with the monitoring it feeds; alone it changes nothing | Project owner; before the mailer is deployed |
| No separate spec and code-quality reviews for Tasks 3 to 8 and C1 (§11.4, 4) | Owner's choice: run them, or accept their absence. Until then parent criterion 8 stays **partly met** | Project owner |
| `mail_record_token` results that the ADR does not define (§11.4, 5) | Amend ADR-005 as proposed there | Project owner, with ADR-005 |
| Deviations 6 to 9 in §11.4 | Accept for the prototype | Project owner |
| §11.1 L-1: a runtime role can block later migrations | Accept for the prototype; the recovery is documented. Decide on rule 4 before Phase 2 | Project owner |
| §11.1 L-3: `current_send_event_id` is not unique and the tenant is not compared | Add a partial unique index in the real schema | Project owner, with ADR-005 |
| §10.4 L-5 and SC-4: the lookup ignores `token_expires_at` | Grant the column, with O-1 | Project owner, with O-1 |
| §9.2 L-4: a runtime role can change its own settings | Accept; check the role settings at application start | Project owner; Phase 2 |
| SR-5: `nexus_app` has no timeouts, although ADR-005 asks for 5 s | Defer to Phase 2 | Project owner, with OQ-30 |
| SR-6: the inviter need not be a member of the tenant | Design decision | Project owner, with ADR-005 |
| SC-2: the YAML header does not state its limit | Correct it at the next approved `spec/` change | Project owner |
| Infos: §10.4 I-1, I-2 and I-5; §11.1 I-1, I-2, I-4 and I-5; I-4 in §8.5; R-3, N-2 and N-3 in §8.11; CQ-6; the notes in §8.9 and §8.12; D8 items 1 to 5 | Accept for the prototype; carry §10.4 I-2 and §11.1 I-2 into the ADR-005 review | Project owner |
| ADR-005, including `auth_consume_token` | Stays **Proposed**. By the roadmap, accepting it is a separate decision after G2 | Project owner; before Phase 2 |
| OQ-22 | Stays **Open** | Gate G3 |
| OQ-30 | Stays **Open**; the prototype values are placeholders | Project owner; before Phase 2 exit |
| OQ-33, OQ-34 | Stay **Open**; experiments E1 and E2 were not run and are optional | Project owner, with ADR-005 |
| O-1: the lookup's name, argument and result type | Approve the form already built, `nexus.invitation_lookup(bytea)`, or name another | Project owner |

### 12.6 Criterion 11: deviation statement (accepted by the owner on 2026-12-16, §13.1)

> **Deviation from Task 2 plan §8, criterion 11.**
>
> 1. **Identity.** 11 of the 26 commits in `e48e079..4724b8c` (all from 2026-12-14, `b6223ae` to `4724b8c`) carry a personal Git identity instead of `G2 prototype <g2-prototype@localhost>`. The other 15 use the neutral identity.
> 2. **Later-task files.** Files of Tasks 3 to 8 exist in the working tree, uncommitted. They were written on 2026-12-15 under the owner's instruction to complete all remaining G2 tasks, while Step 10 was still open.
>
> The rest of the criterion holds: ADR-005 is Proposed and its file was last changed on 2026-12-12 at 15:04, before Task 2; the Task 2 commits are on `g2-task2` only; no remote is configured, so nothing was pushed.
>
> **Effect:** none on the database, the privileges or the test results. The personal identity would become visible if the repository were ever shared.
>
> **Proposed ruling:** accept both. Rewriting the 11 commits would change the hashes that this file cites.

### 12.7 Parent plan criteria and the G2 gate

**Parent plan §6:** criteria 1 to 7 are met; criterion 1 now rests on files 10 and 11. Criterion 8 stays **partly met**, because deviation 4 in §11.4 has neither a reason nor an owner ruling.

**The G2 gate is wider than this prototype.** [DEVELOPMENT_ROADMAP](../../docs/DEVELOPMENT_ROADMAP.md) also requires the following, and none of it was done as of 2026-12-16:

- ADR-003 accepted for its established decisions (its status is **Proposed**);
- ADR-004 accepted if its review criteria are met (its status is **Proposed**);
- `OQ-13`, `OQ-19` (initial), `OQ-23` and `OQ-25` answered (PROJECT_REQUIREMENTS shows no answer for any of them).

## 13. Owner decisions, independent task reviews and G2 status (2026-12-16)

**Later decisions and the current status: §14.** Where an earlier section differs from this one, this one applies; where §14 differs, §14 applies.

### 13.1 Owner decisions recorded

The project owner gave these decisions on 2026-12-16. "Check" says what was compared before the decision was recorded.

| Item | Decision | Check, and what stays open |
|---|---|---|
| Criterion 11 | Deviation in §12.6 accepted: the 11 commits with a personal identity, and the later-task files. Commit history and hashes are preserved | Nothing was committed or pushed |
| SR-3 and A-4 | Accepted for this prototype. **Condition:** Phase 2 must check privileges before commit | Condition recorded in the Task 2 plan (§13) and the roadmap (Phase 2) |
| A-3 | Accepted, because the prototype database is disposable | The limit in §12.5 stays: never run this suite against a shared database |
| L-6 | Deferred until O-1 is resolved | O-1 was resolved by the same set of decisions, so **L-6 is now due**. It is still open: the fix removes the `name_provisional` markers and changes the approved final-spec lock, so it needs a go-ahead and a spec review (§13.6) |
| M060 and M070 bracket assertion (§8.5; §11.4, 1) | The SEC-L4 gate replaces it. No rebuild | The gate does check schema `CREATE` before every commit (§8.13). Plan §3.5.2 and `migrations/000_constants.md` amended. Another migration tool needs an equivalent gate (roadmap, Phase 2) |
| `track_functions` (§11.4, 3) | Deferred to Phase 2, with its monitoring | Roadmap, Phase 2: before the mailer is deployed |
| `mail_prepare` lease order (§11.4, 2) | ADR-005 amended to the implemented order | §2.8.4.3 and §2.8.6.4, requirement 2. The Task 6 reviewer checked the first text against the SQL: correct, with two additions, which were made (A-1, A-2) |
| O-1 | `nexus.invitation_lookup(bytea)` approved as implemented | Compared with ADR-005 §2.4 by the controller, then independently by the Task 7 reviewer: it meets every control that a database function can meet. The rate limit, the uniform client response and the acceptance steps belong to the service and do not exist yet. The comment in M070 still says "placeholders", because the ledger locks that file's checksum. §10.4 L-5 stays open |

### 13.2 Independent reviews of Tasks 3 to 8 and C1

One fresh reviewer per item, none of whom had done any earlier work. Brief and reports: `evidence/independent-task-reviews/`. The reviewers worked from the files and the saved raw runs, without database access. The controller ran the checks in §13.3.

| Item | Specification | Code quality | High / Medium / Low |
|---|---|---|---|
| Task 3, guards | Approved with Lows | Approved with Lows | 0 / 0 / 3 |
| Task 4, RLS and grants | Approved with Lows | Approved with Lows | 0 / 0 / 5 |
| Task 5, pool reuse | Approved with Lows | Approved with Lows | 0 / 0 / 5 |
| Task 6, mail functions | Approved with Lows | Approved with Lows | 0 / 0 / 11 |
| Task 7, token consumption and lookup | Approved with Lows | Approved with Lows | 0 / 0 / 5 |
| Task 8, interleavings | Approved with Lows | Approved with Lows | 0 / 0 / 6 |
| C1, Celery, first review | **Not approved** | **Not approved** | 0 / 2 / 4 |
| C1, after the fix | Approved with Lows | Approved with Lows | 0 / 0 / 3 |

**Limit.** Parent plan §8, rule 2, asks for a specification reviewer *and* a separate code-quality reviewer per task. Here one reviewer gave both verdicts for each item, as the owner's instruction of 2026-12-16 arranged it.

### 13.3 C1: defects found, fixed and reviewed again

| Finding | Severity | Fix |
|---|---|---|
| M-1: the shutdown test also passed when the engine was never disposed, because a backend ends when its client exits. "Disposes its engine at shutdown" is a G2 criterion | **Medium** | The child records each connection that its pool closes. The test requires exactly one record per child, for the right backend |
| M-2: the context test also passed with session-level context, because each task overwrites the setting before reading it | **Medium** | The probe reads the setting before it sets it. The test requires it to be empty every time |
| L-1: the password guard of §12.4 was not active in C1 | Low | `pytest_configure` is now shared |
| L-2: a worker that started too slowly was left running | Low | It is stopped on failure, and the start limit is 120 s |

**Proof** (`c1-fix/`). Each rule was broken in a temporary copy, since deleted:

| Variant | Old tests (file 1) | New tests (file 2) |
|---|---|---|
| As written | 5 passed | 5 passed |
| Dispose handler removed | **5 passed** | 1 failed: `test_shutdown_disposes_engine` |
| Session-level context | **5 passed** | 1 failed: `test_tenant_context_per_task` |

Final suite on the final files: **5 passed** (file 3, with file hashes). The lifecycle code was correct before the fix; only the proof was missing. §10.1 and §12.1 cite the older C1 run, which did not prove disposal.

**Re-review.** A second fresh reviewer, who had done none of the earlier work, found **M-1, M-2, L-1 and L-2 closed** (`REPORT-C1-fix-re-review.md`). **Limit:** M-2 is closed for `app.tenant_id` only. `app.user_id` is always set to `''` and never read back, so a session-level setting of that one alone would still pass (new Low, A-1). The same reviewer approved the ADR-005 text of 2026-12-16 with three Lows. B-1 and B-3 were corrected as proposed, after that review; nobody has reviewed those last wording changes. B-2 is in §13.4.

**Other checks run**

- Database-free suite before any change: 385 passed. No file in `g2-db-security` that this suite tests has changed since, so the full live suite was **not** run again; file 10 (841 passed) still applies.
- Live catalog, read-only, before and after all C1 runs: identical to `11-catalog-after-c1.txt`. The server was not restarted.
- `pg_parameter_acl`: no rows (asked for by the Task 4 reviewer, T4-4).
- T7-3 confirmed: `auth_tokens` has no index on `user_id`. With sequential scans switched off, the planner still has to walk the whole primary key.

The other live checks that the reviewers listed are optional. They did not affect a verdict and were not run.

### 13.4 Open Lows from these reviews

No finding below shows a broken boundary. "Recommended" is the controller's proposal; none had been decided when this table was written. **Dispositions: §14.4.**

| Group | Findings | Recommended |
|---|---|---|
| Tests that would miss a future mistake; the code is correct by reading | Task 3 L-1; T4-1, T4-2, T4-4; T5-1 to T5-4; Task 6 T-1 to T-4; T7-4, T7-5; T8-1 to T8-5; C1 re-review A-1 | Accept for the prototype. Carry them into the Phase 2 test suite, which is written new |
| Phase 2 design | T7-3: a reset request with an unknown hash reads all of `auth_tokens`, without signing in. T7-2: invitation acceptance was never run end to end | Phase 2: return early when the hash is unknown, or index `user_id`; test acceptance with two callers at once |
| Purpose mismatch raises no alert (Task 6 S-1) | ADR §2.8.5.3 asks for `skip` **and** an alert. The functions return a plain `skip` | Amend the ADR, or add a distinct outcome in Phase 2 |
| ADR-005 §2.8.6.4 (re-review B-1, B-2) | Requirement 2 and the transition table do not describe the lock, read and update pattern of `mail_record_token`. Requirement 3 says that validity only moves to invalid, but no guard stops `nexus_app` from extending `invitations.expires_at` | Amend the ADR with the lock-wait rule of §10.2; name the exception in requirement 3, or add a guard in Phase 2 |
| ADR and TESTING disagree with each other (T8-6, Task 6 S-2) | After completion, `mail_record_token` returns `stale`, as §2.8.4.4 says. §2.8.5.2 and TESTING say `skip` | Change both to `stale` |
| Already recorded | T4-5 (§9.2 L-2), T7-1 (§10.4 L-5), Task 6 S-4 (§11.1 L-3); Task 6 S-3 is decided in §13.1 | As in §12.5 |
| Celery approval (C1 L-4) | The parent plan still says that `celery` is not approved for use. The records show approval to lock the version, and a request to build C1 | The owner confirms it |

### 13.5 Deviations added to the record

These come from the reviews and were not listed before. Each has a proposed amendment or a reason.

| Deviation | Reason or proposed amendment |
|---|---|
| `sessions:insert_initial_state` is in no ADR guard table (Task 3 L-3) | Proposed: add it to the guard table in ADR-005 |
| `current_send_event_id` may change alone, although §2.8.5.5 says that the three send fields change only together (Task 3 L-2) | The SQL comment gives the reason. Proposed: correct the ADR wording |
| M050 gives no stated reason for `DELETE` on `tasks`, as §2.8.8.4 requires (T4-3) | `tasks` is a provisional stand-in (T-8, §8.5). The applied file's checksum is locked |
| No test reads `pg_parameter_acl` (parent plan §4; T4-4) | Checked by hand: no rows (§13.3) |
| Initial dispatch in the test helper is a plain `UPDATE`, not `FOR UPDATE SKIP LOCKED` (T8-4) | The relay process is outside the prototype (parent plan §7). Phase 2 |
| Two interleavings named in TESTING §10 are missing (T8-3) | The parent plan's Task 8 table does not list them. Phase 2 |
| The C1 probe uses an engine connection and a direct `set_config`, not a `Session` with the `after_begin` hook (C1 L-3) | Parent plan, C1 step 3, allows it. The hook on a synchronous worker `Session` is **not shown** by this prototype. Phase 2 |
| Purpose mismatch without an alert; `stale` after completion | §13.4 |

**Correction to §9.1.** "For every transaction" means the paths tested there: commit, rollback and pre-ping reconnect. Savepoints were not tested on PostgreSQL.

### 13.6 Open questions

| Item | State | What a decision needs |
|---|---|---|
| OQ-22 | **Open**, gate G3 | Not covered by this prototype |
| OQ-30 | **Open**, before Phase 2 exit | The prototype values are placeholders |
| OQ-33: RLS on `users` and `tenants` | **Open** | Whether the added protection against accidental disclosure across tenants is worth another `SECURITY DEFINER` function for sign-in. It needs: (1) evidence for sign-in, registration uniqueness, member lists, `myTenants` and invitations to existing users under such policies. ADR §2.8.8.3 says that it needs the G2 prototype, and experiment E1 was not run; (2) the name and result of the sign-in function; (3) a timing choice, because adding it after Phase 2 changes sign-in and tenant resolution |
| OQ-34: a function to consume invitations | **Open** | Whether invitations should follow the `auth_consume_token` pattern. It needs: (1) the decision on `auth_consume_token` itself, taken with ADR-005; (2) whether the function also sets the tenant context and creates the membership, or only marks the invitation; (3) whether the lookup then still needs the hash. Experiment E2 was not run. T7-2 and §10.4 L-5 belong to the same decision |
| L-6 | **Due** | A go-ahead to change `spec/privileges.yaml`, its lock and the related tests, followed by a spec review. No database change |
| Items in §12.5 that §13.1 does not name | **Open**; recommendations unchanged | The owner accepts them or chooses otherwise |

### 13.7 Acceptance status

**Task 2 (plan §8).** Criteria 1 to 8 and 10: **Met** (§12.3; no new evidence against them). Criterion 11: **closed by an accepted deviation**, not met as written. ADR-005 is still Proposed. Its text was unchanged throughout Task 2 and was amended on 2026-12-16 by the owner's decision. Criterion 9: no reviewer has an open High or Medium, but **Step 10 is still for the owner to close**. The remaining Task 2 items are L-6, SR-5, SR-6, SC-2 and the Infos in §12.5.

**Prototype (parent plan §6).**

| # | Status |
|---|---|
| 1 | **Met**: file 10 for Tasks 1 to 8; `c1-fix/3-final-suite.txt` for C1 |
| 2, 3, 5, 7 | **Met**, as in §11.3 and §12.7 |
| 4 | **Met** at rule level: the Task 3 reviewer found a rejecting and a permitting test for all 37 guard rules. One branch of one rule is not isolated (Task 3 L-1) |
| 6 | **Met** for the plan's Task 8 table. Two tests could pass without testing anything if the host stalled for more than 2 s (T8-5) |
| 8 | **Partly met.** The missing reviews are done, and the deviations in §11.4 and §13.5 have a decision, a proposed amendment or a reason, with one exception: one session implemented Tasks 3 to 8 and C1 instead of a fresh implementer per task (parent plan §8, rule 2). No reason was recorded, and the owner has not ruled on it |

**Overall G2 gate: separate from the prototype, and not passed.** Accepting the prototype does not pass G2. The roadmap also requires:

| Blocker | State on 2026-12-16 |
|---|---|
| ADR-003, established decisions without §2.9 | **Proposed**; not approved here |
| ADR-004, "if its review criteria are met" | **Proposed**; not approved here. ADR-004 states no review criteria, so the owner must first say what they are |
| `OQ-13`: operator access to tenant data | **Open** |
| `OQ-19` (initial): audit log content, retention and visibility | **Open** |
| `OQ-23`: password hashing library and breached-password check | **Open** |
| `OQ-25`: development mail sink | **Open** |

ADR-005 acceptance, including `auth_consume_token`, is a further decision after G2. ADR-005 stays **Proposed**.

## 14. Closure decisions, dispositions and remaining blockers (2026-12-16)

**Final acceptance and the current status: §15.** Where an earlier section differs from this one, this one applies; where §15 differs, §15 applies.

### 14.1 Owner decisions

| Decision | Result |
|---|---|
| Task 2, Step 10: closure approved, provided every remaining Low in §12.5 and §13.4 has a disposition, a rationale and any Phase 2 condition | Register in §14.4. The owner set this condition; the controller wrote the individual dispositions, following the recommendations in §12.5 and §13.4 |
| L-6: fix now, with the smallest change and an independent review | Done, §14.2 |
| One implementation session for Tasks 3 to 8 and C1 | **Accepted process deviation.** One session implemented all seven items. They did **not** have separate implementers, as parent plan §8, rule 2, requires. Reviewers who had done none of that work reviewed each item (§13.2), and the privileged SQL also had security reviews (§9.2, §10.4, §11.1) |
| Celery 5.7.0: approved for the prototype, subject to confirmation of version, compatibility and C1 evidence | Confirmed, §14.3 |

**Review deviation: one reviewer per item instead of two.** Parent plan §8, rule 2, requires a fresh specification reviewer and a fresh code-quality reviewer for each task. Tasks 3 to 8 each had **one** reviewer, who gave two separate verdicts. This does **not** comply with the rule as written. It is recorded as a deviation, which the owner's instruction of 2026-12-16 allows, for these reasons:

- Both kinds of check were done and reported separately, against a brief that asked for both.
- Every reviewer was independent of the implementation and of the other reviewers.
- Tasks 3, 4, 6 and 7 also had a separate security review, and the final SQL review (§11.1) covered all the SQL.
- C1, the only item with Medium findings, had one full review and a second independent reviewer for the fixes, who gave both verdicts on them. This is not the two-reviewer arrangement of rule 2 either.

**What is lost:** a separate second reading for specification and code quality on every item. The gap is widest for Tasks 5 and 8, which had no separate security review; they contain test code only, and their findings were Low or Info. **Condition P2-12:** Phase 2 follows rule 2 as written, or changes it in advance.

### 14.2 L-6: the lookup's signature is now locked

| Item | Result |
|---|---|
| Change | The two `name_provisional: O-1` markers were removed from `spec/privileges.yaml`. `tests/privspec.py` and all migrations are unchanged |
| Lock | `b3905696…e7dd` is now `ff563717f4044faf58633c9b23cd6d53e9b28ab079e428107b03f3b30c8123ba`. Two name-free contract lines were replaced by three normal lines: the function with `bytea`, its `EXECUTE` entry, and the result type |
| Privileges | Unchanged: the expected entries of all nine stages, 943 in total, are identical before and after |
| SC-2 | The YAML header now states the scope of "complete". It is a comment and does not affect the lock |
| Tests | Seven new cases: the approved signature, and a rename, another argument type, an extra argument, no argument or a new marker each change the lock. The nine cases for the marker mechanism were kept; they now set the markers themselves |
| RED | 16 failed, 88 passed (`evidence/l6-lock/1-red.txt`) |
| GREEN | 392 passed, database-free (file 3); 241 passed live, `test_privileges.py` only, because it tests the changed entries (file 4). The catalog is unchanged except for the size of the empty table `users` (file 9, compared with `11-catalog-after-c1.txt`) |
| Review | A fresh reviewer, who had done none of the earlier work, ran 38 mutations of the lookup, all of which change the new lock; on the old spec, 11 did not. First verdict: approved with one Low (F-1: the stage in a provisional contract line was no longer tested, a gap that this change had caused). F-1 and three Infos were fixed: 394 passed, database-free (file 7). Final verdicts: specification **Approved**, code quality **Approved**; L-6 and SC-2 **closed** (`REPORT-l6-review.md`). The changes after the live run (file 4) are two database-free test cases, a docstring, a duplicate assertion and a comment |

The rest of the live suite was not run again. `test_rls.py` and `test_mail_functions.py` also read `privileges.yaml`, but only its `tables` section, which is unchanged.

### 14.3 Celery 5.7.0

| Condition | Evidence |
|---|---|
| Exact version | `celery==5.7.0` in `prototypes/g2-celery-engine/pyproject.toml`; the same version with hashes in `g2-db-security/uv.lock`; the same version installed. With it: kombu 5.7.0, billiard 4.3.2, vine 5.1.0 |
| Lock consistent | `uv lock --check`: nothing to change. `g2-db-security/pyproject.toml` names `celery` without a version, so the lock file is what fixes it there. Its outdated comment was corrected |
| Compatibility | The package declares Python >= 3.10 and lists 3.14. `uv pip check`: all 26 installed packages are compatible. The tests ran on Python 3.14.10 with SQLAlchemy 2.1.10 and psycopg 3.3.10 |
| Saved output | `evidence/closure-audit/uv-checks.txt` |
| C1 evidence | 5 passed on the final files (`independent-task-reviews/c1-fix/3-final-suite.txt`); both Mediums closed by re-review (§13.3) |

**Order.** C1 was built on 2026-12-15 at the owner's request, before this explicit approval. The plan makes C1 depend on the approval, so this is a deviation; the approval of 2026-12-16 covers it.

**Limits.** The approval covers this prototype. Not tested: the Redis transport, Celery with Redis 8.2 (gate G1), and the production Python version 3.14.11 (OQ-21).

### 14.4 Disposition register

**Fixed:** changed and reviewed. **Accepted:** stays as it is in this prototype. **Phase 2:** must be done there; the condition is in §14.5. **ADR-005:** must be settled before ADR-005 is accepted; the condition is in §14.5. Nothing here is closed without a reason.

**Items from §12.5**

| Item | Disposition | Rationale | Condition |
|---|---|---|---|
| L-6 | **Fixed** | §14.2 | None |
| SC-2 | **Fixed** | §14.2; the other half is in §8.5 | None |
| SR-3, A-4 | **Accepted** (owner) | Only a trusted migration author can do this, and the oracle finds it after the commit | P2-1 |
| A-3 | **Accepted** (owner) | Disposable database; later tests refuse to run until it is cleaned | P2-2 |
| M060 and M070 assertion | **Accepted** (owner) | The SEC-L4 gate replaces it | P2-1 |
| `mail_prepare` lease order | **Fixed** (owner): ADR-005 amended | §14.6 | None |
| `track_functions` | **Phase 2** (owner) | The setting does nothing without its monitoring | P2-3 |
| Missing task reviews | **Done**, with the deviation in §14.1 | §13.2 | P2-12 |
| `mail_record_token` results that the ADR does not define (§11.4, 5) | **ADR-005** | Both cases store nothing and allow no send | A5-1 |
| §11.4, 6: one database for many sessions | **Accepted** | A rebuild needs a restart that the owner approves; tables are truncated between tests | None |
| §11.4, 7: lease boundary set directly | **Accepted** | Exact at the boundary; other tests wait for a real expiry | None |
| §11.4, 8: roles and policies are not in the YAML | **Accepted** | `test_roles.py` and `test_rls.py` check them exactly | P2-1 covers roles and policies too |
| §11.4, 9: operator cancellation tested as superuser | **Accepted** | It is a runbook path, not an application path | P2-4 |
| §11.1 L-1: a runtime role can block later migrations | **Accepted** | Availability only; it grants nothing; the recovery is documented | P2-1: decide on rule 4 |
| §11.1 L-3 and Task 6 S-4: send event not unique, tenant not compared | **ADR-005** | Two links fail closed. An event linked across tenants reaches only that invitation's own invitee | A5-2 |
| §10.4 L-5, SC-4 and T7-1: the lookup ignores `token_expires_at` | **Accepted**, as part of the O-1 approval "as implemented" | The lookup only informs. ADR §2.8.2 f makes acceptance check that column | P2-5, A5-3 |
| §9.2 L-4: a role can change its own settings and password | **Accepted** | PostgreSQL has no simple revoke | P2-6 |
| SR-5: no timeouts for `nexus_app` | **Phase 2** | Availability only; the values belong to OQ-30 | P2-6 |
| SR-6: the inviter need not be a member | **ADR-005** | A design choice. It gives no access to data | A5-2 |

**Items from §13.4 and the task reviews**

| Item | Disposition | Rationale | Condition |
|---|---|---|---|
| Task 3 L-1: absolute session expiry not isolated | **Accepted** | Correct by reading; a fault would only block clean-up | P2-7 |
| Task 3 L-2: the send event may change alone | **ADR-005** | The trigger cannot require all three values to differ, because a resend may use the same key. Effect: a resend that forgets to renew `token_expires_at` is accepted, and no test pins this | A5-4, P2-7 |
| Task 3 L-3: `sessions:insert_initial_state` is not in the ADR | **ADR-005** | Stricter than the ADR; recorded in §13.5 | A5-4 |
| T4-1, T4-2: two RLS assertions prove nothing | **Accepted** | Exact catalog tests cover both rules | P2-7 |
| T4-3: no stated reason for `DELETE` on `tasks` | **Accepted** | Provisional table; the file's checksum is locked | P2-8 |
| T4-4: no test of `pg_parameter_acl` | **Accepted** | Checked by hand: no rows (§13.3) | P2-7 |
| T4-5 (§9.2 L-2): `tenant_isolation` also applies to function owners | **Accepted** | Not reachable: every M060 query on `invitations` filters on the send event | A5-4 |
| T5-1 and C1 re-review A-1: carry-over of `app.user_id` not tested | **Accepted** | Correct by reading; the same rule is tested for `app.tenant_id` | P2-7 |
| T5-2, T5-3: absent values, and a failed transaction followed by no tenant | **Accepted** | Correct by reading | P2-7 |
| T5-4: connection arguments can override the role check | **Accepted** | Test helper; no caller does it, and it would still need the other role's password | P2-7 |
| T5-5: "every transaction" was too wide | **Fixed** in the record | Corrected in §13.5; savepoints were not tested | P2-7 |
| Task 6 S-1: no alert on a purpose mismatch | **ADR-005** | Fails closed: no mail is sent | A5-1, P2-3 |
| Task 6 S-2 and T8-6: `stale` or `skip` after completion | **ADR-005** | Nothing is sent either way; the documents disagree | A5-1 |
| Task 6 S-3: call monitoring | As `track_functions` above | | P2-3 |
| Task 6 T-1 to T-4: claim after completion, other purposes, record check, limits | **Accepted** | Correct by reading. A fault in T-1 would raise an error, and one in T-3 or T-4 would stop mail. A fault in T-2 (completion of reset and invitation mail) would leave the event open, so the same mail, with the same token, could be sent again up to the limits | P2-7 |
| Task 6 A-1 and re-review B-1: requirement 2 does not describe `mail_record_token` | **ADR-005** | The SQL is right; changing it to match would bring back the lock-wait defect (§10.4 M-1) | A5-5 |
| Task 6 A-2, re-review B-3 | **Fixed**: ADR-005 text | §14.6 | None |
| Re-review B-2: `invitations.expires_at` can be extended | **ADR-005** | Acceptance must check `token_expires_at`, which is fixed for each send | A5-3 |
| Task 6 R-1: outdated records | **Fixed** | §12 to §14 and the plan were updated | None |
| T7-2: invitation acceptance never run end to end | **Phase 2** | Deviation from parent plan §7, which includes the conditional update by `nexus_app`. It was not built or tested; no reason was recorded at the time. The columns, grants and guards it needs exist and are tested one by one, but a fault that blocks acceptance as a whole would not be noticed before Phase 2 | P2-5 |
| T7-3: an unknown reset hash reads all of `auth_tokens` | **Accepted**; **Phase 2** | Availability only; the prototype table is nearly empty and has no public caller. Deviation from ADR §2.8.8.2 ("one indexed lookup either way") | P2-9, A5-5 |
| T7-4, T7-5: supersession during consumption, and the lock order | **Accepted** | Correct by reading; a deadlock is retried (ADR §2.8.6.4, 5) | P2-7 |
| T8-1 to T8-3: four orders not forced (lock order of `mail_mark_sent`; resend during `mail_record_token`; supersession between claim and record check; contended claim under REPEATABLE READ) | **Accepted** | Correct by reading. A later fault in T8-1 could cause a deadlock, a lost report and a second email; in T8-2, a wrong hash on the new send, so that mail is refused. T8-3 is a deviation from TESTING §10 (§13.5); the plan's Task 8 table does not list it | P2-7 |
| T8-4: simplified initial dispatch | **Phase 2** | The relay process is outside the prototype | P2-10 |
| T8-5: two expiry tests depend on the host's speed | **Accepted** | They fail to test only if the host stalls for more than 2 s. `test_reclaim_during_record_token` does check its start state | P2-7 |
| C1 L-3: no `Session` with `after_begin` in the worker | **Phase 2** | The plan allows the simpler form | P2-11 |
| C1 L-4: Celery approval | **Fixed** | §14.3 | None |
| L-6 review F-1 | **Fixed** | §14.2 | None |
| §10.4 L-4, Task 6 I-1, Task 8 I-1: the claim's clock can be as old as its lock wait | **Accepted** | Safe: `mail_record_token` then returns `stale`. The comment in M060 says "at most lock_timeout", but the mailer can change that setting; the file's checksum is locked | A5-5 |
| C1 re-review A-2, B-5: records of the fix | **Fixed** | §13.3, §14.6 | None |
| C1 re-review B-4: the same-transaction rule is not enforced by the database | **Accepted** | Stated in ADR §2.8.4.3 as an obligation of the application | P2-7 |
| T7-11, Task 6 I-5 and I-6 | As the M060 and M070 assertion, and the undefined `mail_record_token` results, above | | P2-1, A5-1 |
| §8.7 CQ-5, CQ-7, SC-5, SC-6, SR-7, SR-8; open Infos of §8.8; §9.2: a transaction open for 7 days | **Accepted** | By design, covered by other tests, or limited to the disposable test tooling; reasons in those sections | None |

**Infos: accepted for this prototype.** None breaks a boundary.

| Group | Rationale | Condition |
|---|---|---|
| §10.4 I-2, Task 3 I-1, T4-6: the inserter chooses `created_at`, `attempts` and `last_error` | Affects only the caller's own events | A5-4 |
| §11.1 I-1, Task 6 I-3: no `user_id` for invitations | Needed so that retries derive the same token | A5-1 |
| §11.1 I-2, T7-8: a reset token from a transaction still open | The same as a request made just after the reset | A5-5 |
| §10.4 I-1 and I-6, T7-7: errors instead of a uniform result; lock before update | I-1: no extra access. I-6 and T7-7: needed for the lock-wait rule | A5-5 |
| §10.4 I-5, Task 6 I-4: no length limit on `p_worker_id` | The mailer is trusted with its own rows | P2-3 |
| §11.1 I-5: large objects | PostgreSQL default | P2-6 |
| §11.1 I-4: untested `ORDER BY` | The same as T7-5 | P2-7 |
| §8.5 I-4: a provider message ID with a space is refused | Depends on the provider (OQ-08) | P2-3 |
| Task 3 I-2 (an expired invitation can be extended) | Same as B-2 | A5-3 |
| Task 3 I-4 (database clock needed), I-3 (write-once only after completion) | No current path to misuse | A5-4 |
| Task 3 I-5, I-6; T4-7; T5-6 to T5-8; T7-6, T7-10; Task 6 I-2; Task 8 I-3, I-5; C1 I-3; C1 re-review A-3 | Fail closed, retryable, or not in the plan's tables. T4-7 and T5-6 are in TESTING §5 and were not built | P2-7, P2-11 |
| T5-9, T7-9, Task 8 I-2, I-4, I-6; C1 I-1, I-2, I-4, I-5 | Test style, merged tests, or raw RED output that was not saved; no effect on a result | None |
| L-6 review F-5: the YAML names an open item O-2 (guard function names) that is recorded nowhere else | The names follow the parent plan and are locked. The comment can go at the next `spec/` change | None |
| R-3, N-2, N-3, CQ-6; the notes in §8.9 and §8.12; D8 items 1 to 5 | Test tooling that is discarded with the prototype | None |

### 14.5 Conditions carried forward

The P2 conditions are also in [DEVELOPMENT_ROADMAP](../../docs/DEVELOPMENT_ROADMAP.md), Phase 2. The roadmap only points to the A5 conditions here, so this file must be kept until ADR-005 is decided.

| ID | Phase 2 must |
|---|---|
| P2-1 | Compare the list of objects, privileges, owners, `SECURITY DEFINER` flags, role attributes, RLS flags, policies and triggers with the specification inside the migration transaction, before commit, and roll back on any difference. Any tool that transfers ownership has an equivalent of the SEC-L4 gate. Decide whether rule 4 applies to roles that cannot create a schema, and whether to refuse indexes and statistics that depend on user-defined functions (§8.13) |
| P2-2 | Never run tests that plant hostile objects against a shared database |
| P2-3 | Before the mailer is deployed: `track_functions = 'pl'` with its monitoring and alert; an alert on a purpose mismatch; a length limit on the worker ID; the message ID rule checked against the chosen provider |
| P2-4 | Run the operator cancellation as a role that is not a superuser |
| P2-5 | Test invitation acceptance end to end, with two callers at once. Acceptance checks `token_expires_at` and repeats every check; the client gets one uniform response |
| P2-6 | Set timeouts for `nexus_app`; check role settings at application start; review default rights such as large objects; enforce the reserved-slug list, which the database does not enforce |
| P2-7 | Cover the test gaps listed in §14.4 in the new test suite; a check that every new column of a guarded table has a guard decision |
| P2-8 | State the reason for every `DELETE` grant on a tenant table in its migration |
| P2-9 | Before password reset is public: an unknown reset hash must not read the whole table (return early, or index `user_id`), with a query plan as proof |
| P2-10 | Test the relay's initial dispatch with `FOR UPDATE SKIP LOCKED` and two relays |
| P2-11 | Test the `after_begin` hook on a synchronous worker `Session` |
| P2-12 | Use a fresh implementer and two reviewers per task, or change that rule in advance |

| ID | Before ADR-005 is accepted |
|---|---|
| A5-1 | Define the results of `mail_record_token` for a wrong hash length, the attempt limit, a purpose mismatch (with or without an alert) and a completed event. Align §2.8.5.2, §2.8.4.4 and TESTING. Correct `user_id` for invitations in §2.8.2 b and §2.8.3 |
| A5-2 | Decide on a unique send event, a tenant comparison, and whether an inviter must be a member |
| A5-3 | Decide on `token_expires_at` in the lookup, and on a guard for `invitations.expires_at` (requirement 3). Also define what the Task 7 review found undefined: clearing the hash on acceptance, comparison of emails, a suspended tenant, a disabled user |
| A5-4 | Update the guard and policy tables with the rules as built (§9.4, §13.5), including a guard on event inserts. Add the ledger schema `nexus_meta` (D-X1, §8.5) and, in DATABASE_DESIGN, `users` without `updated_at` (D7). State that guarded timestamps must use the database clock |
| A5-5 | State the lock-wait rule, and describe the lock, read and update pattern in §2.8.6.4 and §2.8.8.2. Correct "one indexed lookup either way" (T7-3). State which failures raise an error instead of the uniform result (§10.4 I-1), and that a reset token from a transaction still open stays valid (T7-8). Decide whether risk 2 (§5) is closed: savepoints were not tested |

### 14.6 ADR-005 wording re-review

The wording of 2026-12-16 had been changed after its approval (§13.3). A fresh reviewer compared every changed sentence with the SQL and the rest of the ADR: approved with Lows, with exact replacement text (W-1 to W-8). All eight were applied word for word. The same reviewer confirmed them, corrected one of its own texts (W-9, W-10) and confirmed the final file: **wording Approved, nothing open on the text** (`evidence/adr-005-wording/`, with diffs and the final hash `beaf1bf1…c2b6`). This approves the wording, not the ADR. The reviewer also confirmed that the text stays within the owner's decision. B-2 is marked in the ADR as open (A5-3).

ADR-005 stays **Proposed**. Its approval needs the G2 gate, conditions A5-1 to A5-5, and a separate decision by the owner.

### 14.7 Status

**Task 2 (plan §8): Step 10 is closed**, by the owner's decision and on the condition in §14.1.

| Criteria | Status |
|---|---|
| 1 to 8 and 10 | **Met** (§12.3). For 6, the lock changed on 2026-12-16, and a specification reviewer approved it (§14.2) |
| 9 | **Met**: the specification, code-quality and security reviewers have no open High or Medium after the fix rounds (§8.8, §8.9, §12.2). SR-1 (Medium) is closed with Step 10: the independent M020 review it required is done. The SEC-L4 Medium is the owner's accepted risk (§8.13) |
| 11 | **Not met as written; deviation accepted** by the owner (§13.1). ADR-005 was unchanged during Task 2; its text was amended on 2026-12-16 by the owner's decision and it is still Proposed |

**Prototype (parent plan §6).** Criteria 1 to 7: **Met** (§13.7). For criterion 1, the database-free suite is now 394 passed, and the live count of 841 is from before the L-6 tests. Criterion 8: **Met** after the corrections of the independent closure audit (§14.8).

**Remaining blockers**

| Scope | Blocker |
|---|---|
| Prototype | The owner's final acceptance. *Given on 2026-12-17: §15* |
| Overall G2 gate | ADR-003 (Proposed); ADR-004 (Proposed, and it states no review criteria); `OQ-13`, `OQ-19` (initial), `OQ-23` and `OQ-25` (Open) |
| ADR-005 (after G2) | The G2 gate; A5-1 to A5-5; `auth_consume_token`; the owner's decision |

OQ-22 (gate G3), OQ-30 (Phase 2 exit), OQ-33 and OQ-34 stay **Open** (§13.6).

### 14.8 Independent closure audit

A fresh auditor, who had done no implementation, review or record keeping, checked §14 against the source findings, the raw files, the plans, the roadmap and the ADR (`evidence/closure-audit/REPORT-closure-audit.md`). First result: no High, 2 Medium, 11 Low and 5 Info, all in the records and none in the SQL. Every Low in §12.5 and §13.4 had a disposition, but two rationales understated their risk (M-1), and some deviations had no valid reason (M-2), so criterion 8 was **not met yet**.

All the corrections were applied with the auditor's text, with small additions. The same auditor then confirmed them: M-1, M-2, L-1 to L-11 and I-1 to I-5 are **closed**, criterion 8 is **met**, and the owner's condition for Step 10 is **fully satisfied**. It raised one new Info (N-1: four small test gaps were not named in the roadmap's P2-7), which was added there. The audit judges the records only. It is not the owner's final acceptance.

## 15. Final acceptance record (2026-12-17)

**The G2 prototype is ACCEPTED by the project owner.** This section is the current status. Where an earlier section differs, this one applies. The decision is saved word for word in `evidence/final-acceptance/OWNER-DECISION.md`.

### 15.1 Decision

| # | Item | Result |
|---|---|---|
| 1 | G2 prototype | **ACCEPTED**, based on the completed closure audit (§14.8) and the eight prototype criteria (parent plan §6), all **Met** (§14.7) |
| 2 | Task 2, Step 10 | **CLOSED** (closed 2026-12-16, §14.7; confirmed here) |
| 3 | Task 2, criterion 11 | **Accepted documented deviation. Not met as originally written** (§12.6, §13.1) |
| 4 | Process deviations: one implementation session for Tasks 3 to 8 and C1, and one reviewer per item instead of two | **Accepted as documented** (§14.1). Parent plan §8, rule 2, was not followed as written. What was lost stays on record, and P2-12 still applies |
| 5 | Remaining Low findings and Phase 2 conditions | **Unchanged.** Every disposition in §14.4 and every condition in §14.5 (P2-1 to P2-12, A5-1 to A5-5) stays in force. Acceptance closes none of them |

**What was accepted:** the working tree on top of `4724b8c` (branch `g2-task2`) and the companion item C1 in `prototypes/g2-celery-engine`. M030 to M080, their tests and the later fixes are still uncommitted. The note on criterion 1 in §14.7 still applies: the full live run (841 passed) is from before the L-6 tests.

### 15.2 What this acceptance does not cover

It applies **only** to the G2 prototype.

| Item | State after this decision |
|---|---|
| Overall G2 roadmap gate | **OPEN, not passed** |
| ADR-003, ADR-004 | **Proposed**, not approved. Both block G2; ADR-004 still states no review criteria |
| ADR-005, including `auth_consume_token` | **Proposed**, not approved. A separate decision after G2, with A5-1 to A5-5 settled first |
| `OQ-13`, `OQ-19` (initial), `OQ-23`, `OQ-25` | **Open**, gate G2 |
| `OQ-22` | **Open**, gate G3 |
| `OQ-30` | **Open**, before Phase 2 exit |
| `OQ-33`, `OQ-34` | **Open** (§13.6) |
| All other open questions | Unchanged, at the gates in PROJECT_REQUIREMENTS |
| Celery and Redis | Celery 5.7.0 is approved for this prototype only. **Not tested:** the Redis transport, and Celery with Redis 8.2 (gate G1) (§14.3) |
| Production Python | **Not tested:** 3.14.11 (`OQ-21`). All runs used 3.14.10 (§1, §14.3) |

**Keep this file and `evidence/`.** Parent plan §8, rule 5, lets the prototype be archived or deleted after acceptance, but the roadmap points to the A5 conditions here, so they are needed until ADR-005 is decided (§14.5).

### 15.3 State when recorded

Only records changed: this file, `evidence/final-acceptance/OWNER-DECISION.md` and `evidence/SHA256SUMS`. No implementation, specification, test, plan, roadmap or ADR file was changed, and nothing was committed or pushed. The tests were not run again.

The database was only read: the catalog snapshot (`09-snapshot.py`, a read-only session as `nexus_migrator`), taken before and after this edit, is identical to `evidence/l6-lock/9-catalog-after-live-oracle.txt`. It covers the catalog, the migration ledger and table sizes, not row contents.
