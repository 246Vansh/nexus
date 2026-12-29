# Developer Onboarding

How to run Nexus locally and pass the checks. What may be built, and when, is in the
[roadmap](DEVELOPMENT_ROADMAP.md). The repository has the empty foundation of Phase 1 and
the database bootstrap of Phase 2, which is not complete. There are no features yet, and migrations are
on hold (§2).

## 1. What you need

| Tool | Version | Needed for |
|---|---|---|
| Docker with Compose v2 | current | Running everything |
| uv | 0.14.0 | Backend work. It installs Python 3.14.11 |
| Node.js | 26.15.1 | Frontend work |
| pnpm | 12.30.1 | Frontend work |

**On Windows, run the backend in WSL or a container.** Psycopg's async mode does not work with the
default Windows event loop, so `backend/uv.lock` is for Linux only. WSL also stops when it is idle,
and running containers stop with it: keep a WSL terminal open.

## 2. Run the stack

```bash
cp .env.example .env      # then set five different passwords, each with: openssl rand -hex 24
docker compose up --build --wait
```

Open <http://localhost:3000>. This is the only published port. The frontend server serves the page
and forwards `/auth/*` and `/graphql` to the API, so the browser sees one origin, as in production.

```bash
curl http://localhost:3000/graphql -H 'content-type: application/json' -d '{"query":"{ ping }"}'
docker compose logs -f api worker
docker compose down       # stops and removes the containers; the local database is kept
```

`bootstrap` runs once and exits; that is normal. It creates the database roles
and schemas of [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.1 on the first start. On
later starts it only checks them: if anything differs, it lists the differences, changes nothing and
the stack does not start (`docker compose logs bootstrap`).

- **Updating from Phase 1:** keep your `POSTGRES_PASSWORD` and add the four `NEXUS_*_PASSWORD` values.
  Your database is kept, including the old `public.alembic_version` table, which is no longer used.
  *Decided on 2026-12-28, not yet implemented:* `bootstrap` will refuse a database that still has this
  table (D-11b, [owner decisions](decisions/P2-1-CONSOLIDATED-OWNER-DECISIONS.md) §5.7.2).
- **Extra database roles:** *decided on 2026-12-28, not yet implemented:* `bootstrap` will refuse every
  role that it does not expect, including an additional superuser (D-11a, same document, §5.7.1).
- **Keeping or copying the local database:** *decided on 2026-12-28 and 2026-12-29, not yet implemented:*
  a volume that you keep stays usable only together with a record that is stored outside it. `bootstrap`
  will refuse a restored, copied or replaced volume, and a missing or damaged record. It never creates
  the record again for an existing database (same document, §5.7.4).
- **Your present local database will not be accepted** once this is implemented: it has no such record and
  lacks a default privilege that `bootstrap` will require. This does not authorize you to delete or
  recreate it.
- **Do not delete an existing local database.** `docker compose down -v` removes its volume and all its
  data. This is not a routine step and is not currently authorized. It requires an explicitly approved
  data-preservation/backup plan beforehand (same document, §5.7.4).
- **Changing a password:** PostgreSQL sets the administrator's password only when it creates the
  volume, and `bootstrap` never resets a role's password. Changing one only in `.env` therefore does not
  change it in an existing database, and the two no longer match. If you have done so, put the previous
  value back in `.env`. Do not delete the volume to change a password. No other procedure is documented yet.

**Migrations are on hold on your machine,** `0001` included: `migrate` is behind the Compose profile
`migrations` and does not start. Do not use that profile. Do not run `alembic upgrade`, `downgrade` or
`stamp` on any local database, including the disposable test cluster of §3. The only exemption is for
CI disposable test clusters, under the conditions in the [roadmap](DEVELOPMENT_ROADMAP.md) §1.1; it
never covers your machine. The migration `lock_timeout` (2 seconds, transaction-local;
[ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.6) is decided; its implementation status is
in the roadmap, §1.1. The P2-1 comparison is outstanding.

## 3. Checks before you push

CI (`.github/workflows/ci.yml`) runs the same commands.

```bash
cd backend
uv sync --locked
uv run ruff format --check . && uv run ruff check . && uv run mypy && uv run pytest
```

The database tests drop and create roles and databases, so they need a disposable cluster and refuse
any other (they check its `cluster_name`):

```bash
docker run --rm -d --name nexus-test-db --tmpfs /var/lib/postgresql -p 127.0.0.1:55440:5432 \
  -e POSTGRES_USER=nexus_dev -e POSTGRES_PASSWORD=throwaway -e POSTGRES_DB=nexus \
  -e POSTGRES_INITDB_ARGS="-c cluster_name=nexus-disposable-test -c idle_in_transaction_session_timeout=60s" \
  postgres:18.7-trixie
NEXUS_TEST_ADMIN_URL=postgresql://nexus_dev:throwaway@127.0.0.1:55440/postgres \
  uv run pytest -m database
docker stop nexus-test-db
```

```bash
cd frontend
pnpm install --frozen-lockfile
pnpm run format:check     # 1. Prettier
pnpm run lint             # 2. ESLint
pnpm run typecheck        # 3. Types
pnpm run test             # 4. Vitest
pnpm run build && pnpm exec playwright install chromium
pnpm run test:e2e         # 5. Playwright with axe
```

`E2E_BASE_URL=http://localhost:3000 pnpm run test:e2e` tests the running stack instead, including
the forwarding to the API.

For frontend work with hot reload, use `pnpm run dev`. Set `NUXT_API_ORIGIN` if the API is not at
`http://127.0.0.1:8000`. The development server does not send the CSP; the built app does.

## 4. Rules that surprise people

- **Dependencies and versions are approved, not chosen.** Adding a package or changing a pinned
  version needs the project owner's approval ([requirements](PROJECT_REQUIREMENTS.md) §2.3).
- **`localStorage`, `sessionStorage` and `v-html` fail the lint**
  ([ADR-002](decisions/ADR-002-FRONTEND-QUALITY-TOOLING.md) §2.1).
- **Inline scripts are allowed by hash only.** Never add `unsafe-inline` ([SECURITY](SECURITY.md) §4.2).
- **Celery calls are not type-checked,** because Celery ships no types. Keep tasks thin and put the
  logic in typed functions.

## 5. Why does my SQL query return no rows?

*This applies from Phase 2, when tenant tables exist. There are none yet.*

Tenant tables use PostgreSQL row-level security. A policy shows only the rows whose `tenant_id` equals
the setting `app.tenant_id`. The application sets it in every transaction. A plain `psql` session does
not, so the policy matches nothing: you get **zero rows and no error**. That is the intended safe
failure, not missing data. Set the tenant inside a transaction:

```sql
BEGIN;
SELECT set_config('app.tenant_id', '<tenant uuid>', true);  -- true: this transaction only
SELECT count(*) FROM projects;
ROLLBACK;
```

`FORCE ROW LEVEL SECURITY` applies the policy to the table owner as well. Only a superuser or a role
with `BYPASSRLS` skips it, so **a query that works as a superuser proves nothing about isolation**.
Never "fix" an empty result by switching to such a role. Details: [DATABASE_DESIGN](DATABASE_DESIGN.md)
and [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md).
