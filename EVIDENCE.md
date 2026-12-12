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

Summary: `90 passed in 3.02s`

## 4. Accepted residuals (security review, Phase B)
- L3: temp-file pre-hardening handle race. It requires a local attacker, as another principal, to win a race on a random temp name; the ACL is verified before any secret is written.
- L4: the allowed principal is derived from environment variables (single local account here).
- L5: `check_segments` ignores string literals and dollar quotes; the server rejects CREATE DATABASE inside an implicit transaction anyway, so this fails safe.
- Role settings are stored without `IN DATABASE` scope (roles cannot connect to other databases).
- template0 keeps PUBLIC CONNECT (`datallowconn = false`); the revoke is deferred to the Task 2 bootstrap rebuild.
- Role settings are user-overridable defaults, not a privilege boundary.
- Login roles can change their own password (PostgreSQL cannot revoke this).
- `.gitignore` ignores `.env*` (except `.env.example`), covering any `.env.tmp-<hex>` file left by a hard-killed gen_env.
