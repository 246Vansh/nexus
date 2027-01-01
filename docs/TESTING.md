# Nexus — Testing Strategy

| | |
|---|---|
| **Status** | **Approved as the Phase 1 baseline** by the project owner, 2026-12-24, as of commit `22452b7`. Items marked Open, Proposed or Deferred keep that status. Phase 1 is not authorized by this approval |
| **Last updated** | 2026-12-30 (planned tests for stored initial privileges, N3-1 to N3-8, §5.5); before that 2026-12-29 (provenance of a cluster, §5.5; order of the Stage 1 evidence, §9; version-table states L-1, §5.5; evidence policy L-4, §9); before that 2026-12-28 (role inventory and later bootstrap runs, D-11, §5.5); earlier the same day (state of the `lock_timeout` tests, §9); earlier the same day (solo review, SOLO-1, §9); before that 2026-12-25 (conditions for migration tests, §9; fork exception, §13); earlier the same day (**Phase 2 authorized** by the project owner, [DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md) §1.1); earlier the same day (Batches 1 to 5 and the design-decision closures, ADR-005 §6, points 9 and 10; Phase 2 not authorized); earlier the same day (tests for the project-owner decisions in ADR-005 §6, point 9: §5.5 and §10; result for a completed event corrected to `stale`); before that 2026-12-24 (project-owner decisions for A5-4, §5.1 and §5.5; ADR-005 §6, point 8; A5-4 stays Open); earlier the same day (invitation guard, acceptance and late-completion tests, §5.5 and §10, following the project-owner decisions in ADR-005 §6, point 6); earlier the same day (stale-worker rule in §10 aligned with ADR-005 §2.8.5.2; invitation links in Phase 2, Phase 3 and Phase 4, §12; Phase 2 audit and RBAC tests, §6); earlier the same day (testing split between Phase 2 and Phase 3, §5.5; landing pages for email-link tests, §12); earlier the same day; before that 2026-12-12 (revision 2.7) |
| **Related** | [TENANT_ISOLATION](TENANT_ISOLATION.md) §9, [SECURITY](SECURITY.md) §11, [GRAPHQL_ARCHITECTURE](GRAPHQL_ARCHITECTURE.md) §11, [ADR-002](decisions/ADR-002-FRONTEND-QUALITY-TOOLING.md), [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md), [DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md) |

This document defines how Nexus is tested. Its first goal is to prove **tenant isolation (NFR-01)** continuously. Its second goal is to keep the test suite fast enough that developers run it before every push.

Status labels follow [PROJECT_REQUIREMENTS](PROJECT_REQUIREMENTS.md) (Agreed / Proposed / Open / Deferred).

---

## 1. Principles

1. **Real PostgreSQL, never mocks, for anything that touches data.** RLS, composite foreign keys, constraints and triggers exist only in the database. *(Agreed)*
2. **Tests connect as `nexus_app`, the non-superuser application role.** Superusers and table owners can bypass RLS. A test suite that connects as `postgres` would pass every isolation test without testing anything. *(Agreed, review)*
3. **Isolation coverage is enforced by the build, not by memory.** CI fails if an operation or table has no isolation coverage. *(Proposed)*
4. **The test pyramid is deliberate.** Many fast unit tests, a solid layer of database and API integration tests, and a small number of end-to-end journeys. *(Proposed)*
5. **No flaky tests are tolerated in blocking gates.** A flaky test is fixed or quarantined with an owner and a deadline. *(Proposed)*

## 2. Tooling

| Area | Tool | Status |
|---|---|---|
| Python tests | Pytest | Agreed |
| Async tests | `pytest-asyncio` | Approved by the project owner, 2026-12-24 (instead of the proposed AnyIO plugin) |
| HTTP/ASGI testing | `httpx2` against the ASGI app | Approved for API tests only by the project owner, 2026-12-24 (§14) |
| Database | PostgreSQL service in Docker Compose (locally and in CI), same major version as production | Proposed. Testcontainers would be a new dependency and is not proposed. *(2026-12-25)* Exception: migrations never run on a Compose database, only on the cluster of the CI job `database-tests` (§9). |
| Coverage measurement | Not selected | **Open** (a coverage plugin is a new dependency) |
| Property-based testing | Not selected | **Deferred** |
| Frontend unit/component | Vitest + `@nuxt/test-utils` + `@vue/test-utils` | Agreed direction (ADR-002) |
| End-to-end | Playwright | Agreed |
| Accessibility | `@axe-core/playwright` | Agreed direction (ADR-002) |
| Load testing | Not selected | **Open** (Phase 7, `OQ-10`) |

## 3. Test Layers

| # | Layer | Scope | Speed | Runs |
|---|---|---|---|---|
| 1 | **Unit (backend)** | Pure functions: permission maps, policies, rank calculation, task-key formatting, input validation | ms | Every commit |
| 2 | **Database integration** | Repositories, constraints, composite FKs, triggers, RLS policies | ~10 ms per test | Every commit |
| 3 | **Migration** | Alembic upgrade, downgrade, drift | seconds | Every commit that touches models or migrations, in CI only, under the conditions in §9 |
| 4 | **Service integration** | Use cases with authorization, transactions, outbox writes | ~10–50 ms | Every commit |
| 5 | **GraphQL API** | Full ASGI stack: middleware, CSRF, tenant resolution, schema, limits, error model | ~20–100 ms | Every commit |
| 6 | **Tenant isolation matrix** | Every operation × cross-tenant IDs | Generated, parallel | Every commit (**blocking**) |
| 7 | **Authorization matrix** | Every operation × every role | Generated, parallel | Every commit (**blocking**) |
| 8 | **Worker** | `TenantTask`/`PlatformTask` behaviour, outbox relay, idempotency | ~50 ms; plus a few with a real worker | Every commit / merge to main |
| 9 | **Frontend unit and component** | Composables, stores, route guards, components | ms | Every commit |
| 10 | **Contract** | Frontend operations validated against the committed SDL | seconds | Every commit |
| 11 | **End-to-end and accessibility** | Critical journeys in two tenants; axe checks | minutes | Every pull request (**blocking**, ADR-002 §2.2 gate 5) |
| 12 | **Security and load** | Penetration test; load tests | — | Phase 7–8 |

## 4. Database Test Setup (Proposed)

### 4.1 Roles in tests

| Purpose | Role |
|---|---|
| Running migrations to build the test schema (only under the conditions in §9) | `nexus_migrator` |
| Seeding fixture data across tenants | A **separate** seeding connection that sets `app.tenant_id` per tenant (as the migrator does in data migrations). It never shares a connection with the code under test. |
| **The code under test** | **`nexus_app`** — always |
| Catalog checks (§5.1) | Any role that can read `pg_catalog` |

A session-start fixture **asserts** that the connection used by the code under test is `nexus_app` and that the role is `NOSUPERUSER NOBYPASSRLS`. If not, the whole run fails immediately.

### 4.2 Isolation between tests

