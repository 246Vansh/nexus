# G2 Database Security Prototype — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Demonstrate, using restricted PostgreSQL connections only, that the ADR-005 database security model can be implemented and behaves as documented. The model covers roles, column privileges, `SECURITY DEFINER` functions, guard triggers and RLS.

**Architecture:** A throw-away prototype in `prototypes/g2-db-security/`, separate from the application. It consists of:

- one PostgreSQL 18 container;
- a cluster-admin bootstrap script (roles and database only);
- ordered SQL migration files applied as `nexus_migrator`;
- a pytest suite that connects as each runtime role.

There is no GraphQL, no FastAPI and no worker process. The relay and the mailer are simulated by SQL issued from their own login roles. Prototype code is **discarded and never merged** ([DEVELOPMENT_ROADMAP](../../DEVELOPMENT_ROADMAP.md) §1). Its output is an evidence report and ADR amendments.

**Tech Stack (approved 2026-12-12 for this isolated prototype):**

- PostgreSQL ≥ 18.7, exact pinned image;
- Python 3.14;
- `psycopg[binary]` ≥ 3.2.10;
- `sqlalchemy[asyncio]` 2.x;
- `pytest`, plus **one** compatible asyncio pytest plugin, chosen at Task 1 and recorded;
- `PyYAML`;
- local container execution.

**`celery`**, needed only by companion item C1 (§5): approved by the project owner on 2026-12-16 at exactly 5.7.0, for this prototype (EVIDENCE §14.3).

**Reproducibility and isolation:**

- **Dependencies:** exact versions in a lock file (`uv.lock` if `uv` is available, otherwise a hash-pinned `requirements.txt` from `pip-compile --generate-hashes`).
- **Image:** pinned by exact tag, with its digest recorded in `EVIDENCE.md`.
- **Database storage:** a **disposable** volume (a named volume removed with `docker compose down -v` after every run, or `tmpfs`), bound to `127.0.0.1` only.
- **Credentials:** generated randomly per run into a git-ignored `.env`. **Production credentials are never used**, and no runtime role password is reused anywhere else.

**Spec:**

- [ADR-005](../../decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md): §2.1–§2.4, §2.8.3–§2.8.8; §2.8.8.4 is the authoritative privilege matrix.
- [DATABASE_DESIGN](../../DATABASE_DESIGN.md): §4.1–§4.9, §6.
- [TESTING](../../TESTING.md): §5, §10.
- [TENANT_ISOLATION](../../TENANT_ISOLATION.md).
- [DEVELOPMENT_ROADMAP](../../DEVELOPMENT_ROADMAP.md): gate G2.

**Status:** Approved in principle (2026-12-12), with the amendments below applied. **Execution:** Tasks 1 to 8 and C1 are done; status in EVIDENCE §14.7. The step boxes below were not maintained. ADR-005 remains **Proposed** until the evidence (deliverable 6) and an independent review of the actual SQL and results are satisfactory. Passing tests alone never accepts it.

**Amendments (2026-12-12):**
- the G2 roadmap row now lets this prototype run while ADR-005 is Proposed;
- the `OQ-22` distinction is stated (Global Constraints, Task 5, §7);
- Celery companion item C1 added (§5, Task C1);
- environment approved (Tech Stack);
- execution protocol and task sequence added (§8).

## Global Constraints

- PostgreSQL image pinned to an exact `18.x` patch tag, **≥ 18.7**. Python 3.14.x. psycopg **≥ 3.2.10**.
- **No application-path test may connect as a superuser.** The cluster-admin role is used only by:
  - the bootstrap script;
  - test-database creation and teardown;
  - tests explicitly marked `privileged_harness`, which observe locks, terminate backends or `SET ROLE` to an owner.
- Every runtime connection runs at `READ COMMITTED` (role-level `default_transaction_isolation`).
- Object names exactly as in ADR-005 §2.8.8: schema `nexus`; roles `nexus_app`, `nexus_outbox_relay`, `nexus_mailer`, `nexus_migrator`, `nexus_invitation_lookup`, `nexus_mail_prepare_owner`, `nexus_mail_token_owner`, `nexus_mail_complete_owner`, `nexus_token_consume_owner`.
- IDs are application-supplied UUIDs. No sequences or identity columns.
- **Placeholder values for `OQ-30`.** These are prototype constants, **not decisions**, each defined once in `migrations/000_constants.md` and inlined where SQL needs them:
  - lease duration 30 s (tests override to 2 s);
  - delivery window 24 h;
  - redispatch interval 5 min;
  - maximum attempts 8;
  - token retention 7 d.
- No email provider, no HMAC key management, no relay or mailer process. Token hashes in tests are fixed 32-byte values.
- **`OQ-22` stays Open.** The PostgreSQL concurrency tests (Task 8) prove database-level behaviour between **separate connections**. They do **not** resolve SQLAlchemy `AsyncSession` concurrency under concurrent Strawberry GraphQL resolvers and DataLoaders sharing one session. That is gate G3 (ADR-005 §2.5). No result of this prototype may be cited as closing `OQ-22`.
- Prototype migrations are plain ordered SQL files, not Alembic. Alembic integration belongs to Phase 2.

## Review Focus

The five failure modes most likely to bite, each pinned by a test in the owning task:

1. **Multiple evaluation of a volatile function.** Calling `SELECT (nexus.mail_prepare(...)).*` evaluates the function once **per output column**, claiming the lease repeatedly. The only permitted call form is `SELECT * FROM nexus.mail_prepare(...)`. *Test:* Task 6, `test_prepare_called_once_per_call_form`.
2. **NULL arguments.** Each function must return its uniform failure result (`skip` / NULL), never raise, and never act. *Test:* Tasks 6 and 7, `test_null_arguments_uniform`.
3. **Prepared statements reused across tenants.** psycopg auto-prepares statements after `prepare_threshold` uses. RLS must still filter by the **current** context. *Test:* Task 8, `test_prepared_statement_across_tenants`.
4. **Lease expiry boundary.** At exactly `mail_lease_until = clock_timestamp()` the lease is **expired** (`>` means live). *Test:* Task 6, `test_lease_boundary_is_expired`.
5. **Mail calls wrapped in one outer transaction** (misconfigured autocommit). `mail_record_token`'s write must be committed before the send step. *Test:* Task 6, `test_mailer_connection_is_autocommit`. The fixture asserts that autocommit is on for the mailer connection, and a second test documents that an outer transaction keeps the hash invisible to other sessions until commit.

---

## 1. Prototype scope

| In scope | Out of scope (see §7) |
|---|---|
| Roles, attributes, memberships, role-level settings | Application code, GraphQL, FastAPI |
| Minimal schema (below) with constraints | Full Nexus schema |
| Guard triggers on every guarded table | Relay and mailer **processes**, Celery, broker |
| RLS: `tenant_isolation`, `member_self_read`, outbox and invitation role policies | HMAC derivation and key management |
| The invitation lookup function (§2.4) | Email provider, webhooks |
| `mail_prepare`, `mail_record_token`, `mail_mark_sent`, `auth_consume_token` | Alembic, CI integration |
| Generated privilege verification against ADR-005 §2.8.8.4 | Performance and load testing |
| Pool-reuse tests through SQLAlchemy `AsyncSession` and the `after_begin` hook | AsyncSession concurrency strategy (`OQ-22`, gate G3) |
| Interleaving tests with blocker connections | Failover and clock skew |

