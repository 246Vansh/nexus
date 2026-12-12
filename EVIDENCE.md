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