- Default: each test runs inside an outer transaction that is rolled back at the end. The application's session joins it using SQLAlchemy's savepoint mode (`join_transaction_mode="create_savepoint"`), so code that "commits" in a test commits only to a savepoint.
- Tests that **need real commits** use a truncate-and-reseed fixture instead and are marked so they can run separately. These include connection-pool reuse, outbox relay, worker, and commit-before-response tests.
- Tests are safe to run in parallel across separate databases (one database per worker process). The parallel runner plugin is a new dependency and is **Open**.

## 5. Tenant Isolation Tests (blocking)

### 5.1 Catalog coverage

A test reads `pg_class`, `pg_policies` and the global allow-list and fails if:

- a table has a `tenant_id` column but `relrowsecurity` or `relforcerowsecurity` is false
- a tenant-owned table has no `tenant_isolation` policy, or its policy does not use the `NULLIF(current_setting('app.tenant_id', true), '')::uuid` form
- a `tenant_isolation` policy is limited to some roles (it applies to all), or `member_self_read` applies to any role other than `nexus_app` (ADR-005 §2.3)
- a table is neither tenant-owned nor on the global allow-list; the only exemption is Alembic's version table in the `nexus_meta` schema
- `nexus_app` owns any table, or has `BYPASSRLS`
- `nexus_migrator` has `BYPASSRLS` (unless an ADR-005 amendment allows it)

### 5.2 RLS without the ORM

As `nexus_app`, using raw SQL:

| Case | Expected |
|---|---|
| No `app.tenant_id` on a fresh connection | Zero rows; inserts rejected |
| `app.tenant_id` set and then the transaction ends; a new transaction on the **same** connection | Zero rows; **no error** (the `''` case) |
| `app.tenant_id = A` | Only A's rows |
| Insert with `tenant_id = B` while `app.tenant_id = A` | Rejected by `WITH CHECK` |
| `app.user_id = U` with no tenant set, on `tenant_memberships` | Only U's memberships, in every tenant |
| Same, on any other table | Zero rows |

### 5.3 Connection-pool reuse (Agreed, review)

With a pool deliberately limited to **one connection**:

1. A request for tenant A, then a request for tenant B: B sees no data from A.
2. A request that sets the context and then fails mid-transaction, followed by a request with no tenant: no rows visible.
3. A request that commits and then runs another statement in the same request: the new transaction has the correct context (proves the `after_begin` hook, ADR-005 §2.2).
4. A connection invalidated and reconnected by `pool_pre_ping`: the context is applied on the new connection.
5. Concurrent requests for A and B on a small pool, repeated many times: no cross-tenant rows in any response.

### 5.4 Operation matrix (generated)