**Minimal schema (subset of DATABASE_DESIGN):**

- Global: `tenants`, `users`, `user_credentials`, `sessions`, `auth_tokens`, `outbox_events`.
- Tenant-owned: `tenant_memberships`, `invitations`, `tasks` (one business table, enough to exercise RLS).

Columns are exactly those named in DATABASE_DESIGN §4.1–§4.9 and ADR-005 §2.8.8.1. `tasks` has only `id`, `tenant_id`, `title`, `created_at`.

## 2. Proposed migration sequence

`B` steps run as the cluster admin; `M` steps run as `nexus_migrator`. Each file is applied once, in order, by `scripts/apply.py`.

| Step | File | Executed by | Content |
|---|---|---|---|
| B0 | `bootstrap/00_cluster.sql` | cluster admin | Create database `nexus_g2`. `REVOKE ALL ON DATABASE nexus_g2 FROM PUBLIC`. Create all nine roles with the attributes in §3. `GRANT CONNECT` to the four login roles. Grant `nexus_migrator` membership in the five `NOLOGIN` owner roles `WITH INHERIT FALSE, SET TRUE, ADMIN FALSE`. Role-level settings: `default_transaction_isolation = 'read committed'` and `search_path = nexus` for all login roles; `lock_timeout = '2s'`, `statement_timeout = '10s'` for relay and mailer. Database-level `idle_in_transaction_session_timeout = '30s'`. `REVOKE CREATE ON SCHEMA public FROM PUBLIC`. |
| M010 | `migrations/010_schema.sql` | migrator | `CREATE SCHEMA nexus`; `REVOKE ALL ON SCHEMA nexus FROM PUBLIC`; `GRANT USAGE` to the runtime and owner roles; `ALTER DEFAULT PRIVILEGES FOR ROLE nexus_migrator REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC` |
| M020 | `migrations/020_tables.sql` | migrator | The nine tables, with PKs, FKs, `UNIQUE (token_hash)`, `CHECK (octet_length(token_hash) = 32)`, the `mail_provider_message_id` format `CHECK`, the `mail_send_generations` cardinality `CHECK` (≤ 8), and the partial unique index on pending invitations |
| M030 | `migrations/030_guards.sql` | migrator | One guard function per table (`nexus.guard_<table>()`, `LANGUAGE plpgsql`, not `SECURITY DEFINER`, `SET search_path = pg_catalog, pg_temp`). `REVOKE EXECUTE … FROM PUBLIC`. One trigger per table `zz_guard_<table> BEFORE INSERT OR UPDATE OR DELETE FOR EACH ROW`, then `ALTER TABLE … ENABLE ALWAYS TRIGGER zz_guard_<table>`. |
| M040 | `migrations/040_rls.sql` | migrator | `ENABLE` + `FORCE ROW LEVEL SECURITY` on the tenant-owned tables and `outbox_events`. `tenant_isolation` policies using the `NULLIF` expression; `member_self_read`; the `nexus_app` outbox `INSERT … WITH CHECK` (tenant context and initial-state columns); the relay policy; per-owner policies on `outbox_events` and `invitations` (ADR-005 §2.8.8.1). **No** policies on `auth_tokens`, `users`, `tenants`. |
| M050 | `migrations/050_runtime_grants.sql` | migrator | Column-level grants for `nexus_app` and `nexus_outbox_relay`, exactly as in §2.8.8.4. Nothing for `nexus_mailer` except `EXECUTE` (granted in M060/M070). |
| M060 | `migrations/060_mail_functions.sql` | migrator | Create the three mail functions (§3.2) and their return types; `ALTER FUNCTION … OWNER TO` their owner; `REVOKE EXECUTE FROM PUBLIC`; `GRANT EXECUTE TO nexus_mailer`; column grants to each owner (§2.8.8.1) |
| M070 | `migrations/070_auth_functions.sql` | migrator | The invitation lookup function → `nexus_invitation_lookup`, `EXECUTE` to `nexus_app`. `auth_consume_token` → `nexus_token_consume_owner`, `EXECUTE` to `nexus_app`. Owner column grants. |
| M080 | `migrations/080_verify.sql` | migrator | Read-only assertions run at the end of migration: every guard trigger `tgenabled = 'A'`; the `prosecdef` allow-list. The migration fails if either check fails. |

**Ordering rationale:**

- Guards (M030) exist before any grant (M050–M070), so no runtime role ever holds a privilege on an unguarded table.
- Functions are created after their columns' RLS policies (M040), so ownership transfer never yields a function that reads through a missing policy.

## 3. Database role dependency diagram

```mermaid
flowchart LR
  subgraph Runtime["Login roles (runtime)"]
    APP[nexus_app]
    RELAY[nexus_outbox_relay]
    MAILER[nexus_mailer]
  end
  subgraph Owners["NOLOGIN function owners"]
    LOOK[nexus_invitation_lookup]
    PREP[nexus_mail_prepare_owner]
    TOK[nexus_mail_token_owner]
    COMP[nexus_mail_complete_owner]
    CONS[nexus_token_consume_owner]
  end
  MIG[nexus_migrator<br/>owns schema, tables,<br/>guard triggers]

  APP -- EXECUTE --> F1[invitation lookup] --> LOOK
  APP -- EXECUTE --> F2[auth_consume_token] --> CONS
  MAILER -- EXECUTE --> F3[mail_prepare] --> PREP
  MAILER -- EXECUTE --> F4[mail_record_token] --> TOK
  MAILER -- EXECUTE --> F5[mail_mark_sent] --> COMP
  MIG -. "member: INHERIT FALSE, SET TRUE<br/>(ownership transfer only)" .-> LOOK & PREP & TOK & COMP & CONS
  APP -- "column grants + RLS" --> T[(tables)]
  RELAY -- "column grants + RLS" --> T
  Owners -- "column grants + role policies" --> T
  MIG -- owns --> T
```

No arrow runs from a runtime role to an owner role: **no runtime role is a member of any owner role**.

### 3.1 Roles

| Role | LOGIN | Attributes | Owns | Member of | Settings |
|---|---|---|---|---|---|
| `nexus_app` | yes | `NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION` | nothing | none | RC, `search_path=nexus` |
| `nexus_outbox_relay` | yes | same | nothing | none | RC, timeouts |
| `nexus_mailer` | yes | same | nothing | none | RC, timeouts |
| `nexus_migrator` | yes | `NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION` | schema `nexus`, all tables, guard functions and triggers | the five owners, `INHERIT FALSE, SET TRUE` | RC |
| `nexus_invitation_lookup` | no | `NOINHERIT` + the same negatives | the invitation lookup function | none | — |
| `nexus_mail_prepare_owner` | no | same | `mail_prepare` | none | — |
| `nexus_mail_token_owner` | no | same | `mail_record_token` | none | — |
| `nexus_mail_complete_owner` | no | same | `mail_mark_sent` | none | — |
| `nexus_token_consume_owner` | no | same | `auth_consume_token` | none | — |

Login passwords use SCRAM and live in a local, git-ignored `.env` (prototype only).

### 3.2 Privileged functions

All four functions share these properties:

- `LANGUAGE plpgsql VOLATILE SECURITY DEFINER`, `SET search_path = pg_catalog, pg_temp`, every object schema-qualified.
- **Not** `STRICT`: NULL arguments are handled explicitly and return the uniform failure result.
- No dynamic SQL, and no calls to user-defined functions.
- Each function's **first** statement locks or conditionally updates the row it decides on (ADR-005 §2.8.6.4).
- Invocation form: `SELECT * FROM nexus.<fn>(…)` only.

| Function | Inputs | Output | Transaction behaviour | Owner | Permitted operations |
|---|---|---|---|---|---|
| `nexus.mail_prepare` | `p_event_id uuid`, `p_dispatch_generation bigint`, `p_worker_id text` | Type `nexus.mail_prepare_result`: `status text` (`prepared` \| `skip` \| `busy`), `lease_generation bigint`, `lease_seconds_remaining double precision`, `purpose text`, `recipient_email text`, `recipient_display_name text`, `tenant_id uuid`, `user_id uuid`, `subject_id uuid`, `key_id text`, `expires_at timestamptz`, `tenant_name text`, `inviter_display_name text`, `invited_role text`. Non-`prepared` rows have only `status` set. | Called with autocommit, one transaction per call. (1) Conditional `UPDATE outbox_events` claim, carrying the full §2.8.4.3 predicate, `RETURNING`. (2) If no row was claimed, a read-only classification `busy` / `skip`. (3) Read the linked record; if it is invalid, close the event as `skipped` (write-once) and return `skip`. (4) Read the recipient and template fields. | `nexus_mail_prepare_owner` | §2.8.8.1 columns only |
| `nexus.mail_record_token` | `p_event_id uuid`, `p_lease_generation bigint`, `p_token_hash bytea`, `p_key_id text` | `text`: `send` \| `skip` \| `stale` \| `mismatch` | Autocommit. (1) `SELECT … FOR UPDATE` on the event; require the current, live, incomplete lease, else `stale`. (2) Purpose and `key_id` match against the record, else `skip` / `mismatch`. (3) A conditional `UPDATE` of `token_hash` `WHERE token_hash IS NULL` and the record is valid; if 0 rows, compare the stored hash: same → `send`, different → `mismatch`, invalid → `skip`. (4) On `send`, append the generation to `mail_send_generations` if absent. | `nexus_mail_token_owner` | §2.8.8.1 columns only |
| `nexus.mail_mark_sent` | `p_event_id uuid`, `p_lease_generation bigint`, `p_provider_message_id text` | `text`: `recorded` \| `already_recorded` \| `already_recorded_other` \| `rejected` | Autocommit. (1) A conditional `UPDATE` setting the completion columns `WHERE mail_completed_at IS NULL AND p_lease_generation = ANY(mail_send_generations)` with a valid ID, `RETURNING`. (2) If 0 rows, a read-only classification. (3) On `recorded`, `UPDATE auth_tokens SET sent_at` where it is NULL. | `nexus_mail_complete_owner` | §2.8.8.1 columns only |
| `nexus.auth_consume_token` | `p_purpose text`, `p_token_hash bytea` | `uuid`: `user_id`, or NULL for every failure | Runs **inside the caller's transaction** (no commit or rollback inside). (0) NULL arguments, or `octet_length(p_token_hash) <> 32` → NULL. (1) Reject a purpose not in (`email_verification`, `password_reset`) → NULL. (2) A single conditional `UPDATE … SET consumed_at` with the purpose, expiry, not-consumed and not-superseded conditions, `RETURNING user_id`. (3) For `password_reset` with a result, supersede the user's other unconsumed reset tokens. | `nexus_token_consume_owner` | `auth_tokens`: `SELECT (id, user_id, purpose, token_hash, expires_at, consumed_at, superseded_at)`, `UPDATE (consumed_at, superseded_at)` |
| Invitation lookup (§2.4) | As specified in ADR-005 §2.4 | Minimal invitation columns | Caller's transaction, read-only | `nexus_invitation_lookup` | Role policy `SELECT` on `invitations` |

### 3.3 Guard triggers

| Property | Implementation in M030 |
|---|---|
| Ownership | Tables and guard functions are owned by `nexus_migrator`; no runtime role is a member of it |
| Execution | Invoker rights (not `SECURITY DEFINER`); reads only `OLD`, `NEW`, `TG_OP`, `current_user`; no table access |
| Enablement | `ENABLE ALWAYS`, so the trigger fires under `session_replication_role = replica` |
| Ordering | Named `zz_guard_<table>`, the last `BEFORE` row trigger; M080 asserts there is no later name |
| Runtime modification | Impossible without ownership: runtime roles have no `TRIGGER` or `TRUNCATE`, no `CREATE` on any schema, no membership in the migrator or owners, and no `SET` on `session_replication_role` |
| Rules | Exactly the tables in ADR-005 §2.8.5.5, §2.8.6.2 and §2.8.8.1–§2.8.8.3 (`outbox_events`, `auth_tokens`, `invitations`, `users`, `tenants`, `user_credentials`, `sessions`). Owner-dependent rules compare `current_user` with the specific owner role name. |
| Errors | Raise SQLSTATE `P0001` with message prefix `guard:<table>:<rule>`, so tests can match the exact rule |

## 4. Privilege verification strategy

1. **Single source of truth.** `spec/privileges.yaml` transcribes ADR-005 §2.8.8.4. It holds:
   - role attributes and memberships;
   - object ownership;
   - database, schema and function privileges;
   - per-table and per-column `SELECT`, `INSERT`, `UPDATE`, `DELETE`, plus `TRUNCATE`, `REFERENCES` and `TRIGGER` for every role, including `PUBLIC`;
   - RLS policies (role, command, name).

   A reviewer checks the YAML against the ADR **once**. After that, the YAML is the oracle.
2. **Catalog direction: granted equals expected.** The generated tests use these sources:
   - `has_table_privilege`, `has_column_privilege`, `has_function_privilege`, `has_schema_privilege`, `has_database_privilege`;
   - `pg_roles`, `pg_auth_members` (including `inherit_option`, `set_option`, `admin_option`);
   - `aclexplode()` over `pg_database`, `pg_namespace`, `pg_class`, `pg_attribute` and `pg_proc`;
   - `pg_default_acl`, `pg_policy`, `pg_trigger`, `pg_proc.prosecdef` / `proowner` / `proconfig`, `pg_parameter_acl`.

   Every privilege found must appear in the YAML, and every YAML entry must be found. **A new table, column or function without a YAML entry fails.**