- The test harness reads the GraphQL schema and lists **every** query and mutation field.
- Each operation must have a registered isolation case: how to call it as a member of tenant B with tenant A's IDs.
- Expected results: `NOT_FOUND`, an empty result, or `TENANT_NOT_FOUND`. **And** no change to tenant A's data (verified by a snapshot of A's rows before and after).
- **CI fails if any operation has no registered case** (NFR-09). Tenant-less operations are registered explicitly as tenant-less, with their own cases (for example, `myTenants` returns only the caller's memberships).

### 5.5 Other isolation tests

| Test | Proves |
|---|---|
| Forged `X-Nexus-Tenant` (non-member, unknown, suspended, malformed) | All produce the same `TENANT_NOT_FOUND` response |
| Membership deactivated between two requests | The second request is refused (no cache) |
| Composite FK: insert a cross-tenant reference | Integrity error |
| Invitation lookup function | Exact hash only; returns only the documented columns; `EXECUTE` not granted to `PUBLIC`; unknown, expired, revoked and accepted tokens look the same to the client. After acceptance or revocation the hash is cleared, so the function returns no row |
| `TenantTask` given tenant A | Cannot read B; a call without `tenant_id` fails |
| Outbox payloads | Contain only identifiers; never tokens |
| Outbox privileges *(2.1)* | `nexus_app` can insert only for its current tenant context (or `NULL` without one) and cannot `SELECT`, `UPDATE` or `DELETE`; only `nexus_outbox_relay` can read |
| Mail functions *(2.2, extended 2.3)* | *(2.3)* Each of the eight controls in ADR-005 §2.8.3: every function has `search_path = pg_catalog, pg_temp`; `proacl` grants `EXECUTE` to `nexus_mailer` only; `nexus_outbox_relay` and `nexus_app` cannot execute them; *(2.7)* each of `nexus_mail_prepare_owner`, `nexus_mail_token_owner` and `nexus_mail_complete_owner` holds exactly its §2.8.8.1 column privileges and nothing else; nonexistent, non-email, completed and out-of-window event IDs all return the identical `skip`; `mail_record_token` and `mail_mark_sent` refuse a wrong or expired lease. *(2.2)* `nexus_mailer` has **no** table privileges; `EXECUTE` on the mail functions is not granted to `PUBLIC` or `nexus_app`; `mail_prepare` returns only the per-purpose allow-listed fields and `skip` for non-email events and invalid records; `search_path` is pinned |
| Role-versus-operation matrix *(2.6)* | For every role in [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.8.4 and every table, column, function, schema and the database, `has_table_privilege`, `has_column_privilege`, `has_function_privilege`, `has_schema_privilege` and `has_database_privilege` return **exactly** the matrix: every granted privilege is expected, and every expected privilege is granted. The test is generated from the matrix, so a new table without an entry fails. |
| Migration version table *(2026-12-24)* | The `nexus_meta` schema and Alembic's version table in it are owned by `nexus_migrator`. No runtime role, function owner or `PUBLIC` has any privilege on either, and each runtime role's attempt to read the table fails with a privilege error (ADR-005 §2.1). |
| Role attributes and memberships *(2.6)* | `pg_roles`: no runtime role has `rolsuper`, `rolbypassrls`, `rolcreaterole`, `rolcreatedb` or `rolreplication`. `pg_auth_members`: no runtime role is a member of `nexus_migrator`, of any owner role or of any predefined role. `nexus_migrator`'s membership in owner roles is `INHERIT FALSE`. *(2026-12-25)* `rolinherit` is true for the three runtime roles, which are members of no role. |
| Role inventory of the bootstrap and of the P2-1 comparison, tested separately *(2026-12-28; required. Comparison: written; its database tests passed one limited local run on 2026-12-29, which is not Stage 1 evidence. They plant an extra superuser, a changed attribute and an unexpected membership. Missing and renamed roles are so far tested only without a database, where the comparison reports them: this is a limit of the test coverage, not of the comparison. Bootstrap: does not exist)* | Every role in `pg_roles` is the administrator, one of the 13 Nexus roles or an allowlisted predefined role. Each kind of deviation is a difference: an extra or missing role, a second superuser, a renamed role, a changed attribute, an unexpected membership. Renaming the administrator is not. Rule and lists: D-11a, [P2-1-CONSOLIDATED-OWNER-DECISIONS](decisions/P2-1-CONSOLIDATED-OWNER-DECISIONS.md) §5.7.1 |
| Bootstrap under D-11 *(2026-12-28; required, does not exist)* | The situations listed under D-11b, same document, §5.7.2: a later run after application objects exist, the version-table states of L-1 *(2026-12-29)*, unknown superusers, the origin of the cluster, and the default-privilege entry `{nexus_migrator=X/nexus_migrator}`, tested separately in the P2-1 comparison as well. A later run changes nothing in the cluster |
| Provenance of a cluster *(2026-12-29; required, does not exist)* | Within the threat model of P-1, [P2-1-CONSOLIDATED-OWNER-DECISIONS](decisions/P2-1-CONSOLIDATED-OWNER-DECISIONS.md) §5.7.4. **First run:** a new cluster with a pending record is provisioned and the record completed. **Later runs:** the matching cluster is accepted, also several times; the provenance is never replaced, and the record is updated only after every check has succeeded. **Refused, without a change to cluster or record:** a copied, restored or replaced volume; a missing, stale, corrupted or inconsistent record; a pending record beside a cluster that already has Nexus roles; a completed record beside a cluster without Nexus roles. P2-1 verifies the record itself. The ctime signal needs a separately authorized experiment first |
| Stored initial privileges, `pg_init_privs` *(2026-12-30; planned. Neither the rules, the tests nor the test data they need exist; nothing was run and nothing is authorized)* | Rules N3-1 to N3-8, [P2-1-CONSOLIDATED-OWNER-DECISIONS](decisions/P2-1-CONSOLIDATED-OWNER-DECISIONS.md) §5.10. **Invalid live entries, with and without a supplied manifest:** an ACL with one dimension and no items; a zero-dimensional empty ACL; an item without privileges; a repeated grantor and grantee, also with conflicting grant options; a grant option without its privilege; unknown privilege bits. Each must be a difference, the report must be incomplete and not pass, inspection must continue, and no found manifest may be returned. **The one-dimensional case must first prove its own input:** `array_ndims` = 1 and `cardinality` = 0. **The zero-dimensional case must prove** that `array_ndims(...) IS NULL` fails validation. **Other differences** before and after an invalid entry must all stay in the report. **Unreadable data or a database error** must abort without a report. **Supplied manifest:** duplicate records, duplicate or unsorted ACL entries, an empty or NULL `initprivs`, and any format other than the integer 2 must raise `ManifestError` before the comparison. **Writer:** any invalid data must raise `ManifestError` and leave no file. **Limit:** a grant option without its privilege and unknown bits cannot be written as SQL text, so only in-memory tests are planned for them. A test with a malformed stored row would need separate authorization |
| `PUBLIC` revocations *(2.6)* | `PUBLIC` has no `CONNECT`/`TEMPORARY` on the database and no `CREATE` on schemas. *(2026-12-25)* Nor has it `CONNECT` or `TEMPORARY` on `postgres`, `template1` or `template0`: each Nexus login role's attempt to connect to `postgres` or `template1` is refused. No function in the application schema is executable by `PUBLIC`. |
| Parameter privileges *(2.6)* | `pg_parameter_acl` grants `SET` on `session_replication_role` to no role |
| Guard triggers *(2.6)* | `pg_trigger`: each of the nine guarded tables (`outbox_events`, `auth_tokens`, `invitations`, `sessions`, `user_credentials`, `users`, `tenants`, `tenant_memberships`, `audit_events`; ADR-005 §2.8.6.2) has `zz_guard_<table>` for `INSERT`, `UPDATE` and `DELETE`, with `tgenabled = 'A'` (always), sorting last among `BEFORE` row triggers. The trigger function is owned by `nexus_migrator`, has `prosecdef = false`, `proconfig` containing the fixed `search_path`, and no `PUBLIC` `EXECUTE`. `pg_class.relowner` of each guarded table is `nexus_migrator`. No runtime role has `TRIGGER` or `TRUNCATE` on any table. |
| `SECURITY DEFINER` allow-list *(2.6)* | The set of functions with `prosecdef = true` equals the reviewed allow-list of nine functions *(2026-12-25)*: the invitation lookup, `mail_prepare`, `mail_record_token`, `mail_mark_sent`, `mail_mark_failed`, `outbox_mark_completed`, `outbox_mark_failed`, `auth_consume_token` and `global_security_event_record`. Each has a fixed `search_path` and the expected owner. |
| Function ownership *(2.7)* | `pg_proc.proowner`: `mail_prepare` → `nexus_mail_prepare_owner`, `mail_record_token` → `nexus_mail_token_owner`, `mail_mark_sent` → `nexus_mail_complete_owner`, the invitation lookup → `nexus_invitation_lookup`, `auth_consume_token` (adopted 2026-12-25) → `nexus_token_consume_owner`. Each owner owns **exactly one** function and no table, schema, sequence or trigger (`pg_class`, `pg_namespace`, `pg_trigger` ownership checks). *(2026-12-25)* `mail_mark_failed` → `nexus_mail_fail_owner`, `outbox_mark_completed` → `nexus_outbox_complete_owner`, `outbox_mark_failed` → `nexus_outbox_fail_owner`, `global_security_event_record` → `nexus_security_event_owner`. The `SECURITY DEFINER` allow-list is updated to these nine functions; any other `prosecdef = true` function fails the build. |
| Owner roles are isolated *(2.7)* | For each owner: `rolcanlogin`, `rolsuper`, `rolbypassrls`, `rolcreatedb`, `rolcreaterole`, `rolreplication` all false; `rolinherit` false. `pg_auth_members`: the owner is a member of no role; its only member is `nexus_migrator` with `inherit_option = false`, `set_option = true`, `admin_option = false`. **No runtime role** (`nexus_app`, `nexus_outbox_relay`, `nexus_mailer`) is a direct or indirect member of any owner role (recursive membership query), and `pg_has_role(runtime, owner, 'USAGE')` and `pg_has_role(runtime, owner, 'SET')` are false. |
| Owner privileges exact *(2.7)* | Generated from [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.8.1–§2.8.8.2: for every owner, table and column, `has_column_privilege` for `SELECT` and `UPDATE` equals the specification; `INSERT`, `DELETE`, `TRUNCATE`, `REFERENCES` and `TRIGGER` are false everywhere, *(2026-12-25)* with one exception: `nexus_security_event_owner` has `INSERT` on `global_security_events`, on every column except `occurred_at` (ADR-005 §2.8.8.1, §2.8.8.4); the owner has no `CONNECT` and no `TEMPORARY`. The RLS policies for each owner (`pg_policy`) match the specification by role, command and expression; there are **no** policies on `auth_tokens`, `users` or `tenants`. `tenant_isolation` also applies to the owners (ADR-005 §2.3): with `app.tenant_id` set, each mail function still acts only on the invitation linked to its event. |
| Cross-function isolation *(2.7)* | With a test harness that can `SET ROLE` to each owner: the prepare owner cannot update `token_hash` or `mail_send_generations`; the token owner cannot update lease or completion columns or read `users`; the complete owner cannot read `token_hash` or update lease columns or `token_hash`. Each attempt fails with a privilege error, not only a guard error. |
| Guard triggers cannot be disabled or replaced *(2.7)* | Connected as each runtime role: `ALTER TABLE … DISABLE TRIGGER`, `DROP TRIGGER`, `CREATE OR REPLACE FUNCTION` on a guard function, `CREATE TRIGGER`, `CREATE RULE`, `SET session_replication_role = replica`, `TRUNCATE` and `SET ROLE` to `nexus_migrator` or any owner all fail. `pg_trigger.tgenabled = 'A'` is unchanged afterwards. |
| No unintended `PUBLIC` grants *(2.7)* | For the database, the application schema, every table, column and function: `PUBLIC` holds no privilege (`aclexplode` over `pg_database.datacl`, `pg_namespace.nspacl`, `pg_class.relacl`, `pg_attribute.attacl`, `pg_proc.proacl` finds no grantee `0`). The default ACL (`pg_default_acl`) for `nexus_migrator` revokes function `EXECUTE` from `PUBLIC`. |
| Identity-table grants *(2.7)* | `nexus_app` can update only the columns listed in §2.8.8.3. Updating `users.email`, `users.status`, `tenants.slug`, `tenants.status`, `tenants.plan`, `user_credentials.user_id`, `kind`, `identity_provider_id` or `subject` fails. *(2026-12-24)* On `tenant_memberships`, only `role` and `status` can be updated. Supplying a protected timestamp (ADR-005 §2.8.6.2), or `outbox_events.attempts` or `last_error`, in an `INSERT` fails with a privilege error; leaving them out succeeds and stores the default. `DELETE` on `users`, `tenants`, `user_credentials` and `tenant_memberships` fails. Multi-organization behaviour still works: one user with memberships in two tenants appears in both member lists, and `myTenants` returns both. |
| Guard behaviour, every role *(2.6)* | For `nexus_app`, `nexus_outbox_relay`, each of the three mail owners (through its function) and `nexus_migrator`: each forbidden transition in §2.8.6.2 raises an error. Examples: inserting `auth_tokens` with a `token_hash`; `nexus_app` setting `invitations.token_hash` to a value; the relay deleting an incomplete email event inside its window; `nexus_app` deleting an unexpired token. For `invitations` *(2026-12-24)*, every rule in ADR-005 §2.8.5.5 and §2.8.6.2 is tested for each case: unsent insert, insert with a send, first send, resend, cancelled send, and an unrelated update of an expired invitation (allowed). *(2026-12-24)* Every other rule in ADR-005 §2.8.6.2 is also tested, for `nexus_migrator` as well as the runtime roles that can reach it: a protected timestamp earlier or later than the transaction start is refused on each of the eight tables; `attempts` other than 0 or a `last_error` on insert; a `consumed_at` or `superseded_at` before the transaction start; a session inserted with `revoked_at`; a changed `id` on `sessions` or `user_credentials`; a changed `id`, `tenant_id`, `user_id` or `joined_at` on `tenant_memberships`; a changed, removed or reordered entry in `mail_send_generations`. Retention and window limits hold whatever the session's time zone. Allowed transitions succeed. Repeated with `session_replication_role = replica` in a superuser-only test harness, the guards still fire. |
| RLS boundary *(2.1)* | Documented limitation, not a passing test: arbitrary SQL as `nexus_app` can set any context (ADR-005 §2.3.1). A static check rejects string-built SQL. |
| Cache keys | Every Redis access goes through the key-builder helper (static check or test) |

**Phase 2 and Phase 3 (project owner, 2026-12-24, [DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md) §1.1, C5).** Phase 2 has no GraphQL tenant-management API. It proves tenant operations (tenant creation, invitation and acceptance, membership checks, tenant switching) with service-level integration tests on real PostgreSQL with RLS, as `nexus_app`. Phase 3 verifies the same behaviour through the GraphQL API, including the responses the client receives. No test in this document is removed.

## 6. Authorization Tests (blocking)

- A generated **role matrix**: every operation × tenant role (`owner`, `admin`, `member`, `guest`) × project role where relevant → allowed or denied, compared with the permission map in code. *(2026-12-25)* For Phase 2, the map itself is compared with the approved table in [SYSTEM_ARCHITECTURE](SYSTEM_ARCHITECTURE.md) §7.1, including that an Admin cannot invite, resend or revoke for the Owner or Admin role.
- *(2026-12-25)* Creating a tenant requires a verified email and makes the creator its Owner. Accepting an invitation for an active membership leaves that membership unchanged. Every reserved slug is refused.
- **Visibility through edges (DataLoaders):** a `guest` who is not a member of a private project cannot reach any of its tasks, comments or labels through **any** path: top-level queries, `node(id:)`, `Comment.task`, `Notification.subject`, `Task.parent`, search results, and so on. The list of edges is generated from the schema.
- Field-level rules: for example, `TenantMembership.email` is not returned to guests; invitation tokens are never readable.
- Sensitive operations: last-owner removal blocked; role elevation owner-only; tenant deletion requires the owner.
- *(2026-12-24)* **Phase 2, at the service and database level** ([DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md), Phase 2 exit criteria 8 and 9): the role matrix for the tenant-level operations built in that phase, and audit logging in the tenant-scoped `audit_events` table: required `OQ-19` events with verified tenant context are recorded (for those without it, see the next entry and [DATABASE_DESIGN](DATABASE_DESIGN.md) §4.6.1), records are tenant-isolated and append-only for `nexus_app`, and only Owners and Admins can read their own tenant's records. The GraphQL parts of this section follow in Phase 3.
- *(2026-12-24)* **`global_security_events`** is a separate table for security events without verified tenant context, and is tested separately from `audit_events` ([DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md) §1.1, C12 to C14 and C16, and Phase 2 exit criterion 8):
  - **No runtime reader is approved, and no runtime role may write directly**; this excludes `SELECT` and `INSERT` for `nexus_app`, which may only execute the writer function *(2026-12-25)*. Tests prove that no runtime role has any access beyond what the project owner has approved, and that tenant Owners and Admins cannot read the records.
  - Tests may inspect the records only through a test-only privileged connection, in isolated test environments. That connection **must never be used in production**; it is not a runtime role and approves no reader.
  - Tests also prove that the required events are recorded, including failed sign-ins, and that the records are append-only. A failed sign-in is recorded although its request was rolled back; if that write fails, the response is unchanged and an alert is raised. A reset request for an unknown account is recorded with the same response as for a known one. No row contains a submitted address. `reason_code` is one of the four approved codes for a failed sign-in and NULL for every other event.
  - *(2026-12-25)* No runtime role has any privilege on the table; rows are written only through the dedicated function. `UPDATE`, `DELETE` and `TRUNCATE` fail for every role, including the table owner.
  - *(2026-12-25)* The design is approved ([DATABASE_DESIGN](DATABASE_DESIGN.md) §4.6.1). **Phase 2 audit logging stays incomplete** until it is implemented and tested.

## 7. Transaction and Concurrency Tests

| Test | Proves |
|---|---|
| A mutation that writes and then returns a domain error member | **Nothing is committed** (rollback-only, ADR-005 §2.7) |
| A commit that fails (forced constraint failure at commit time) | The client receives an error, not a success; the serialized success body is discarded |
| A forced response-serialization failure *(2.1)* | The transaction is rolled back and an error is sent (lifecycle: execute → serialize → commit/rollback → send) |
| Two top-level mutation fields in one operation | Rejected at validation |
| `updateTask` with a stale `expectedVersion` | `ConflictError`; no write |
| Concurrent task creation in one project | Task numbers are unique and gap-free |
| **AsyncSession concurrency guard** (strategy from ADR-005 §2.5) | A query with sibling fields and multiple loaders under load raises no concurrency errors; a resolver that touches the session directly is caught |
| Query counts | List resolvers stay within a fixed number of queries (N+1 regression check) |

## 8. GraphQL API Tests

- **SDL snapshot.** The exported schema is committed. CI fails on an unreviewed change.
- **Error model.** Unhandled exceptions are masked to `INTERNAL_ERROR` with a `request_id`. No SQL, stack traces or internal names in responses.
- **Limits.** Depth, alias and token limits; maximum page size; request body size; batching disabled.
- **Trusted documents** (ADR-007, from Phase 4). Unknown hashes and raw documents are rejected in production mode.
- **CSRF and transport** (ADR-003 §2.6). Missing `X-Nexus-Client` → rejected. Wrong content type → rejected. `GET` → rejected. Foreign `Origin` → rejected. The same rules apply to `/auth/*`.
- **Cookies.** The session cookie has the `__Host-` prefix, `Secure`, `HttpOnly`, `Path=/`, `SameSite` as configured, and no `Domain`.

## 9. Migration Tests

**Where and when these tests may run** *(project owner, 2026-12-25; all conditions: [DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md) §1.1)*. This applies to every test, in any section, that executes Alembic `upgrade`, `downgrade` or `stamp`, including to build a test schema:

- Only in the CI job `database-tests`, on its own disposable cluster. Never on a developer's machine, even with the same cluster name, and never on a Compose, staging or production database.
- Only for trusted pull requests and pushes to `main`, not for pull requests from forks, unless a safe execution policy is approved separately.
- Only after every technical prerequisite is implemented and independently verified; the project owner reviews the evidence (SOLO-1, [DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md) §1.1). In Stage 1, the migration `lock_timeout` and P2-1 are verified without executing a migration. The method for this is not yet proven.
- *(2026-12-29)* **Formal P2-1 comparison evidence** is collected in the qualifying Stage 1 CI run, and only after package BP and the verification that follows it (order: [PHASE_2_PLAN](PHASE_2_PLAN.md) §3). Earlier checks of the image digest and of the catalog access are preparation. They do not replace S1-18 and S1-19, which run in full in that CI run ([P2-1-CONSOLIDATED-OWNER-DECISIONS](decisions/P2-1-CONSOLIDATED-OWNER-DECISIONS.md) §5.7.4). After that run come, in this order: the independent manifest reproduction (T-8); the owner review of the reproduced manifest and the resolution of findings; the explicit owner decision on D-22b; the separate formal acceptance of Stage 1. Neither of the last two implies the other (same document, §5.3.1). Stage 1 acceptance requires that D-22b is explicitly approved. After a material change, the complete CI run, T-8 and the full owner review are repeated; the earlier evidence is historical only (L-4, same document, §5.3.2).
- Test-only migrations are included. Where they are stored is unresolved and needs a separate review. `0001` runs only as a prerequisite of a test-only or Phase 2 migration, never by itself.

The tests below that execute a migration belong to Stage 2.

- `alembic upgrade head` on an empty database.
- `alembic downgrade` one step and `upgrade` again for the newest revision.
- *(2026-12-25; future requirement; this test, with real migrations, does not exist. Implementation status of the timeout: [DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md) §1.1)* The test must prove that `lock_timeout` is 2 seconds in every migration transaction before Alembic accesses its version table, and does not outlast the transaction; and that a migration that waits longer for a lock fails, rolls back completely and is not retried ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.6).
- A drift check: the models and the migrated schema must match (Alembic's comparison). Objects Alembic cannot compare (policies, grants, functions) are covered by §5.1.

## 10. Worker Tests

- Task functions are called directly with explicit arguments (no `task_always_eager`, which hides serialization and context problems).
- A small number of tests run a **real worker** in Docker Compose, to check engine creation after fork, serialization and retry settings.
- Idempotency: each task run twice produces one effect (one email, one notification).
- *(2.1)* Token-issuing email tasks (ADR-005 §2.8.2): a retry after a simulated partial delivery derives the **same** token and stores the same hash; a retry for a superseded, consumed or expired token, or for an invitation that was resent, accepted or revoked, sends nothing; `expires_at` never changes on retry; consumption is single-use under concurrency.
- *(2.2)* HMAC canonical encoding: fixed test vectors; changing any single bound field (purpose, event, tenant, user, subject, expiry, key ID) changes the token; absent tenant or user is not confused with any UUID.
- *(2.2)* Lost acknowledgement: the provider accepts, `mail_mark_sent` is skipped, and the retry sends the identical token with the same idempotency key and `Message-ID`.
- *(2.2)* Key rotation: a record created before rotation still derives its original token after rotation. A retirement check refuses to retire a key that still has deliverable records. The compromise procedure supersedes all of that key's unconsumed records.
- *(2.2)* `mail_record_token` returns `mismatch` when a different hash is already stored, and nothing is sent.
- *(2.7; `auth_consume_token` adopted and contract approved 2026-12-25, [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.8.2)* **Application token verification cannot bypass the rules.**
  - `nexus_app` cannot `SELECT auth_tokens.token_hash` or `UPDATE consumed_at` (privilege error).
  - `auth_consume_token` returns NULL, and changes nothing, for each of these cases: a wrong purpose (a reset token presented as verification and vice versa); an expired token; a consumed token; a superseded token; an unknown hash; a purpose not on the fixed list.
  - *(2026-12-25)* A token of a disabled user is refused with the same uniform result (ACT-2). A token that expires while the call waits for the row lock is refused (A5-5a). The function owner can read only `id` and `status` of `users`.
  - *(2026-12-25)* If the application change after a consumption fails, the consumption rolls back with it and the token stays usable. Consuming a token for an already verified email succeeds and leaves `email_verified_at` unchanged. Two resets of one user at the same time do not deadlock.
  - *(2026-12-25)* Query plans prove that neither an unknown hash nor a valid password reset reads all of `auth_tokens` (P2-9).
  - A valid call returns only the `user_id` and sets `consumed_at` once. For `password_reset`, it also supersedes the user's other unconsumed reset tokens.
  - N concurrent calls with the same hash: exactly one returns a `user_id`.
  - The raw token never reaches the database: a statement-log capture during the test contains only the hash.
  - If the application transaction rolls back after the call, the token is **not** consumed.
- *(2.3)* **Simultaneous token consumption** (integration, real PostgreSQL, separate connections as `nexus_app`): N concurrent requests present the same valid token, for each purpose (verification, reset, invitation acceptance). Exactly one succeeds; all others receive the uniform failure response; the side effect happens once (one verified flag, one password change with one session revocation, one membership). Repeated with a token that was superseded during the race.
- *(2026-12-24)* **Invitation acceptance checks** (service level, as `nexus_app`; ADR-005 §2.4, §2.8.2 f): acceptance is refused with the uniform response, and changes nothing, when `expires_at` or `token_expires_at` has passed (each tested alone, with test-only setup that bypasses the guard); when the tenant is `suspended` or `pending_deletion`; when the user was disabled after the session check; and when the user's email is unverified or does not match. An address that differs only in case matches. Invitation emails are stored in lowercase, and the database refuses any other form. After acceptance or revocation, `token_hash` is NULL; the guard refuses either change without clearing it. An invitation that expires while acceptance waits for the row lock is refused (A5-5a, 2026-12-25).
- *(2026-12-25)* **Invitation integrity** (A5-2; ADR-005 §6, point 9): two invitations cannot reference the same non-NULL `current_send_event_id`; an inviter without a membership in the same tenant is refused by the foreign key; the sending service refuses an inviter whose account is disabled or whose membership is not active.
- *(2.3)* **Compromised-key invalidation** (integration): issue verification, reset and invitation tokens under key `K1`, plus one under `K2`; run the emergency-invalidation runbook for `K1`. Afterwards every `K1`-derived token is rejected at consumption; pending `K1` email events are closed as `cancelled` and nothing more is sent for them; the mailer refuses to derive with the revoked `K1`; the `K2` token still works; affected invitations can be resent and the new link works. *(2026-12-25)* The runbook runs as `nexus_migrator`, not as a superuser. Its temporary RLS policies are gone afterwards, also after a forced error, and exactly one key-compromise event is recorded.
- *(2026-12-25)* **Sessions and sign-in** ([ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md) §2.10): both sides of the 24-hour and 14-day limits; the idle limit never passes the absolute one; a password change needs the current password, ends the other sessions and renews the current one; both sides of the limits per account and per IP address, the same for unknown addresses; sign-in, registration and reset are refused while Redis is unavailable, and existing sessions continue.
- *(2026-12-25)* **Members and tenant header:** an Admin cannot deactivate an Owner or Admin; two Owners deactivating each other at once leave one active Owner; an accepted invitation reactivates a deactivated membership with the invited role; a tenant-less operation with the header returns `TENANT_HEADER_NOT_ALLOWED`; the set of tenant-less fields matches the approved list.
- *(2.3, revised 2.4)* Relay-to-mailer messages contain only `{event_id, dispatch_generation}` (message capture asserts the exact payload shape); the relay process configuration contains no token key.

**Mail delivery protocol (revision 2.4, [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.4).** Integration tests against real PostgreSQL with the real roles; the email provider is a test double that records calls and can be made to fail or stall.

| Test | Requirement |
|---|---|
| Token hash persisted before delivery | The provider double, at the moment it receives a message, queries the database through a separate connection: the hash of the token in the email body is already **committed** in `auth_tokens` (or `invitations`). The token in the email is valid immediately on receipt. No plaintext token appears in the database, task arguments, task results or captured logs. |
| Expired lease reclamation | Worker A claims (generation g) and stops. Before expiry, a second `mail_prepare` returns `busy`. After expiry, worker B's `mail_prepare` succeeds with generation g+1, derives the same token, and `mail_record_token` returns `send` with the same hash. |
| Stale worker rejection | After B holds g+1: A's `mail_record_token` with g returns `stale` and writes nothing; A sends nothing. On an incomplete event, `mail_mark_sent` with g is accepted as a completion report only if g received `send` from `mail_record_token` (g is in `mail_send_generations`), whether or not its lease is still live; otherwise it returns `rejected` and writes nothing. A generation greater than current never received `send`, so it is rejected (ADR-005 §2.8.5.2). |
| Two concurrent mailers, same event | Two workers call `mail_prepare` for the same message simultaneously (separate connections, synchronized start): exactly one obtains a lease, the other gets `busy`; exactly one provider call is made; the final state is one `sent` completion. Repeated many times to expose races. |
| Arbitrary or undispatched event ID rejected | `mail_prepare` returns the identical `skip` and creates **no lease** (`mail_lease_generation` unchanged) for: a random UUID; an existing email event not yet dispatched by the relay; a dispatched event with a wrong (lower or higher) `dispatch_generation`; a business event of another tenant; a completed event. `nexus_app` cannot insert an event with `dispatched_at` set or a non-zero generation; the definer role cannot update `dispatched_at` or `dispatch_generation`. |
| Crash between token preparation and delivery | Worker stops after `mail_record_token` commits and before the provider call. After lease expiry, the retry derives the same token, `mail_record_token` returns `send`, exactly one email with the original link is sent, and no second token exists. |
| Relay crash after dispatch commit, before publish | No message is published; the redispatch sweep re-dispatches with `dispatch_generation + 1`; an old message carrying the previous generation is rejected with `skip`. |

**Delivery protocol security review (revision 2.5, [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.5).** Same harness. Interleavings are forced deterministically (two connections, with one held at a point by a lock it cannot obtain until the test releases it), not left to timing.

| Test | Requirement |
|---|---|
| Stale report requires a send-authorized generation | A claims g and crashes **before** `mail_record_token`; B claims g+1. `mail_mark_sent(e, g, …)` returns `rejected` and writes nothing. If A had received `send` for g, the same call returns `recorded`. |
| Stale report cannot touch lease or hash | After a stale `recorded`, `mail_lease_generation`, `mail_lease_until`, `mail_lease_holder` and `token_hash` are unchanged; B's subsequent `mail_record_token` returns `stale` (the event is completed; A5-1d) and B sends nothing |
| Completion is write-once | A second `mail_mark_sent` with the same provider ID returns `already_recorded`; with a different ID, `already_recorded_other`; neither changes `mail_completed_at`, `mail_provider_message_id` or `mail_completed_generation`. A report after `mail_prepare` closed the event as `skipped` leaves the outcome `skipped`. |
| Completion after the invitation ended *(2026-12-24)* | A generation that received `send` reports after the invitation was accepted, revoked or resent and its hash cleared: `mail_mark_sent` returns `recorded` if the event is still incomplete. No stored hash is required (ADR-005 §2.8.5.2) |
| Provider-ID format | Empty, oversized or non-printable IDs return `rejected` |
| Ambiguous provider outcome | The provider double times out after accepting: the mailer does **not** call `mail_mark_sent`; the retry sends the identical link |
| Guard triggers | As each mail owner (through its function, and directly in a privileged test harness): changing a set `token_hash`, clearing it, changing `purpose`, `user_id`, `expires_at`, `key_id`, the invitation send fields, decrementing or skipping a generation, or changing a completed event's completion columns each raises an error. `nexus_app` can still clear an invitation hash on resend, acceptance and revocation. A catalog test asserts the triggers exist and are enabled. |
| Purpose and key binding | An event whose `event_type` purpose differs from its record's purpose yields `skip` and an alert, with exactly one database warning from the function that detects it (`mail_prepare` or `mail_record_token`; A5-1c); a `key_id` differing from the record's fixed key yields `mismatch`; neither records a token |
| Tenant binding *(2026-12-25, A5-2b)* | An invitation whose `tenant_id` differs from its event's yields `mismatch` and exactly one database warning without sensitive values; neither the invitation nor the event is modified, and nothing is sent. No result or warning contains a tenant identifier. The owner of `mail_record_token` can read only the `tenant_id` columns it needs, not the whole tables (catalog test) |
| Input and limit results *(2026-12-25)* | A hash of unexpected length yields `mismatch` (A5-1a). When 3 send generations are recorded for the event, a further generation yields `skip` and is not added (A5-1b). The supplied value is not exposed |
| Invitation token input *(2026-12-25, A5-1e)* | `mail_prepare` returns no `user_id` for an invitation, also when the invitee has an account or registers between two attempts; both attempts derive the same token |
| No arbitrary record creation | No mail owner has `INSERT` on `auth_tokens` or `invitations` (catalog test); `mail_record_token` for an event with no linked record returns `skip` |
| Rendered-body self-check | A deliberately corrupted template that alters the token in the link makes the mailer refuse to send and alert |
| Claim race: relay redispatch vs `mail_prepare` | Both orders forced. Relay first: the mailer's claim with g returns `skip`. Mailer first: the relay finds a live lease and does not redispatch. Never both a lease and a new generation. |
| Claim race: two `mail_prepare` on one row | The second waits, re-evaluates and returns `busy`; `mail_lease_generation` increased by exactly 1 |
| Late publish by an old relay | `{e, g}` published after g+1 committed returns `skip`; only the g+1 message yields a lease |
| `busy` recovery | The holder abandons without sending; the `busy` message was dropped; the redispatch sweep recovers and exactly one email is sent |
| Isolation level | The mailer's connections report `READ COMMITTED`; with `REPEATABLE READ` forced, a contended claim fails safely (no double lease) |
| Connection settings *(2.6)* | The relay, the mailer and `nexus_app` report `READ COMMITTED`; `lock_timeout` and `statement_timeout` are set for the relay and the mailer; `idle_in_transaction_session_timeout` is set on the cluster ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.6.4). *(2026-12-25)* `statement_timeout` is 5 seconds by default for `nexus_app` and in API transactions, and 30 seconds in ordinary worker transactions and for the relay and the mailer. After a worker transaction ends, by commit or rollback, the next transaction on the same pooled connection starts from the defaults. `lock_timeout` is 3 seconds for the API and 5 seconds for ordinary workers, the relay and the mailer; an API lock wait ends with `55P03`, not with the statement timeout; `idle_in_transaction_session_timeout` is 60 seconds |
| Snapshot discipline in multi-statement functions *(2.6)* | Interleave a supersession (or a reclaim) between the first and the last statement of `mail_record_token`, and between `mail_prepare`'s claim and its record check: no hash is stored for a superseded record, and no write happens under a lease that was lost |
| Lock order and deadlock retry *(2.6)* | The compromise runbook and `mail_record_token` run concurrently on the same event and record: no deadlock occurs, or one occurs and the retried transaction succeeds; final state consistent |
| Redispatch resets `dispatched_at` *(2.6)* | After one redispatch, the next sweep cycle does **not** re-dispatch the same event; `attempts` stops at the relay redispatch limit (`OQ-30`: 8 retries, not counting the initial dispatch). The interval starts at 30 seconds and doubles for each further retry, with ±20% jitter, up to at most 15 minutes, and no redispatch happens outside the 72-hour delivery window |
| Permanent failure *(2026-12-25)* | An incomplete event fails permanently when its 8 retries are exhausted or its delivery window ends, whichever comes first, and immediately on a definitive, non-retryable rejection. It is then neither redispatched nor sent, and no send generation is added. The retries count as exhausted only after the last retry's waiting period, with no live lease. `failed_at` is generated by the database, never changes, and cannot be supplied by the application. No event ever has both a completion timestamp and `failed_at` |
| `mail_mark_failed` *(2026-12-25)* | Only `nexus_mailer` can execute it. It is refused, and changes nothing, for a generation that was not authorized to send, for an event already completed or failed, and for a reason code outside the fixed list |
| Late success report *(2026-12-25)* | `mail_mark_sent` after a permanent failure returns `rejected`, is logged without sensitive values, and changes nothing |
| Relay and terminal timestamps *(2026-12-25)* | `nexus_outbox_relay` cannot `UPDATE` `completed_at` or `failed_at` directly (privilege error); only the two functions it may execute set them, each only when its condition holds on the locked row. `outbox_mark_failed` returns `not_due` before that |
| Terminal-state owners *(2026-12-25)* | Each owner has exactly the columns in ADR-005 §2.8.8.1; `nexus_outbox_complete_owner` cannot see email events, and the two failure owners see only email events. `failure_code` is set exactly when `failed_at` is, only from the fixed list |
| Existing mail functions after a failure *(2026-12-25)* | `mail_prepare` refuses the claim, `mail_record_token` returns `stale`, `mail_mark_sent` returns `rejected`; the event does not change |
| Outbox completion timestamps *(2026-12-25)* | `mail_completed_at` (email events) and `completed_at` (non-email events) are generated by the database and never change; `nexus_app` cannot supply, backdate or change them. `completed_at` is set only after a successful publish, and never for an email event. No automated deletion of outbox events is scheduled before `OQ-11` is resolved |
| Delivery timing *(2026-12-25)* | The provider call ends after 90 seconds at the latest, and the mailer starts it only if at least 105 seconds of the 120-second lease remain. The Celery limits are 120 seconds (soft) and 180 seconds (hard); the visibility timeout is 240 seconds |
| Resend limits *(2026-12-25)* | Within a rolling 24 hours, the fourth send is refused: invitations per invitee and tenant, verification and reset per account. The initial send counts, a redispatch does not, and sends by one tenant do not reduce another tenant's limit for the same invitee |
| Visibility timeout longer than a task *(2.6)* | A message redelivered while the first task still holds the lease yields `busy`; one email is sent |
| Retryable SQLSTATEs *(2.6)* | Injected `40001`, `40P01` and `55P03` errors are retried (or treated as `busy`) without double effects. *(2026-12-25)* This covers the API, ordinary workers, the relay and the mailer |
- *(2.2)* Plaintext tokens never appear in outbox payloads, Celery messages or captured logs (scan with the `nx1.` prefix).
- Outbox relay: events are claimed once even with two relays running (`SKIP LOCKED`), dispatched at least once, and marked dispatched.

## 11. Frontend Tests

| Test | Tool |
|---|---|
| Composables and stores, including the **reset of every tenant-scoped store** | Vitest |
| Route guards (authenticated, tenant member, role-gated) | Vitest + `@nuxt/test-utils` |
| Components, with a mocked urql client | Vitest + `@vue/test-utils` |
| **Tenant switch creates a new GraphQL client** and nothing from tenant A remains visible | Vitest (unit) and Playwright (end-to-end) |
| Rich text rendered without `v-html` | Lint rule (ADR-002) + component tests (from Phase 5) |

## 12. End-to-End Tests (Playwright)

- Journeys: sign-up and verification, sign-in and sign-out, create a tenant, invite and accept, switch tenant, create and move a task (from Phase 5).
- **Two tenants in two browser contexts:** data created in one never appears in the other.
- Session expiry and "log out everywhere".
- Accessibility: axe checks on every main page; serious or critical findings fail the run.
- *(2.6)* The automated scenario below covers only what can run in CI. Acceptance of ADR-003 §2.9 additionally requires the **manual, real delivery-path verification** in [ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md) §2.9.1 (real clients, real gateways, browser-history inspection, canary search across all log sinks).
- *(2.5, conditional on [ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md) §2.9)* **Email-link token transport.**
  - Open a verification, a reset and an invitation link carrying the token in the fragment, and assert:
    - the reverse-proxy access log and API logs contain no token, and no request URL or `Referer` header contains it;
    - after load, `location.href` contains no fragment and the history entry was replaced;
    - the token is not in `localStorage`, `sessionStorage`, cookies or persisted Pinia state;
    - no request goes to a third-party origin;
    - the consuming `POST` carries the token in the JSON body only, and the response is `Cache-Control: no-store`.
  - A plain `GET` of the link (simulating a scanner) does not consume the token.
  - A reload after the fragment was removed shows the "use the link again" state, and the original link still works.
  - *(2026-12-24)* In Phase 2 these checks run against test-only HTML fixtures or a dedicated test harness. Phase 4 repeats them on the production authentication pages and the production invitation-acceptance page ([DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md) §1.1, C2, C6 and C9).
  - *(2026-12-24)* **Invitation links:** Phase 2 verifies fragment preservation through email delivery, and exactly-once token consumption at the service level. The consuming `POST` for an actual invitation link is verified in Phase 3, through the GraphQL invitation-acceptance mutation, where the landing page may be a test-only fixture or a dedicated harness (C9). Phase 2 does not claim complete end-to-end invitation-link verification ([DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md) §1.1, C7).

## 13. CI Gates

The five frontend merge gates of [ADR-002](decisions/ADR-002-FRONTEND-QUALITY-TOOLING.md) §2.2 run on every pull request, **before** merging, in this order; every failure blocks the merge. Checks run after a merge to main are not merge gates and cannot replace any of the five.

| Gate | When | Blocking |
|---|---|---|
| 1. Prettier check | Every pull request | Yes |
| 2. ESLint | Every pull request | Yes |
| 3. Type check (`nuxi typecheck`) | Every pull request | Yes |
| 4. Vitest (frontend unit and component) | Every pull request | Yes |
| 5. Playwright with axe (end-to-end and accessibility) | Every pull request | Yes |
| Ruff, Mypy (strict) | Every pull request | Yes |
| Unit, database, service, GraphQL, migration, worker (direct) | Every pull request; tests that need a migrated database are subject to the fork exception (below) | Yes |
| Isolation catalog, RLS, pool-reuse, operation matrix, authorization matrix | Every pull request | **Yes — never skippable**, with one narrow exception for pull requests from forks (below) |
| Contract (codegen against SDL) | Every pull request | Yes |
| Real-worker tests | Merge to main | Yes (main is fixed before other work continues) |
| Dependency and secret scanning | Every pull request / daily | Tools **Open** |
| Load tests | Phase 7 | Not a gate until `OQ-10` sets targets |

**Tests that need a migrated database** run in the job `database-tests` *(project owner, 2026-12-25; the job does not exist yet)*:

- **Trusted pull requests and `main`:** the job becomes a required check once it exists.
- **Pull requests from forks:** the job is skipped, unless a safe execution policy is approved separately. This is the only exception to the rule that isolation and authorization tests are never skippable, and it also applies to the blocking rules in §3 and §5. It covers only tests that require a migrated database. All other applicable isolation and authorization tests stay mandatory wherever they can run without migrations.
- **Meaning of a skip:** a skipped job is not a failed required check, so the pull request may merge if all other required checks pass. A skipped test is never represented as passed.

## 14. Open Items

| Item | Status |
|---|---|
| Async Pytest plugin (AnyIO vs. `pytest-asyncio`) | **Answered** (project owner, 2026-12-24): `pytest-asyncio` |
| Whether `httpx` is already available or needs approval | **Approved for one purpose** (project owner, 2026-12-19): `httpx` may be used **only** for the HIBP Pwned Passwords breach-check integration against the fixed, approved HIBP endpoint (`OQ-23`, [SECURITY](SECURITY.md) §3), and for that integration's local and CI tests. This does **not** authorize arbitrary outbound HTTP requests or any other endpoint. Other uses, including the ASGI-app testing in §2, are not covered by this approval *(ASGI tests use `httpx2`, next row)*. `argon2-cffi` is also approved under `OQ-23`. *Documentation only: neither dependency has been installed.* |
| `httpx2` for ASGI tests | **Approved for API tests only** (project owner, 2026-12-24): `httpx2==2.18.2`, a development dependency. **Production application code must not use it** without a separate approval. Dependencies, as resolved in the compatibility check: `httpcore2` 2.18.2 and `truststore` 0.10.5 (new), `anyio` 4.16.0 and `idna` 3.22 (already locked). Pin these exact versions when it is added to `backend/pyproject.toml`. *Not installed yet.* |
| Coverage tool and target | **Open** |
| Parallel test runner | **Open** |
| Load-testing tool | **Open** (Phase 7) |
| Development mail sink for email tests | **Answered** (`OQ-25`, project owner, 2026-12-19): **Mailpit**, for development and CI only, never production. The mailer connects over SMTP with **STARTTLS required**. Automated tests retrieve captured messages through **Mailpit's API**. Mailpit runs from an **exact pinned Docker image** tag. No external forwarding and no delivery to real users. The separate relay and mailer processes and the token-hash-before-send rule (ADR-005 §2.8.3–§2.8.4) are unchanged. **Still Open:** the production email provider (`OQ-08`), and approval of any SMTP client library and of any HTTP client used to call the Mailpit API. The `httpx` approval above covers only the HIBP check, **not** Mailpit API access. *Documentation only: nothing installed.* |