3. **Behavioural direction: denied really is denied.** For a sample of forbidden operations per role (at least one per table and operation class), run the real statement on that role's connection and assert SQLSTATE `42501` (insufficient privilege) or `P0001` (guard). Catalog checks alone would miss, for example, a grant made through role membership.
4. **No superuser in application paths.** The fixture `runtime_conn(role)` asserts `current_user = role` and `NOT rolsuper` before yielding. Every test outside `privileged_harness` is collected with only runtime fixtures. A final session-level check reads `pg_stat_activity` history (via `log_connections` in the container log) and fails if a superuser session carried any statement other than harness ones.

## 5. Integration test plan

Each task follows the same cycle:

1. Write the tests named in the task.
2. Run them and see them fail, because the objects don't exist yet.
3. Write the migration file.
4. Run them and see them pass.
5. Record the result in `EVIDENCE.md`.

Commit steps apply once the repository exists (Phase 1); until then, the evidence file is the record.

**Test database lifecycle:**

- One database per test session, built from B0 + M010–M080.
- Between tests, the harness runs `TRUNCATE` on all tables as `nexus_migrator` (the owner).
- Concurrency tests commit real data across connections. Savepoint isolation is used only in single-connection tests.

### File structure

```
prototypes/g2-db-security/
  compose.yaml                 # postgres:<exact 18.x tag ≥ 18.7>, log_connections=on
  pyproject.toml               # pinned test dependencies (approval required)
  .env.example                 # role passwords (dev only)
  bootstrap/00_cluster.sql
  migrations/000_constants.md  # OQ-30 placeholders, documented
  migrations/010_schema.sql … 080_verify.sql
  scripts/apply.py             # applies B0 as admin, M* as nexus_migrator
  spec/privileges.yaml
  tests/conftest.py            # runtime_conn, migrator_conn, harness_conn, blocker helpers
  tests/test_roles.py
  tests/test_privileges.py
  tests/test_guards.py
  tests/test_rls.py
  tests/test_pool_reuse.py
  tests/test_mail_functions.py
  tests/test_token_consumption.py
  tests/test_interleavings.py
  EVIDENCE.md                  # results, deviations, SQL review findings
```

### Task 1: Environment, bootstrap and role attributes

**Files:**
- Create: `compose.yaml`, `pyproject.toml`, `.env.example`, `bootstrap/00_cluster.sql`, `scripts/apply.py`, `tests/conftest.py`
- Test: `tests/test_roles.py`

**Interfaces:**
- Produces:
  - `runtime_conn(role: str) -> psycopg.Connection` (autocommit configurable; asserts not superuser);
  - `migrator_conn() -> psycopg.Connection`;
  - `harness_conn() -> psycopg.Connection` (marker `privileged_harness` required);
  - `wait_until_blocked(pid: int) -> None` (harness polls `pg_locks` / `pg_stat_activity.wait_event_type = 'Lock'`).

- [ ] **Step 1: Write the tests**

  | Test | Assertions |
  |---|---|
  | `test_server_version` | `server_version_num >= 180007` |
  | `test_login_roles_not_privileged` | For the four login roles, `rolsuper`, `rolbypassrls`, `rolcreatedb`, `rolcreaterole`, `rolreplication` are all false |
  | `test_owner_roles_nologin_noinherit` | For the five owners, `rolcanlogin = false`, `rolinherit = false`, and all privileged attributes are false |
  | `test_memberships_exact` | `pg_auth_members` contains exactly five rows, owner ← `nexus_migrator`, each with `inherit_option = false`, `set_option = true`, `admin_option = false`; no other memberships involving the nine roles |
  | `test_no_runtime_role_reaches_owner` | For each runtime role × owner, `pg_has_role(runtime, owner, 'MEMBER')` is false (recursive) |
  | `test_runtime_settings` | On each login role's connection, `SHOW transaction_isolation` is `read committed` and `search_path` is `nexus`. Relay and mailer report the configured `lock_timeout` and `statement_timeout`. |
  | `test_runtime_fixture_refuses_superuser` | `runtime_conn('postgres')` raises before yielding |
  | `test_no_predefined_role_membership` | No runtime role is a member of any `pg_*` role |

- [ ] **Step 2: Run, and verify the tests fail.** `pytest tests/test_roles.py -v` fails at connection (no roles yet).
- [ ] **Step 3: Write `00_cluster.sql` (B0) and `apply.py`.**
- [ ] **Step 4: Run, and verify the tests pass.** `pytest tests/test_roles.py -v`: all pass.
- [ ] **Step 5: Record results in `EVIDENCE.md` §1.**

### Task 2: Schema, tables and the privilege oracle

**Files:**
- Create: `migrations/010_schema.sql`, `migrations/020_tables.sql`, `spec/privileges.yaml`
- Test: `tests/test_privileges.py`

**Interfaces:**
- Produces: `load_privilege_spec() -> PrivilegeSpec` (from YAML), and the generated parametrized tests `test_grant_matches_spec[role-object-privilege]`.

- [ ] **Step 1: Write the tests**

  | Test | Assertions |
  |---|---|
  | `test_every_table_classified` | Every table in `nexus` is in exactly one of the global and tenant-owned lists in the YAML |
  | `test_grant_matches_spec[…]` | For each (role, table, column, privilege) in the cross product of all roles, including `PUBLIC`, all tables and columns, and all privileges, the actual privilege equals the YAML entry |
  | `test_function_execute_matches_spec[…]` | Same, for `EXECUTE` on every function in `nexus` |
  | `test_no_public_acl` | `aclexplode` finds no grantee `0` (`PUBLIC`) on the database, schema `nexus`, any table, column or function |
  | `test_default_acl_revokes_public_execute` | `pg_default_acl` for `nexus_migrator` removes `PUBLIC` function `EXECUTE` |
  | `test_no_temp_privilege` | `has_database_privilege(role, 'nexus_g2', 'TEMPORARY')` is false for all nine roles and for `PUBLIC` |
  | `test_ownership_matches_spec` | `pg_class.relowner` and `pg_namespace.nspowner` equal `nexus_migrator` |

- [ ] **Step 2: Run, and verify the tests fail.** Grants are missing: the expected-but-absent entries are listed.
- [ ] **Step 3: Write M010 and M020.** (The grant tests keep failing until Task 4. That is expected and recorded.)
- [ ] **Step 4: Run.** `test_every_table_classified` and `test_ownership_matches_spec` pass.
- [ ] **Step 5: Record results.**

### Task 3: Guard triggers

**Files:**
- Create: `migrations/030_guards.sql`
- Test: `tests/test_guards.py`

**Interfaces:**
- Produces: error-message convention `guard:<table>:<rule>`, used by later tasks' assertions.

- [ ] **Step 1: Write the tests.** Each forbidden case asserts SQLSTATE `P0001` and the exact rule name. Each allowed case asserts success. Cases run as the role that holds the column privilege: the migrator in this task, runtime roles again in Task 4.

  | Test | Cases |
  |---|---|
  | `test_trigger_catalog` | Each guarded table has exactly one `zz_guard_<table>`; `tgenabled = 'A'`; `BEFORE`, `ROW`, `INSERT/UPDATE/DELETE`; it sorts last; its function has `prosecdef = false`, `proowner = nexus_migrator`, `proconfig` containing `search_path=pg_catalog, pg_temp`, and no `PUBLIC` `EXECUTE` |
  | `test_outbox_insert_initial_state` | Inserts with `dispatched_at` set, a non-zero generation, non-empty `mail_send_generations`, or completion set are rejected |
  | `test_outbox_transitions` | Immutable `event_type` and `payload`; `dispatch_generation` and `mail_lease_generation` only +1; the lease is frozen after completion; `mail_send_generations` append-only; completion write-once |
  | `test_outbox_delete_window` | Deleting an incomplete email event inside the window is rejected; deleting after completion succeeds |
  | `test_auth_tokens_rules` | Insert with `token_hash` rejected; `token_hash` NULL→value allowed once, value→other and value→NULL rejected; `sent_at`, `consumed_at`, `superseded_at` write-once; identity columns immutable; deleting an unexpired row is rejected |
  | `test_invitations_hash_rules` | value→other rejected; a non-owner may clear; NULL→value allowed **only** when `current_user = nexus_mail_token_owner` (exercised through `mail_record_token` in Task 6); the send fields change only together |
  | `test_identity_table_rules` | `users`: insert initial state, `email_verified_at` write-once. `tenants`: insert `status = 'active'`, `plan` NULL. `user_credentials`: `kind = 'password'`, identity columns immutable. `sessions`: identity columns immutable, `revoked_at` write-once, delete only expired or revoked rows. |
  | `test_guard_fires_in_replica_mode` (`privileged_harness`) | With `SET session_replication_role = replica` on the harness connection, a forbidden update still raises `guard:` |
  | `test_runtime_cannot_alter_guards` | On each runtime connection, `ALTER TABLE … DISABLE TRIGGER`, `DROP TRIGGER`, `CREATE OR REPLACE FUNCTION nexus.guard_auth_tokens()`, `CREATE TRIGGER`, `CREATE RULE`, `SET session_replication_role = replica`, `TRUNCATE` and `SET ROLE nexus_migrator` each fail (SQLSTATE `42501` or `42883`), and `tgenabled` is unchanged afterwards |

- [ ] **Step 2: Run, and verify the tests fail.**
- [ ] **Step 3: Write M030** (functions, triggers, `ENABLE ALWAYS`, `REVOKE EXECUTE`).
- [ ] **Step 4: Run, and verify the tests pass.**
- [ ] **Step 5: Record results.**

### Task 4: RLS, runtime grants and tenant isolation (raw connections)

**Files:**
- Create: `migrations/040_rls.sql`, `migrations/050_runtime_grants.sql`
- Test: `tests/test_rls.py`; `tests/test_privileges.py` now fully green for runtime roles

**Interfaces:**
- Consumes: `runtime_conn`.
- Produces: `with_tenant(conn, tenant_id, user_id) -> ContextManager`, which opens a transaction and calls `set_config('app.tenant_id', …, true)` and `set_config('app.user_id', …, true)`.

- [ ] **Step 1: Write the tests**

  | Test | Assertions |
  |---|---|
  | `test_rls_enabled_and_forced` | `relrowsecurity` and `relforcerowsecurity` are true for `tenant_memberships`, `invitations`, `tasks` and `outbox_events`; false (no RLS) for `auth_tokens`, `users`, `tenants`, `user_credentials`, `sessions`, as the ADR specifies |
  | `test_no_context_returns_zero_rows` | `nexus_app`, a transaction with no `set_config`: `SELECT` on `tasks` returns 0 rows with no error |
  | `test_reused_connection_empty_string_context` | On the same connection, a tenant-A transaction followed by a new transaction without context returns 0 rows with no cast error (the `NULLIF` case) |
  | `test_context_is_transaction_local` | After commit, `current_setting('app.tenant_id', true)` is `''` |
  | `test_switch_tenant_same_connection` | A then B on one connection: each sees only its own `tasks`, and B sees none of A's |
  | `test_cross_tenant_write_rejected` | In tenant A, inserting a `tasks` row with `tenant_id = B` is rejected (`WITH CHECK`); updating or deleting B's row affects 0 rows |
  | `test_member_self_read` | With `app.user_id = U` and no tenant context, U's memberships in both tenants are visible and no others; `INSERT`/`UPDATE` through that policy is impossible |
  | `test_invitation_lookup_function` | It returns the minimal columns for an exact hash match with no tenant context; returns nothing for a near-miss; `nexus_app` cannot select `invitations` without context |
  | `test_outbox_app_insert_only` | `nexus_app` inserts for its current tenant; is rejected for another tenant; cannot `SELECT`/`UPDATE`/`DELETE`; inserts without `RETURNING` succeed |
  | `test_relay_cannot_read_payload` | `nexus_outbox_relay` `SELECT payload` → `42501`; selecting the other columns works; it cannot touch any tenant table |
  | `test_identity_grants_behaviour` | `nexus_app` updates to `users.email`, `users.status`, `tenants.slug`, `tenants.status`, `tenants.plan` → `42501`; `DELETE` on `users`, `tenants`, `user_credentials`, `tenant_memberships` → `42501` |
  | `test_multi_org_membership_still_works` | One user with memberships in tenants A and B appears in A's member list under A's context and in B's under B's; `member_self_read` lists both |

- [ ] **Step 2: Run, and verify the tests fail.**
- [ ] **Step 3: Write M040, M050**, and the invitation lookup part of M070.
- [ ] **Step 4: Run** `tests/test_rls.py` and `tests/test_privileges.py -k "app or relay or PUBLIC"`, and verify they pass.
- [ ] **Step 5: Record results.**

### Task 5: Pool reuse through SQLAlchemy `AsyncSession`

**Files:**
- Create: `tests/pool_harness.py` (engine factory with the `after_begin` listener, test-only)
- Test: `tests/test_pool_reuse.py`

**Interfaces:**
- Produces: `make_engine(role: str, pool_size: int = 1, pre_ping: bool = True) -> AsyncEngine`, and `session_for(engine, tenant_id, user_id) -> AsyncSession`. The `after_begin` listener applies both settings with `set_config(..., true)` on **every** transaction, reading from `session.info`.

- [ ] **Step 1: Write the tests.** Pool size 1, so every test reuses one physical connection.

  | Test | Assertions |
  |---|---|
  | `test_after_begin_applies_every_transaction` | Within one session: transaction 1 under A, commit, transaction 2 still under A. Both see only A's rows (context re-applied after commit). |
  | `test_sequential_sessions_different_tenants` | Session A, closed; session B on the same pooled connection: B sees only B; `pg_backend_pid()` is identical (proves reuse) |
  | `test_rollback_clears_context` | After a rollback in A, a session with no context sees 0 rows |
  | `test_pre_ping_reconnect` (`privileged_harness` to terminate the backend) | Terminate the pooled backend; the next session under B reconnects (new pid) and sees only B |
  | `test_prepared_statement_across_tenants` | psycopg `prepare_threshold = 0` (prepare always); the same query under A then B returns each tenant's rows only |
  | `test_no_context_session` | A session with no tenant in `info` sees 0 tenant rows and raises no error |

- [ ] **Step 2: Run, and verify the tests fail.**
- [ ] **Step 3: Write `pool_harness.py`.** Test-only. This is the pattern ADR-005 §2.2 proposes; the application implementation comes in Phase 2.
- [ ] **Step 4: Run, and verify the tests pass.**
- [ ] **Step 5: Record results**, including whether the listener fires through the `AsyncSession` bridge (an open G2 question, ADR-005 §5 risk 2). Record explicitly that these tests use **one session at a time**, and that they say nothing about concurrent resolvers sharing a session (`OQ-22`, G3).

### Task 6: Mail functions

**Files:**
- Create: `migrations/060_mail_functions.sql`
- Test: `tests/test_mail_functions.py`

**Interfaces:**
- Consumes: §3.2 signatures; `relay_dispatch(event_id) -> int` (test helper running the relay's dispatch SQL as `nexus_outbox_relay`, returning the new `dispatch_generation`); `relay_redispatch(event_id) -> int | None`.
- Produces: the exact return statuses listed in §3.2.

- [ ] **Step 1: Write the tests**

  | Test | Assertions |
  |---|---|
  | `test_function_ownership_and_execute` | `proowner` is as in §3.1; `prosecdef = true`; `proconfig` pinned; `EXECUTE` only for `nexus_mailer`; `nexus_app` and the relay get `42501` |
  | `test_secdef_allow_list` | The set of `prosecdef` functions equals {invitation lookup, three mail functions, `auth_consume_token`} |
  | `test_owner_privileges_exact` | Generated from the YAML: each owner's column `SELECT`/`UPDATE` exactly as specified; no `INSERT`/`DELETE`/`TRUNCATE`/`REFERENCES`/`TRIGGER` |
  | `test_cross_function_isolation` (`privileged_harness`, `SET ROLE`) | The prepare owner cannot update `token_hash`; the token owner cannot update the lease or completion columns or read `users`; the complete owner cannot read `token_hash` → `42501` |
  | `test_prepare_requires_relay_dispatch` | Before `relay_dispatch`: `skip`, `mail_lease_generation` unchanged. After: `prepared`. A wrong generation (lower or higher): `skip`. A random UUID: `skip`. A business event of another tenant: `skip`. |
  | `test_prepare_called_once_per_call_form` | `SELECT * FROM nexus.mail_prepare(…)` increments `mail_lease_generation` by exactly 1. The `(f()).*` form is documented as forbidden; the test asserts it would increment by more than 1, to demonstrate the hazard. |
  | `test_null_arguments_uniform` | Any NULL argument → `skip` / `stale` / `rejected`, with no state change and no exception |
  | `test_busy_and_lease_boundary_is_expired` | A second prepare while the lease is live → `busy`. At or after `mail_lease_until` (lease set to 2 s; wait past expiry) → `prepared` with generation + 1 |
  | `test_record_token_flow` | `send` stores the hash; a repeat with the same hash → `send` with no change; a different hash → `mismatch` with no change; a wrong `key_id` → `mismatch`; an event/record purpose mismatch → `skip`; a stale generation → `stale` with no write; a superseded record → `skip` |
  | `test_record_token_invitation_path` | Through the function, `invitations.token_hash` goes NULL→value (the guard permits the token owner); a resend by `nexus_app` clears it; the old event then gets `skip` |
  | `test_mark_sent_rules` | A generation that never received `send` → `rejected`. A stale generation that did → `recorded`; the lease columns and `token_hash` are unchanged. A repeat → `already_recorded`; a different ID → `already_recorded_other`; an invalid ID format → `rejected`. `auth_tokens.sent_at` is set once. |
  | `test_mailer_connection_is_autocommit` | The mailer fixture's `autocommit` is true. In a documented second case, an outer transaction keeps the hash invisible to another session until commit. |
  | `test_mailer_has_no_table_access` | `nexus_mailer` `SELECT` on any table → `42501` |

- [ ] **Step 2: Run, and verify the tests fail.**
- [ ] **Step 3: Write M060.**
- [ ] **Step 4: Run, and verify the tests pass.**
- [ ] **Step 5: Record results.**

### Task 7: `auth_consume_token`

**Files:**
- Create: the `auth_consume_token` part of `migrations/070_auth_functions.sql`
- Test: `tests/test_token_consumption.py`

**Interfaces:**
- Consumes: the §3.2 signature. `with_tenant` is not needed (`auth_tokens` is global).

- [ ] **Step 1: Write the tests**

  | Test | Assertions |
  |---|---|
  | `test_app_cannot_read_hash_or_consume_directly` | `nexus_app` `SELECT token_hash` → `42501`; `UPDATE … SET consumed_at` → `42501` |
  | `test_consume_success_once` | A valid `email_verification` hash returns `user_id`; a second call returns NULL; `consumed_at` is set once |
  | `test_wrong_purpose` | A reset hash presented as `email_verification` → NULL with no change, and vice versa |
  | `test_expired_superseded_unknown` | Each → NULL, no change |
  | `test_invalid_purpose_and_null_arguments_uniform` | A purpose outside the list, or NULL arguments → NULL with no exception |
  | `test_reset_supersedes_others` | Consuming one reset token supersedes the user's other unconsumed reset tokens in the same transaction |
  | `test_rollback_leaves_token_unconsumed` | Call, then roll back the caller's transaction: the token is consumable again |
  | `test_concurrent_consumption` | 8 connections start simultaneously (barrier) and call with the same hash: exactly 1 non-NULL result; `consumed_at` set once |
  | `test_input_must_be_32_byte_hash` | A `bytea` of any length other than 32 → NULL, no change. Because the parameter is a fixed-length hash, the database never receives the raw token. Keeping the raw token out of the database is an application-side rule, tested in Phase 2. |

- [ ] **Step 2: Run, and verify the tests fail.**
- [ ] **Step 3: Write the `auth_consume_token` part of M070**, including the owner grants and the narrowed `nexus_app` grants on `auth_tokens`.
- [ ] **Step 4: Run, and verify the tests pass.**
- [ ] **Step 5: Record results.**

### Task 8: Interleavings and concurrency

**Files:**
- Test: `tests/test_interleavings.py`

**Interfaces:**
- Consumes: `wait_until_blocked`, `relay_dispatch`, `relay_redispatch`, and the mail functions.
- Technique:
  - A **blocker connection** takes a row lock that the function under test will need.
  - The harness confirms the waiting state through `pg_locks`, performs the competing action, and releases the lock.
  - No sleeps are used for ordering.

- [ ] **Step 1: Write the tests**

  | Test | Assertions |
  |---|---|
  | `test_two_prepares_same_row` | Exactly one `prepared`, one `busy`; generation + 1 |
  | `test_redispatch_vs_prepare_both_orders` | Relay first → the mailer gets `skip` with the old generation. Mailer first → the relay finds a live lease and does not redispatch. Never both. |
  | `test_redispatch_resets_dispatched_at` | The next sweep does not redispatch; `attempts` stops at 8 |
  | `test_late_old_message` | The old generation, after a newer dispatch → `skip`, no lease |
  | `test_supersede_during_record_token` | Block the token record. `mail_record_token` locks the event, then waits. Supersede and commit, then release. Result `skip`; no hash stored. |
  | `test_reclaim_during_record_token` | The lease expires and is reclaimed by B while A waits on the token row: A gets `stale`; nothing is written under A's generation |
  | `test_runbook_vs_record_token_lock_order` | A runbook statement sequence (event then record) runs concurrently with `mail_record_token`: either no deadlock, or `40P01` with a successful retry; the final state is consistent |
  | `test_crash_after_record_before_send` (`privileged_harness` terminates the backend) | After expiry, a retry with the same hash → `send`; one hash; no second token |
  | `test_rollback_of_app_transaction_with_outbox` | `nexus_app` inserts an event and rolls back: the relay sees nothing |

- [ ] **Step 2: Run, and verify the tests fail** (or error) before Tasks 6–7 are complete. After them, all pass.
- [ ] **Step 3: No new migration.** Fix defects in M030–M070, and record each one in `EVIDENCE.md`.
- [ ] **Step 4: Run the full suite.** `pytest -v`: all pass.
- [ ] **Step 5: Record results.**

### Task C1 (companion, separate G2 work item): Database-engine lifecycle in a forked Celery worker

**`celery`: approved by the project owner on 2026-12-16 at exactly 5.7.0, for this prototype (EVIDENCE §14.3).** Compatibility with Python 3.14 was shown for the prototype; it is also a G1 check. **Kept deliberately small:** one probe task, no business logic, no beat schedule, no outbox relay. It is **not** a Celery application.

**Files:**
- Create: `prototypes/g2-celery-engine/probe_app.py` (Celery app, one task, worker signal handlers), `prototypes/g2-celery-engine/tests/test_worker_engine.py`, `prototypes/g2-celery-engine/pyproject.toml` (pinned; reuses the approved dependencies plus `celery`)
- Uses: the G2 database built by Tasks 1–4, connecting as `nexus_app` only

**Broker and results.** Kombu's `filesystem://` transport and Celery's `file://` result backend, both in a disposable temporary directory, so **no Redis is needed**. The production broker (Redis, ADR-001) is irrelevant to engine lifecycle, which happens in the worker process. Pool `prefork`, concurrency 2.

**Interfaces:**
- Produces: task `probe(tenant_id: str | None) -> dict`, returning `os_pid`, `engine_created_in_pid`, `engine_id`, `backend_pid` (`pg_backend_pid()`), `app_tenant_setting` (`current_setting('app.tenant_id', true)`), and `visible_task_ids`.
- Engine lifecycle: the engine is created in `worker_process_init` (child) with `application_name = 'g2-celery-child'`, and disposed in `worker_process_shutdown`. The parent creates **no** engine in production code. The test deliberately creates one in the parent **before** the worker starts, to prove that it is not inherited.

- [ ] **Step 1: Write the tests**

  | Test | Assertions |
  |---|---|
  | `test_no_engine_inherited_from_parent` | The parent opens an engine and connection (backend pid `P0`) before the worker forks. Every probe reports `engine_created_in_pid == os_pid` and `os_pid != parent pid`, and `backend_pid != P0`. |
  | `test_each_child_has_own_engine_and_connections` | Probes routed to both children report two distinct `os_pid` values, each with its own `engine_id` and its own `backend_pid`, with no backend pid shared across children |
  | `test_shutdown_disposes_engine` (`privileged_harness` to read `pg_stat_activity`) | After a warm worker shutdown, no backend with `application_name = 'g2-celery-child'` remains, within the shutdown timeout |
  | `test_tenant_context_per_task` | Sequential probes on the same child (same `backend_pid`): tenant A sees only A's `tasks`; tenant B sees only B's; `None` sees none, with `app_tenant_setting == ''`. Context never carries over between tasks. |
  | `test_runtime_role_only` | Every probe connection runs as `current_user = nexus_app`, not a superuser |

- [ ] **Step 2: Run, and verify the tests fail** (no signal handlers yet).
- [ ] **Step 3: Implement** `probe_app.py` (signal handlers, and the task using a `TenantTask`-style per-task context: `set_config(..., true)` in each task's transaction).
- [ ] **Step 4: Run, and verify the tests pass.**
- [ ] **Step 5: Record results** in `EVIDENCE.md` §C1. This satisfies the remaining G2 criterion only together with Tasks 1–8.

### Task 9: SQL security review and evidence report

**Files:**
- Create: `EVIDENCE.md` (final)
- Modify (documentation, **after review only**): ADR-005, TESTING, REVISION_SUMMARY

- [ ] **Step 1: Assemble the evidence.** `EVIDENCE.md` records:
  - the PostgreSQL and psycopg versions;
  - the full test results;
  - each defect found and fixed;
  - each deviation from ADR-005, with a proposed amendment;
  - the `OQ-30` placeholders used.
- [ ] **Step 2: Run the SQL security review.** A reviewer **not involved in writing the SQL** reviews B0 and M010–M080 against:
  - the ADR-005 §2.8.3 mandatory controls;
  - §2.8.6.2 (trigger security);
  - §2.8.8 (ownership and grants);
  - the §2.8.6.4 concurrency requirements.

  Findings are recorded with their severity and disposition.
- [ ] **Step 3: Draft the ADR-005 amendment.** It records the evidence and the deviations. ADR-005 moves to *Accepted* only through a separate, explicit decision by the project owner, never automatically.

## 6. Acceptance criteria

The prototype is **successful** when all of the following hold. G2 itself also needs the items in §7 that are outside this prototype.

1. All tests in Tasks 1–8 pass on the pinned PostgreSQL 18.x (≥ 18.7) with psycopg ≥ 3.2.10 on Python 3.14.
2. `test_privileges.py` reports **zero** differences between the catalog and `spec/privileges.yaml`, in both directions, for all nine roles and `PUBLIC`.
3. No application-path test ran as a superuser (fixture assertion plus container log review).
4. Every guard rule in ADR-005 §2.8.5.5, §2.8.6.2 and §2.8.8.3 has at least one rejecting test and one permitting test.
5. The existing G2 criteria covered here are demonstrated:
   - context applied on every transaction, including after a commit and a `pool_pre_ping` reconnect, through `AsyncSession`;
   - `NULLIF` policies return zero rows without error on reused connections;
   - `member_self_read` and the invitation lookup behave as specified.
6. Every interleaving in Task 8 is produced deterministically (blocker technique) and gives the documented outcome.
7. The SQL security review is complete, with no open findings of high severity.
8. `EVIDENCE.md` lists every deviation from the documents, each with a proposed ADR amendment or a recorded reason.

**On failure:** a criterion that cannot be met leads to an ADR-005 amendment, a changed design, re-specified and re-tested. It is never worked around in the prototype.

## 7. Known limitations, deferred work and decisions still required

**Not demonstrated by this prototype:**

- **Celery engine lifecycle** is covered by companion item C1, not by the database prototype. The `celery` package is approved (2026-12-16); G2 cannot pass without C1.
- Relay and mailer **processes**: broker behaviour, the visibility timeout, late acknowledgement, the send-deadline rule, HMAC derivation, key rotation, and the rendered-body self-check.
- Runtime behaviour under failover, clock skew or load; production migration tooling (Alembic); CI integration.
- Application-level authorization and GraphQL behaviour.
- **AsyncSession concurrency under concurrent Strawberry resolvers and DataLoaders (`OQ-22`).** Not addressed by any test here; it stays Open until G3.

**Depends on open questions. The prototype does not resolve them:**

| Question | Effect on the prototype | Treatment |
|---|---|---|
| `OQ-22` AsyncSession concurrency strategy (gate G3) | Task 5 uses **one session per unit of work, sequentially**. It makes no claim about concurrent resolvers sharing a session. | Out of scope; G3 |
| `OQ-33` RLS on `users` and `tenants` | The baseline implements the **current** design (no RLS on these tables). | **Optional experiment E1**, after Task 8 and only with approval: a branch adding the candidate policies and `auth_find_user_for_login(email)`, measuring the effect on sign-in and member listing. It produces evidence only; the decision stays Open. |
| `OQ-34` Invitation consumption function | The baseline implements the current §2.4 lookup plus a conditional update by `nexus_app`. | **Optional experiment E2**, with approval: an `invitation_accept_token` variant and the grant reduction. Evidence only; the decision stays Open. |
| `auth_consume_token` itself | Implemented (Task 7) to gather evidence for the **Proposed** §2.8.8.2 | Adoption decided with ADR-005 acceptance |
| `OQ-30` timing values | Placeholders (Global Constraints) | Remains Open |

**Roadmap clarification: applied (2026-12-12).** The [DEVELOPMENT_ROADMAP](../../DEVELOPMENT_ROADMAP.md) G2 row now lets this prototype run while ADR-005 is Proposed. To pass G2: ADR-003 is accepted for its established decisions (excluding §2.9), ADR-004 is accepted if its review criteria are met, and an independent SQL security review is completed. ADR-005 acceptance is a separate decision after G2.

**Approvals:** granted 2026-12-12 for the database prototype (Tech Stack). `celery` 5.7.0, for C1 only: granted 2026-12-16.

## 8. Execution protocol and task sequence

**Method:** subagent-driven development (superpowers:subagent-driven-development).

**Rules:**

1. **Tests first.** Each implementer records the failing test run in `EVIDENCE.md` **before** writing the migration or code. The reviewer rejects a task without that record.
2. **Separation of duties.** For every task, a fresh implementer subagent, then a fresh spec-compliance reviewer and a fresh code-quality reviewer. **No agent reviews or approves its own work.**
   - *Deviations (2026-12-16; EVIDENCE §14.1):* one session implemented Tasks 3 to 8 and C1, which the project owner accepted. Tasks 3 to 8 each had one independent reviewer, who gave two separate verdicts, instead of two reviewers. C1 had one, and a second one for its fixes only. This rule was therefore **not** followed as written.
3. **Independent review of privileged SQL.** Tasks 1 (bootstrap), 3 (guards), 4 (RLS and grants), 6 (mail functions) and 7 (`auth_consume_token`) also get a **separate security reviewer subagent**. It is given the ADR-005 sections, the SQL and the test results, **not** the implementer's reasoning. It checks:
   - the ADR-005 §2.8.3 mandatory controls;
   - the §2.8.6.2 trigger security properties;
   - the §2.8.8 grants;
   - the §2.8.6.4 concurrency requirements.

   A task with an open high-severity security finding does not proceed.
4. **Final review.** Task 9's SQL security review is performed by a reviewer that reviewed **no** earlier task. Its findings, `EVIDENCE.md` and the SQL then go to the **project owner** (or a human security reviewer they designate). Agent reviews are necessary but **not sufficient** for ADR-005 acceptance.
5. **No merging.** Prototype code stays in `prototypes/`, is never imported by or copied into the application, and is archived or deleted after the evidence is accepted.
6. **No automatic acceptance.** No step of this plan changes ADR-005's status. Accepting it is a separate decision by the project owner (§6, Task 9 Step 3).
7. **Credentials and superuser.** The admin connection is used only by bootstrap and `privileged_harness` tests. A reviewer rejects any application-path test that uses it.

**Task sequence**

| Order | Task | Depends on | Security review | Stop point |
|---|---|---|---|---|
| 1 | Task 1: Environment, bootstrap, roles | Approvals (granted) | ✓ | Report the environment (image digest, lock file, plugin choice) before continuing |
| 2 | Task 2: Schema, tables, privilege oracle | 1 | — (the YAML is checked against ADR-005 §2.8.8.4 by the spec reviewer) | — |
| 3 | Task 3: Guard triggers | 2 | ✓ | — |
| 4 | Task 4: RLS, runtime grants, tenant isolation | 3 | ✓ | — |
| 5 | Task 5: Pool reuse via `AsyncSession` | 4 | — | Report the `after_begin`/`AsyncSession` result (ADR-005 §5 risk 2) |
| 6 | Task 6: Mail functions | 4 | ✓ | — |
| 7 | Task 7: `auth_consume_token` | 4 | ✓ | — |
| 8 | Task 8: Interleavings and concurrency | 6, 7 | — (behaviour only; defects found go back to the owning task's security reviewer) | — |
| 9 | Task C1: Celery engine lifecycle | 4, and approval of `celery` | — | `celery` approved 2026-12-16; C1 was built on 2026-12-15 |
| 10 | Task 9: Independent SQL security review and evidence | 1–8 (C1 if approved) | Final independent reviewer | **Project owner review.** Prototype ends; ADR-005 decision is separate. |

The optional experiments E1 (`OQ-33`) and E2 (`OQ-34`) run only after step 10, and only if the project owner asks for them.

**Approvals required before execution (original list, now granted; `celery` on 2026-12-16):**

- the PostgreSQL 18.x container image (exact tag);
- Python packages: `psycopg[binary]` (≥ 3.2.10), `sqlalchemy[asyncio]` 2.x, `pytest`, one asyncio test plugin (`pytest-asyncio` or `anyio`'s plugin; choose one), `pyyaml`;
- permission to start a local container and run database commands.

At the time of this list (2026-12-12), nothing had been installed or executed.
