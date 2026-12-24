# ADR-005: Row-Level Security, Database Sessions, Transactions and the Transactional Outbox

| | |
|---|---|
| **Status** | **Accepted** by the project owner, 2026-12-22, for §2.1–§2.4 and §2.6–§2.8, **excluding `auth_consume_token`, which stays Proposed** (acceptance record in §6; scope clarified by the project owner, 2026-12-24). A5-1, A5-2, A5-4 and A5-5 stay Open; A5-3 is **Closed** (2026-12-24, documentation only; §6, point 7). **§2.5 (AsyncSession concurrency strategy) stays Open until the prototype in §2.5.4 is complete (`OQ-22`, gate G3), and the §2.7 transaction-owner mechanism stays Open.** |
| **Date** | 2026-12-12. Amended in revision 2.1: outbox relay least privilege (§2.1, §2.8.1); RLS security boundary (§2.3.1); transaction lifecycle order (§2.7); email-task idempotency (§2.8.2). Amended in revision 2.2: canonical HMAC input, binding, key rotation and retirement, consumption and supersession (§2.8.2); email recipient resolution through narrowly scoped functions and the `nexus_mailer` role (§2.1, §2.8.1, §2.8.3). Amended in revision 2.3: relay/mailer process split agreed (`OQ-28`); mandatory mail-function controls, claim lease and exhaustive owner privileges (§2.8.3); key states, emergency invalidation and safeguard checklist (§2.8.2 g–h). Amended in revision 2.4: mail delivery protocol (§2.8.4): sequence and transaction boundaries, hash-persistence options, relay claim verification, fenced leases, crash behaviour. Amended in revision 2.5: security review of the protocol (§2.8.5): completion only for send-authorized generations, write-once provider identity, purpose and key checks, isolation-level and redispatch requirements, guard triggers. Amended in revision 2.7: mail-function owner split (§2.8.8.1, resolves `OQ-32`); proposed `auth_consume_token` (§2.8.8.2); identity-table grant review (§2.8.8.3); final privilege matrix (§2.8.8.4). Amended in revision 2.6: database security boundary review (§2.8.6: trigger hardening, insert/delete guards, role-versus-operation matrix, concurrency requirements) and email-provider capabilities (§2.8.7, clarifies `OQ-08`). Amended 2026-12-16 (project owner's decision, from G2 prototype evidence): order of the lease claim and the linked-record check in `mail_prepare`, and closure of an event without a valid record (§2.8.4.3; §2.8.6.4, requirement 2); the status stays Proposed. Amended 2026-12-19: development mail sink recorded (`OQ-25`, §2.8); the status stays Proposed. §2.5 and the §2.7 mechanism remain **Open**. 2026-12-22: **accepted by the project owner** for §2.1–§2.4 and §2.6–§2.8 (§6); §2.5 and the §2.7 mechanism remain **Open**. 2026-12-24: acceptance scope clarified by the project owner (§6, point 5); `auth_consume_token` stays **Proposed**. 2026-12-24: implementation phase of the outbox and Celery foundation confirmed as Phase 2 (§2.8); no mechanism changed. 2026-12-24: `OQ-33` evidence text corrected (§2.8.8.3); `OQ-33` stays **Open**. 2026-12-24: project-owner decisions on invitation expiry, acceptance and the `invitations` guard recorded (§2.4, §2.8.2, §2.8.4.3, §2.8.5.2, §2.8.5.3, §2.8.5.5, §2.8.6.2, §2.8.6.4; §6, point 6); A5-3 and A5-4 stay **Open**. 2026-12-24 (later the same day): A5-3 **Closed** by the project owner (§6, point 7); A5-1, A5-2, A5-4 and A5-5 stay **Open**. |
| **Resolves** | `OQ-15` (RLS adoption), `OQ-17` (worker DB access), `C-03` |
| **Related** | [TENANT_ISOLATION](../TENANT_ISOLATION.md) §5, [DATABASE_DESIGN](../DATABASE_DESIGN.md) §6, [SYSTEM_ARCHITECTURE](../SYSTEM_ARCHITECTURE.md) §4, §8, §9, [ADR-004](ADR-004-TENANT-RESOLUTION.md), [TESTING](../TESTING.md) |
| **Blocks** | Phase 2 (§2.1–§2.4, §2.6–§2.8); Phase 3 (§2.5) |

## 1. Context

Nexus uses shared-schema tenancy, so isolation is a software property (ADR-001 §3.2). The documents proposed PostgreSQL Row-Level Security (RLS) as a backstop, driven by a transaction-local setting `app.tenant_id`. The architecture review found that the design as drafted had gaps at the seams between components:

1. The setting was applied once, when the request context was built. Any later transaction in the same request (for example after a commit) would run with no tenant set.
2. After a transaction-local setting has been used once on a pooled connection, later transactions read it back as an empty string, not NULL. `''::uuid` raises an error.
3. `FORCE ROW LEVEL SECURITY` also applies to the table owner, which affects migrations.
4. Tenant-less operations (`myTenants`, invitation acceptance) cannot read the rows they need under a tenant-only policy.
5. Strawberry (through graphql-core) resolves sibling query fields concurrently, while an `AsyncSession` must not be used by several asyncio tasks at once.
6. Expected domain errors are returned as GraphQL data, not raised, so nothing would roll back their partial writes.
7. Celery uses a prefork process model. An engine created before the fork shares sockets between processes.
8. "Enqueue after commit" loses events if the process stops between commit and enqueue.

## 2. Decision

> **Direction: Agreed (review, 2026-12-12)** — transaction-local tenant and user context, NULLIF-safe policies, a NOBYPASSRLS application role, a restricted migration role, a carefully secured invitation lookup, explicit AsyncSession concurrency restrictions with a prototype requirement, defined commit/rollback ownership with rollback-only behaviour for domain errors, a separate synchronous worker engine created after fork, and a transactional outbox. **Proposed:** the specific mechanisms below. **Open:** §2.5 strategy selection.

### 2.1 Database roles

| Role | Attributes | Used by | Rules |
|---|---|---|---|
| `nexus_app` | `LOGIN NOSUPERUSER NOBYPASSRLS`; **not** the owner of any table | API and Celery workers (except the outbox relay and the email-delivery worker) | DML only (`SELECT`, `INSERT`, `UPDATE`, `DELETE` as granted per table; full matrix in §2.8.6.3, revision 2.6). `INSERT`/`SELECT` only on append-only tables (`audit_events`, `task_activity`). On `outbox_events`: **`INSERT` only**, with no `SELECT`, `UPDATE` or `DELETE` (§2.8.1). No DDL. |
| `nexus_outbox_relay` *(revision 2.1)* | `LOGIN NOSUPERUSER NOBYPASSRLS`; owns nothing | **Only** the outbox relay process (a dedicated Celery queue and worker with its own credentials) | `SELECT` (all columns except `payload`, revision 2.6), `UPDATE (dispatched_at, dispatch_generation, attempts, last_error)` and `DELETE` (guarded) on `outbox_events`, and nothing else. No access to any tenant business table. Its credentials are not available to the API or to other workers. (§2.8.1) |
| `nexus_migrator` | `LOGIN NOSUPERUSER NOBYPASSRLS`; owns the schema and tables | Alembic, in the deployment pipeline only | Its credentials are **never** available to the API or worker runtime. Because `FORCE ROW LEVEL SECURITY` applies to the owner, data migrations that touch tenant rows **run tenant by tenant**, setting `app.tenant_id` for each (see §2.1.1). |
| `nexus_invitation_lookup` | `NOLOGIN` | Owns the invitation lookup function only (§2.4) | Has a role-specific `SELECT` policy on `invitations`. No other grants. |
| `nexus_mailer` *(revision 2.2)* | `LOGIN NOSUPERUSER NOBYPASSRLS`; owns nothing | **Only** the email-delivery worker (§2.8.3) | **No table privileges.** `EXECUTE` on `mail_prepare`, `mail_record_token` and `mail_mark_sent` only. |
| `nexus_mail_prepare_owner` *(revision 2.7)* | `NOLOGIN NOINHERIT`, no other attributes | Owns `mail_prepare` only | Column privileges in §2.8.8.1. No `INSERT`/`DELETE`. Not granted to any runtime role. |
| `nexus_mail_token_owner` *(revision 2.7)* | `NOLOGIN NOINHERIT` | Owns `mail_record_token` only | Column privileges in §2.8.8.1 |
| `nexus_mail_complete_owner` *(revision 2.7)* | `NOLOGIN NOINHERIT` | Owns `mail_mark_sent` only | Column privileges in §2.8.8.1 |
| `nexus_token_consume_owner` *(revision 2.7, Proposed)* | `NOLOGIN NOINHERIT` | Owns `auth_consume_token` only | Column privileges in §2.8.8.2 |
| ~~`nexus_mail_definer`~~ | — | **Replaced in revision 2.7** by the three mail owners above (`OQ-32` resolved) | — |
| `nexus_platform_admin` | To be defined | Audited operator access | **Deferred** (`OQ-13`). Not created until that policy is approved. |

#### 2.1.1 Data migrations (Proposed)

- Schema-only migrations (DDL) are unaffected by RLS.
- A migration that reads or writes tenant rows loops over `tenants.id` and sets `app.tenant_id` with `set_config(..., true)` inside each tenant's transaction. This keeps the migrator restricted, and a migration bug can only damage one tenant's rows at a time.
- A dedicated `BYPASSRLS` data-migration role is **Open**. It may be introduced only through an amendment to this ADR, with a stated reason (for example, a backfill that is too slow tenant by tenant), and must never be used by the runtime.

### 2.2 Transaction-local context, set on every transaction

| Element | Decision |
|---|---|
| Settings | `app.tenant_id` (UUID text or unset) and `app.user_id` (UUID text or unset) |
| Where the values live | On the SQLAlchemy session: `session.info["tenant_id"]`, `session.info["user_id"]`, set by the request or job boundary before the first statement |
| How they are applied | A SQLAlchemy **`after_begin` session event** (registered for both the sync `Session` and the sync session behind `AsyncSession`) runs `SELECT set_config('app.tenant_id', :tid, true), set_config('app.user_id', :uid, true)` on the connection of **every** new transaction. An absent value is set to `''`. |
| Allowed forms | **Only** `set_config(name, value, true)` (transaction-local). Plain `SET`, `SET SESSION` and `set_config(..., false)` are **forbidden** in application code, because a pooled connection would carry them into the next borrower. |
| Changing context mid-transaction | Only through one reviewed helper, used by `createTenant` and invitation acceptance. It updates `session.info` and calls `set_config(..., true)` again in the same transaction. |
| Connection acquisition | **Lazy**: the connection is borrowed when the first statement runs (SQLAlchemy autobegin), not when the request context is built. Requests rejected by parsing, validation or limits never borrow a connection. |
| Validation | Proven by the pool-reuse tests in [TESTING](../TESTING.md) §5 before Phase 2 exits |

Executing SQL inside `after_begin` is a documented SQLAlchemy pattern for sync sessions. With `AsyncSession` it runs through SQLAlchemy's greenlet bridge. **This must be confirmed in the Phase 2 prototype** (§5, risk 2).

### 2.3 RLS policies

Every tenant-owned table has RLS **enabled and forced**, with this policy:

```sql
-- Illustrative only — not a migration.
ALTER TABLE tasks ENABLE ROW LEVEL SECURITY;
ALTER TABLE tasks FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON tasks
  USING      (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
  WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
```

- `NULLIF(..., '')` turns both "never set on this connection" (NULL) and "set in an earlier transaction" (`''`) into NULL. The comparison with NULL is never true, so **no rows are visible and no rows can be written**. The policy fails closed in the same way on every connection.
- `tenant_memberships` has **one additional** policy, for reading only:

```sql
-- Illustrative only — not a migration.
CREATE POLICY member_self_read ON tenant_memberships
  FOR SELECT
  USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);
```

  This lets the tenant-less `myTenants` query list the caller's own memberships in every tenant, and nothing else. PostgreSQL combines permissive policies with `OR`, so inside a tenant-scoped request a user can also see **their own** memberships in other tenants at the database level. That exposes nothing they could not already see through `myTenants`. The ORM filter (L3) still restricts tenant-scoped queries to the current tenant. The `myTenants` repository function is the **only** reviewed place that opts out of the ORM tenant filter for this table.

- Global tables (`tenants`, `users`, `user_credentials`, `sessions`, `auth_tokens`) have no tenant policy. Access to them is restricted by grants and the service layer, and they appear on the global allow-list ([DATABASE_DESIGN](../DATABASE_DESIGN.md) §2).
- `outbox_events` is also global (on the allow-list) but, from revision 2.1, has **role-specific RLS policies** so that `nexus_app` can only insert events for the current tenant context, and only the relay role can read them (§2.8.1).
- Policy performance is verified with `EXPLAIN` during Phase 2 (risk 4).

### 2.3.1 Security boundary of RLS in this design (revision 2.1)

**RLS here is a defence-in-depth mechanism against accidental missing tenant filters. It is not a standalone defence against arbitrary SQL executed as the trusted application role.**

Why:

- `app.tenant_id` and `app.user_id` are **custom settings chosen by the application**. PostgreSQL does not authenticate them. Any SQL running as `nexus_app` can call `set_config('app.tenant_id', '<any tenant>', true)` and then read that tenant's rows.
- An attacker who can execute **arbitrary SQL** as `nexus_app` can therefore reach any tenant's data that `nexus_app` is granted. Examples: SQL injection, a compromised API or worker process, or stolen `nexus_app` credentials. RLS does not stop this.

What RLS **does** protect against:

- A developer forgetting a tenant filter in an ORM query, raw SQL or a bulk statement (T1, T10)
- Context left over on a pooled connection, or missing in a later transaction (T5, T12)
- Code that writes a row with the wrong `tenant_id` (`WITH CHECK`)

**Consequences.** The primary controls against arbitrary SQL execution remain:

1. **No string-built SQL.** All SQL is parameterized, through the ORM or bound parameters. Ruff's security rules (including the SQL-injection check) run on every commit. Raw SQL appears only in reviewed repository functions.
2. **Least-privilege grants** for every role (§2.1). Even a full compromise of `nexus_app` cannot run DDL, read the outbox, or bypass RLS-protected functions such as the invitation lookup.
3. **Credential protection** and per-role, per-environment secrets ([SECURITY](../SECURITY.md) §7).
4. The other isolation layers (L1–L4) and the test suite.

Stronger designs that would make the context unforgeable were considered and are **not proposed**, because they add significant complexity and still trust the application process:

- one database role per tenant, switched with `SET ROLE`
- a context set only through a `SECURITY DEFINER` function that verifies a signed token

They remain options if a future compliance requirement (`OQ-11`) demands them.

### 2.4 Invitation lookup (secured)

Accepting an invitation is tenant-less: the user presents a token and has no tenant context yet, so the `tenant_isolation` policy hides the invitation. The lookup is done by **one narrowly scoped `SECURITY DEFINER` function**:

| Control | Requirement |
|---|---|
| Owner | `nexus_invitation_lookup` (`NOLOGIN`, no other privileges). It is **not** `BYPASSRLS`. It reads `invitations` through a role-specific policy: `CREATE POLICY invitation_lookup ON invitations FOR SELECT TO nexus_invitation_lookup USING (true)`. |
| Signature | Takes **only** the SHA-256 hash of the token. Exact match only: no pattern matching, no partial or prefix lookups, no listing. |
| Result | At most one row with only: `invitation_id`, `tenant_id`, `email`, `role`, `expires_at`, and a status of `pending`, `expired`, `revoked` or `accepted`. No other tenant data. `expired` is decided from `expires_at`; the guard keeps `token_expires_at` equal to it for every send (§2.8.5.5), so the lookup does not read `token_expires_at`. Accepting or revoking an invitation clears its hash (§2.8.2 e), so the lookup then returns no row for that token. |
| `search_path` | Pinned in the function definition (`SET search_path = pg_catalog, pg_temp`), with every object fully schema-qualified, to prevent search-path hijacking |
| Grants | `REVOKE EXECUTE ... FROM PUBLIC`; `GRANT EXECUTE ... TO nexus_app` only |
| API behaviour | Rate limited per IP and per user. Unknown, expired, revoked and already-accepted tokens produce **the same** response to the client. So does every check that fails during acceptance (next row). |
| What happens next | *(Decided by the project owner, 2026-12-24.)* The service checks that the invitation is pending; that its email matches the signed-in user's **verified** email, compared case-insensitively; that the tenant's status is `active` (`suspended` and `pending_deletion` are refused); and that the user's account is still enabled. The last check is repeated here, independently of the session check in [ADR-004](ADR-004-TENANT-RESOLUTION.md) §2.3, which is unchanged. Invitation emails are stored in lowercase, enforced by both the database and the service. It then switches the transaction's context to the invitation's tenant with the helper from §2.2 and inserts the membership under normal RLS. |
| Review | The function is written by hand in a migration, and any change to it requires security review |

*Alternative considered:* a global `invitation_tokens` table (`token_hash → tenant_id, invitation_id`) without RLS. It avoids `SECURITY DEFINER` but creates a second, global copy of invitation data. The function is proposed because it keeps the data in one tenant-owned table.

### 2.5 AsyncSession concurrency — restrictions (Agreed) and strategy (Open)

#### 2.5.1 Facts the design must respect

1. An `AsyncSession`, and the connection it holds, **must not be used concurrently by more than one asyncio task.** SQLAlchemy does not support this and raises errors or corrupts session state when it happens.
2. In GraphQL **queries**, graphql-core resolves sibling fields of a selection set **concurrently**. (Top-level **mutation** fields run one after another.)
3. Different DataLoaders can dispatch their batch functions in the same event-loop tick, so two batch functions can run at the same time.
4. Therefore, **any request in which two resolvers or loaders touch the same `AsyncSession` concurrently is a defect**, even if it appears to work in testing.

#### 2.5.2 Why a basic `asyncio.Lock` is not accepted as the solution

A lock around `session.execute()` does **not** make shared-session use safe:

- **Implicit I/O is not covered.** Autoflush before a query, lazy refreshes, `session.get()`, `flush()`, `commit()` and streaming result iteration all perform I/O outside a wrapped `execute()` call.
- **Unit-of-work state can interleave.** Two tasks can modify the identity map and pending objects between their awaits, even if their individual statements are serialized. One task's flush can then write the other's half-finished changes.
- **Re-entrancy deadlocks.** A resolver that holds the lock while awaiting a DataLoader whose batch function needs the same lock waits forever.
- **Bypass.** Any code path that reaches the session without the wrapper (a library, a helper, `run_sync`) is unprotected, and nothing detects it.
- **Hidden ordering effects.** Serializing at statement level hides the concurrency from tests while leaving the order of operations non-deterministic.

A lock may still be **part** of a strategy, but only if it guards a complete unit of work and the session cannot be reached any other way. That must be proven by the prototype.

#### 2.5.3 Candidate strategies (Open)

| # | Strategy | For | Against |
|---|---|---|---|
| A | **Serial field execution**: a custom execution context makes query fields resolve one at a time, as mutations already do | Removes concurrency at the source. Simple reasoning. | Independent fields no longer overlap. Latency must be measured. Depends on graphql-core/Strawberry extension points staying stable. |
| B | **Gated loaders**: resolvers never touch the session. All database access goes through DataLoader batch functions and services, and one per-request gate runs **one complete batch function or service call at a time** | Keeps batching. The lock covers whole units of work, not statements. | Needs a strict rule plus an automated check that resolvers do not access the session. Re-entrancy must be designed out. |
| C | **Separate session per concurrent unit**, each with its own connection and transaction (read-only queries only) | True concurrency | Breaks "one transaction per request". Multiplies pool use. Each unit sees a different snapshot. Not usable for mutations. |

No strategy is selected yet. **A and B are the leading candidates.** C is listed for completeness and is not expected to be chosen.

#### 2.5.4 Prototype and validation requirement (gate before Phase 3)

Before any Phase 3 resolver work begins, a throw-away prototype must show, for the chosen strategy:

1. A schema with at least: sibling top-level query fields, nested fields served by **two or more different DataLoaders**, and a field that calls a service directly.
2. A stress run with many concurrent requests across **two tenants** on a deliberately small pool, with asyncio debug mode enabled.
3. **Zero** SQLAlchemy concurrency errors, and no cross-tenant rows (verified by `app.tenant_id` assertions and data checks).
4. A deliberate violation (a resolver touching the session directly) is detected by the chosen guard: an error at runtime or a failing lint/test.
5. Latency and query counts recorded for a representative board query.
6. The mutation path (one top-level field, rollback-only behaviour in §2.7) works unchanged.
7. *(revision 2.1)* The chosen transaction-owner mechanism follows the §2.7 lifecycle, demonstrated by: a forced **serialization** failure (rolled back, error sent); a forced **commit** failure (serialized success discarded, error sent); and evidence that the response bytes are not sent before the commit completes.

The prototype code is discarded. Its results are recorded as an **amendment to this ADR** that selects the strategy and moves §2.5 from Open to Proposed.

### 2.6 Engines, sessions and pools

| Concern | API (FastAPI) | Celery worker |
|---|---|---|
| Driver | psycopg 3 (async) | psycopg 3 (sync) |
| Engine creation | In the FastAPI **lifespan** startup; disposed on shutdown. Never at import time. | In the **`worker_process_init`** signal, i.e. **after the fork**, in each child process; disposed on `worker_process_shutdown`. Never at import time and never in the parent process. |
| Session factory | `async_sessionmaker(expire_on_commit=False)` | `sessionmaker(expire_on_commit=False)` |
| Session scope | One `AsyncSession` per request | One `Session` per task execution |
| Pool | `pool_pre_ping=True`, `pool_recycle` set below any server or proxy idle timeout; size from the budget below | `pool_size` 1–2 and `max_overflow=0` per child process |
| Relationship loading | `lazy="raise"`; explicit `selectinload` or DataLoaders | Same models; explicit loading |
| Concurrency model | asyncio | Celery **prefork** only. `gevent`/`eventlet` pools are not allowed. No asyncio inside tasks. |

**Connection budget (Proposed formula; values Open until `OQ-09`/`OQ-10`):**

```
api_processes × (api_pool_size + api_max_overflow)
+ worker_child_processes × worker_pool_size
+ migration and maintenance headroom (≥ 3)
≤ 0.8 × PostgreSQL max_connections
```

**Server-side protections per role:** `statement_timeout` (5 s for the API role, longer for the worker role on the `long` queue only), `lock_timeout`, and `idle_in_transaction_session_timeout`, so that a transaction left open by a bug cannot hold locks or a connection indefinitely.

**External pooler:** none. If PgBouncer is added later, it must use transaction mode, the psycopg automatic prepared statements must be disabled, and the pool-reuse tests must be re-run. That change needs an ADR amendment.

### 2.7 Transaction ownership

**Rule:** each unit of work has exactly **one** owner, which begins, commits and rolls back. No other code does.

| Unit of work | Owner | Mechanism |
|---|---|---|
| GraphQL operation | The operation boundary | **Open (revision 2.1).** It must satisfy the required lifecycle below. Candidates: (a) a custom Strawberry view or router that executes the operation, serializes the result in memory, then commits or rolls back before returning the HTTP response; (b) a FastAPI route that calls the schema's execution API directly and does the same; (c) a Strawberry schema extension, **only if** the prototype proves it can meet the lifecycle. Chosen by the §2.5.4 prototype. |
| REST `/auth/*` request | The endpoint handler's transaction helper | One explicit transaction block per handler, following the same lifecycle |
| Celery task | `TenantTask` / `PlatformTask` base class | Opens the session and transaction around the task body |

**Required lifecycle for every HTTP request (revision 2.1):**

1. **Execute** the GraphQL operation (or REST handler) inside the transaction.
2. **Construct and serialize the complete response in memory** (the final JSON bytes).
3. **Commit or roll back**: commit only for a successful mutation that is not marked rollback-only; roll back in every other case.
4. **Send** the response.

If step 2 fails (for example a serialization error), the transaction is rolled back and an error response is sent. If step 3's commit fails, the serialized response is **discarded** and an error response is sent instead. A client therefore never receives a success for a change that was not committed. And because serialization happens before the commit, a serialization failure can never turn a committed change into an error response.

Consequences: **incremental delivery** (`@defer`/`@stream`), streaming responses and subscriptions over the same path cannot meet this lifecycle and are **not allowed** on transactional operations. Responses are bounded in size by the pagination and trusted-document limits, so in-memory serialization is acceptable.

**No claim is made yet that any Strawberry mechanism guarantees this order.** In particular, whether a schema extension runs before or after response serialization depends on Strawberry internals. This is **Open** until the prototype proves the chosen mechanism (§5, risk 3).

Rules:

1. **Services and repositories never call `commit()`, `rollback()` or `begin()`.** They may call `flush()` to obtain database-generated values or to surface constraint errors early.
2. **The commit happens after the response is serialized in memory and before it is sent** (lifecycle above). If the commit fails, the client receives an error (`INTERNAL_ERROR`, or `ConflictError` for a serialization or version conflict), never a success.
3. **Read-only operations** (GraphQL queries) end with a rollback.
4. **Rollback-only:** services signal expected failures by raising typed `DomainError` subclasses. The resolver converts the error to a member of the mutation's payload union **and marks the unit of work rollback-only**. The boundary then rolls back instead of committing.
   - Invariant: **a payload error member is never returned together with a committed transaction.**
   - Any unhandled exception also rolls back.
   - Only a `…Success` payload with no rollback-only flag commits.
5. **One top-level mutation field per operation** is a **prerequisite** for rule 4. With two fields, one could succeed and the other fail, and the transaction outcome would be ambiguous. Operations with more than one top-level mutation field are rejected at validation (Proposed; previously "proposed, needs approval" in [GRAPHQL_ARCHITECTURE](../GRAPHQL_ARCHITECTURE.md) §5).
6. Services do not use `SAVEPOINT`s in the MVP.
7. Side effects outside the database are never performed inside the transaction. They are recorded in the outbox (§2.8).

### 2.8 Transactional outbox

**Need.** Dispatching events after commit can lose them (the process stops, or Redis is unavailable, between commit and enqueue). Dispatching before commit lets workers act on data that is later rolled back. Invitation and verification emails must not be lost.

**Decision (Proposed):**

| Element | Decision |
|---|---|
| Table | `outbox_events` — a **global** table (on the allow-list): `id`, `tenant_id` (nullable, for routing only), `event_type`, `payload jsonb`, `created_at`, `dispatched_at`, `attempts`, `last_error` |
| Why global | The relay must read pending events of **all** tenants. A tenant-owned table would force the relay to bypass RLS. |
| Payload rule | **Identifiers only** (for example `{"invitation_id": …}`). No tenant business content and **no secrets or raw tokens**. The consuming task reloads current data under the tenant's context. |
| Token rule | Tokens sent by email (invitation, verification, password reset) are **derived by the email-delivery worker** (`nexus_mailer`, §2.8.3), which records only the hash. **Plaintext tokens never appear in the outbox**, in Celery messages, in Redis, in logs, in error records or in email-provider metadata (tags, custom headers). Retries behave as in §2.8.2. |
| Writing | The service writes the event in **the same transaction** as the business change, as `nexus_app` with `INSERT` only (§2.8.1) |
| Relay | A dedicated relay process, on its own Celery queue and connecting as **`nexus_outbox_relay`** (§2.8.1), runs on a short schedule. It claims pending rows with `SELECT … FOR UPDATE SKIP LOCKED`, enqueues the matching Celery task and sets `dispatched_at`. Delivery is at-least-once (for example, the enqueue succeeds but the `dispatched_at` update is lost), so consumers must be idempotent. *Revision 2.4, email events only:* the relay commits the dispatch record (`dispatched_at`, `dispatch_generation + 1`) **before** publishing, and a redispatch sweep recovers lost publishes (§2.8.4.3). |
| Retention | Dispatched rows are deleted after a retention window (value Open) by a maintenance job |
| Optimization | `LISTEN/NOTIFY` to reduce relay latency is **Deferred** |

**Implementation phase: Phase 2** *(confirmed by the project owner, 2026-12-24, [DEVELOPMENT_ROADMAP](../DEVELOPMENT_ROADMAP.md) §1.1, C4)*. Phase 2 already requires email verification, password reset and invitations. Its exit criteria include sign-up through REST and invitation flows at the service level; the GraphQL invitation API follows in Phase 3. The outbox, the relay, and a minimal Celery foundation (engine created after fork, `TenantTask`/`PlatformTask`) therefore move from Phase 6 to Phase 2. The production email provider stays **Open** (`OQ-08`). Phase 2 uses a development mail sink, which is development-only. *Tool chosen 2026-12-19 (`OQ-25`, Answered by the project owner): **Mailpit**, in development and CI only and never in production; SMTP with STARTTLS required; automated tests read captured messages through Mailpit's API; run from an exact pinned Docker image; no external forwarding or delivery to real users. This changes nothing in this section's architecture: the relay and mailer remain separate processes (§2.8.3), and the token hash is committed before any send (§2.8.4.1). The production provider (`OQ-08`) and any SMTP or HTTP client library approvals remain **Open**.*

*Alternative considered:* keep the outbox in Phase 6 and test Phase 2 flows by calling services directly, without email. Rejected as the default because it builds invitation and verification flows twice.

#### 2.8.1 Least-privilege access to the outbox (revision 2.1)

The outbox holds events for **every** tenant. The ordinary application role must not be able to read or change them, otherwise any SQL running as `nexus_app` could see cross-tenant event metadata or suppress another tenant's events.

**Proposed: a dedicated relay role.**

| Role | Privileges on `outbox_events` | Enforced by |
|---|---|---|
| `nexus_app` | `INSERT` only. No `SELECT`, `UPDATE`, `DELETE`. Insert statements must not use `RETURNING` (IDs are generated by the application, [ADR-006](ADR-006-PRIMARY-KEYS.md)). | Grants, plus an RLS `INSERT` policy for `nexus_app`: `WITH CHECK (tenant_id IS NOT DISTINCT FROM NULLIF(current_setting('app.tenant_id', true), '')::uuid)`; *revision 2.4:* the check also requires `dispatched_at IS NULL AND dispatch_generation = 0 AND mail_lease_generation = 0 AND mail_lease_until IS NULL AND mail_completed_at IS NULL`, so no event can be inserted already dispatched or leased (§2.8.4.3, I2). An event can only be written for the current tenant context, or with `tenant_id NULL` when there is no tenant context (platform events such as email verification). |
| `nexus_outbox_relay` | `SELECT` (all columns except `payload`, revision 2.6), `UPDATE (dispatched_at, dispatch_generation, attempts, last_error)` (`dispatch_generation` added in revision 2.4), `DELETE` (guarded, §2.8.6.2) | Grants, plus a role-specific RLS policy `FOR ALL TO nexus_outbox_relay USING (true)`. The table has RLS enabled and forced. |
| `nexus_migrator` | Owner (schema changes only) | — |
| Mail owners *(2.2, corrected 2.3, 2.4; split 2.7, §2.8.8.1)* | `SELECT` on listed columns (including `dispatched_at`, `dispatch_generation`); `UPDATE` on the `mail_*` columns only, **never** on `dispatched_at` or `dispatch_generation`; used inside the §2.8.3 functions | Role-specific `SELECT`/`UPDATE` policies limited to email event types |
| `nexus_mailer` *(2.2)* | None directly; only through the §2.8.3 functions | Grants |

Operational rules:

- The relay runs as **its own process** (a dedicated Celery queue and worker, or a small standalone process; chosen in Phase 2), with its own database credentials and its own small engine created after fork. Other workers and the API never receive those credentials.
- The relay only reads events and enqueues Celery tasks, passing **only the event ID**. **It does no business work and reads no tenant-owned table.** Business consumers run as `nexus_app` under the event's tenant context and reload their data. **Email events are the exception (revision 2.2):** they are consumed by the restricted email-delivery worker described in §2.8.3, not by `nexus_app`.
- Retention clean-up of dispatched rows is done by the relay role.

*Alternative considered:* narrowly scoped `SECURITY DEFINER` functions (`outbox_claim(batch_size)`, `outbox_mark_dispatched(ids)`) callable by `nexus_app`. That keeps one runtime role, but **any** code running as `nexus_app` could then claim and read every tenant's events. It is kept as a fallback, should a separate relay process prove impractical in Phase 2. Adopting it requires an amendment.

#### 2.8.2 Idempotency of email tasks that issue tokens (revision 2.1)

**Problem.** Delivery is at-least-once, and a task can fail after **partial delivery**: the email provider accepts the message, but the task crashes before recording that. If a retry generated a **new random token**, either two different valid links would exist, or the link already delivered would stop working when the new one replaced it. Neither is acceptable.

**Proposed design: one logical token per event, derived deterministically** (revision 2.1, made precise in revision 2.2).

##### a) Token records and what the API transaction fixes

| Purpose | Record | Fields fixed **in the API transaction** (never changed by a retry) |
|---|---|---|
| `email_verification`, `password_reset` | `auth_tokens` row (global; [DATABASE_DESIGN](../DATABASE_DESIGN.md) §4.9) | `purpose`, `user_id`, `outbox_event_id`, `key_id` (the identifier of the currently active key — the API knows only the identifier, never the key material), `expires_at`; `token_hash` NULL |
| `tenant_invitation` | `invitations` row (tenant-owned; [DATABASE_DESIGN](../DATABASE_DESIGN.md) §4.5) | `current_send_event_id`, `token_key_id`, `token_expires_at` (= the invitation's `expires_at` for that send; both in the future, enforced by the guard, §2.8.5.5); `token_hash` cleared to NULL. `expires_at` changes only as part of a new send. |

The same transaction writes the outbox event. All later steps read these fixed values, so a retry, even one running after a key rotation, derives exactly the same token.

##### b) Canonical HMAC input

- **Algorithm:** HMAC-SHA-256. Key material is at least 32 bytes from a cryptographically secure generator.
- **Message:** a byte string built from the fields below, **in this fixed order**. Each field is encoded as a **2-byte big-endian length followed by its bytes**. No separators, no free text, no locale-dependent formatting. This makes the encoding unambiguous: no two different field tuples can produce the same message.

| # | Field | Encoding |
|---|---|---|
| 1 | Domain-separation label | ASCII `nexus/email-token/v1`. Distinct from every other HMAC or hash use in Nexus. A format change means a new label (`v2`). |
| 2 | Key version identifier | ASCII `key_id` (e.g. `k2026-12`) |
| 3 | Purpose | ASCII, exactly one of `email_verification`, `password_reset`, `tenant_invitation` |
| 4 | Event ID | 16-byte binary UUID |
| 5 | Tenant ID | 16-byte binary UUID; **zero-length** when there is no tenant (verification, reset) |
| 6 | User ID | 16-byte binary UUID of the target user; **zero-length** when the invitee has no account yet |
| 7 | Subject ID | 16-byte binary UUID: the `auth_tokens.id` or the `invitations.id` |
| 8 | Expiry | 8-byte big-endian signed integer, Unix seconds UTC, equal to the fixed `expires_at` |

- **Token string:** `nx1.` followed by the base64url encoding (no padding) of the 32-byte MAC. The prefix identifies the format and makes leaked tokens easy to detect with secret scanning.
- **Stored value:** `SHA-256` of the token string, in `token_hash` (unique index). The key ID is stored alongside it.
- **Binding.** Purpose, event, tenant, user, subject and expiry are all inputs, so tokens for different contexts are always different. At consumption, the database row, not the token, is authoritative for these values: the consumption statement filters on the **expected purpose** for the endpoint, and on the tenant for invitations. Consumption does **not** recompute the MAC, so the API never needs the key.

##### c) Recording the hash and sending

Performed by the email-delivery worker through narrowly scoped functions (§2.8.3). *Revision 2.4: the full sequence, transaction boundaries, authorization and fencing are specified in §2.8.4, which governs where this summary is shorter.*

1. `mail_prepare(event_id, dispatch_generation, worker_id)` verifies the relay's dispatch record and **claims a fenced delivery lease** (§2.8.4.3–§2.8.4.4). It returns `lease_generation`, the fixed fields and the recipient, or `skip` / `busy`.
2. The worker derives the token.
3. `mail_record_token(event_id, lease_generation, token_hash, key_id)` atomically, and only while the lease is current (otherwise it returns `stale`); it **commits before the email is sent**:
   - stores the hash **if `token_hash` is NULL**, and only while the record is still valid (not consumed, superseded or expired; for invitations also `current_send_event_id` matches, and not accepted or revoked)
   - returns `send` if the stored hash equals the one presented (an idempotent retry)
   - returns `skip` if the record is no longer valid
   - returns `mismatch` if a **different** hash is stored. That indicates a key or derivation fault: the worker sends nothing and raises an alert.
4. The worker sends the email. It passes the event ID as the provider's idempotency key where supported (`OQ-08`) and uses a deterministic `Message-ID` derived from the event ID.
5. `mail_mark_sent(event_id, lease_generation, provider_message_id)` records completion: sets `auth_tokens.sent_at` (verification, reset) and the event's `mail_completed_at` / `mail_outcome = 'sent'`. A completed event is never eligible again, so `mail_prepare` returns `skip` for it.

##### d) Retry when the provider accepted the message but the acknowledgement was lost

The worker cannot tell whether the provider delivered the message. The task is retried. `mail_prepare` still shows `sent_at` NULL. The worker derives **the same token** (all inputs are fixed). `mail_record_token` returns `send` (same hash). The email is sent again with the same provider idempotency key and `Message-ID`.

- **Outcome:** at worst a duplicate email containing an **identical, valid link**. There is never a second valid token, and the first link never stops working.
- If the token was consumed, superseded or expired in the meantime, `mail_record_token` returns `skip` and nothing is sent.
- Retries are bounded with exponential backoff. After the last attempt, the outbox row records `last_error`, an operator alert is raised, and the user can request a new email, which creates a new event and supersedes the old token.

##### e) Supersession of previous tokens

| Event | Effect, applied **in the API transaction** that creates the new event |
|---|---|
| New verification email requested | The user's unconsumed `email_verification` tokens get `superseded_at = now()` |
| New password reset requested | The user's unconsumed `password_reset` tokens are superseded |
| Invitation resent | `current_send_event_id` is replaced and `token_hash` cleared, so the previous link stops working. The resend may keep the previous expiry if it is still in the future |
| Invitation revoked or accepted | `token_hash` is cleared in the statement that sets `revoked_at` or `accepted_at`, enforced by both the service and the guard (§2.8.5.5). No invitation token works any longer |
| Password reset consumed | All the user's other reset tokens are superseded and all sessions revoked ([ADR-003](ADR-003-AUTHENTICATION-AND-SESSIONS.md)) |
| User's email address changed *(when supported)* | Outstanding verification tokens are superseded |

Supersession never happens inside a delivery task, so a slow retry can never invalidate a newer token.

##### f) Atomic one-time consumption

> **Revision 2.7 (Proposed):** for `auth_tokens`, this statement moves into the `SECURITY DEFINER` function `auth_consume_token(purpose, token_hash)`, so `nexus_app` no longer reads `token_hash` or updates `consumed_at` (§2.8.8.2). The semantics below are unchanged.

One statement per attempt, in the same transaction as its side effect:

```sql
-- Illustrative only — not application code.
UPDATE auth_tokens SET consumed_at = now()
 WHERE token_hash = :h AND purpose = :expected_purpose
   AND consumed_at IS NULL AND superseded_at IS NULL AND expires_at > now()
RETURNING user_id;
```

- **Concurrent submissions:** only one update matches; the other receives the uniform failure response.
- **Uniform response:** unknown, expired, superseded and consumed tokens all produce the same response.
- **Invitations** are consumed through the secured lookup (§2.4), followed by a conditional update (`accepted_at IS NULL AND revoked_at IS NULL AND token_hash = :h AND expires_at > clock_timestamp() AND token_expires_at > clock_timestamp()`) in the acceptance transaction. Both times are checked independently of the lookup's result. The same update sets `accepted_at` and clears `token_hash`. *Still open (A5-5):* an `UPDATE` that waits for a row lock whose holder then changes nothing does not evaluate its conditions again, so an invitation that expired during the wait could still be accepted. The lock-wait rule must be settled before acceptance is implemented (§6, point 3).
- **Carried forward, not decided:** whether a disabled user's verification or reset token may be consumed. The check of the user's account in §2.4 covers invitations only. The question belongs to the decision on `auth_consume_token` (§2.8.8.2), which stays **Proposed**.

##### g) Key versioning, rotation and retirement

| Requirement | Rule |
|---|---|
| Key registry | Keys are identified by `key_id` and held in the secret store (`OQ-09`). Exactly one key is **active** for new tokens; the API's configuration holds only that key's **identifier**. |
| Who holds key material | **Only** the email-delivery worker (`nexus_mailer`, §2.8.3). Never the API, the relay, ordinary `nexus_app` workers, logs or the database. |
| Rotation | (1) Deploy the new key to the email-delivery worker. (2) Switch the active `key_id` in the API configuration. Records created before the switch keep their old `key_id`, so their retries still use the old key. Cadence **Open**. |
| Retirement | An old key may be destroyed only when **no record using it is still deliverable**: none has `sent_at` NULL while not consumed, superseded or expired. Verifying a delivered token needs no key, so retirement never invalidates links already sent. The maximum retirement delay equals the longest token lifetime. |
| Key states *(2.3)* | Each `key_id` in the registry is `active` (used for new records), `retiring` (still used for retries of older records) or `revoked`. The email-delivery worker **refuses to derive any token with a revoked key** and raises an alert; it treats such an event as `skip`. |
| Compromise and emergency invalidation *(expanded 2.3)* | A documented runbook, executed immediately: (1) mark the `key_id` **revoked** in the registry, so no further email is derived with it; (2) **supersede** every unconsumed `auth_tokens` row with that `key_id`; (3) **clear** `token_hash` on every pending invitation whose `token_key_id` matches (the invitation remains, and a tenant admin or the user can resend it); (4) close every not-yet-completed email event whose record uses that key (`mail_outcome = 'cancelled'`); (5) make the new key active; (6) destroy the compromised key material; (7) record an audit event and review whether affected users must be notified. Steps 2–4 run as a reviewed maintenance operation, per tenant where tenant-owned rows are touched, like data migrations (§2.1.1). After step 2–3, **every token derived with the compromised key is rejected at consumption**, because its record is superseded or its hash cleared; verification never trusts the key itself. |

##### h) Safeguard checklist (revision 2.3)

| Safeguard | Where it is specified |
|---|---|
| Purpose-specific domain separation | b): a dedicated label (`nexus/email-token/v1`) plus a mandatory, length-prefixed **purpose** field; tokens of different purposes can never collide. f): consumption filters on the purpose expected by the endpoint, so a token of one purpose is rejected by another endpoint. |
| Versioned signing keys | a) fixes `key_id` per record; b) binds it into the input; g) registry, rotation, retirement, key states |
| Atomic token consumption | f): one conditional `UPDATE … RETURNING`; concurrent submissions yield exactly one success |
| Supersession of older tokens | e): applied in the API transaction, never in a delivery task |
| Key compromise and emergency invalidation | g): revoked key state and the compromise runbook |
| Deterministic retry behaviour | a) fixed inputs; c) idempotent hash recording with `mismatch` detection; d) lost-acknowledgement retry |

Integration tests for simultaneous consumption and compromised-key invalidation: [TESTING](../TESTING.md) §10.

**Security note.** Anyone holding a key can derive the token of any still-deliverable record created under it, because event IDs and other inputs are not secret. Keys are therefore protected like signing keys. Short token lifetimes bound the exposure.

*Alternatives considered:* storing the raw token encrypted (same key problem, plus secrets at rest); a fresh random token per retry (inconsistent link validity, rejected).

The exact token lifetimes and resend rate limits are **Open** (with `OQ-26`).

#### 2.8.3 Recipient resolution and the email-delivery worker (revision 2.2, amended 2.3)

> **Revision 2.7:** the single owner `nexus_mail_definer` described in this section is replaced by three per-function owners (§2.8.8.1). The owner table below is kept as history; §2.8.8 is authoritative.

**Problem.** Outbox payloads contain identifiers only, and the relay reads no tenant-owned table. Something must still obtain the recipient address and the minimal content of the message. That component also holds the token key and the email-provider credentials, so it must have the **smallest possible data access**.

**Revision 2.2 change.** Email events are **not** consumed by ordinary `nexus_app` workers (the revision 2.1 assumption). In that design the token key would have sat in a process with broad tenant-data access. Instead, a dedicated **email-delivery worker** runs under its own role, `nexus_mailer`. It receives only an event ID from the relay (on its own Celery queue).

**Options compared**

| | A. Narrowly scoped database functions | B. Authenticated internal service operation |
|---|---|---|
| How | `SECURITY DEFINER` functions owned by a `NOLOGIN` role; `EXECUTE` granted only to `nexus_mailer` | An internal API endpoint (or RPC) in the application that returns the delivery data to an authenticated mailer |
| Data exposed | Exactly the columns the function returns, for one pending email event at a time | Whatever the endpoint returns; enforced in application code |
| Where it is enforced | The database: grants, policies and the function body | The application, which runs as `nexus_app` with broad access |
| New attack surface | None on the network; one reviewed function set | A new internal endpoint, service-to-service authentication (credentials or mTLS), network exposure |
| Availability coupling | The mailer depends only on the database | The mailer also depends on the API being up |
| Review burden | Hand-written SQL needing security review (as for §2.4) | Application code plus an authentication mechanism |
| Compromise of the mailer | Yields delivery data for pending email events only | Yields whatever the endpoint can be induced to return; a bug in the endpoint's checks can widen this |

**Recommendation (Proposed): Option A, narrowly scoped database functions.** The boundary is enforced by the database, independently of application code, and it adds no network surface.

##### Process split — Agreed (revision 2.3, resolves `OQ-28`)

Two separate processes, each with its own role and credentials:

| Process | Role | Does | Holds | Never holds / never does |
|---|---|---|---|---|
| **Outbox relay** | `nexus_outbox_relay` | Claims pending outbox events (`FOR UPDATE SKIP LOCKED`), dispatches each to the correct queue, records `dispatched_at` / `attempts` / `last_error`, retention clean-up | Its own database credentials and broker credentials | **No HMAC token keys**, no email-provider credentials, no access to `auth_tokens`, `invitations`, `users` or any tenant-owned table |
| **Email-delivery worker** | `nexus_mailer` | Retrieves the approved delivery data through the three functions below, derives the token, sends the email, records completion | Token keys, email-provider credentials, its own database credentials | **No general tenant-table access**: no table privileges at all; cannot read the outbox except through the functions |

**Relay-to-mailer messages** (Celery messages on the mailer's dedicated queue) contain **only the event ID** and, since revision 2.4, the relay's **`dispatch_generation`** (an integer identifier of the dispatch, not a secret; §2.8.4.3), plus broker-level routing metadata. Never plaintext tokens, token hashes, recipient addresses, template values or any credentials. The mailer obtains everything else from the database through the functions.

The two processes are deployed, scaled and credentialed independently. A compromised relay cannot derive tokens or send email; a compromised mailer cannot read beyond what the functions return for currently eligible email events. *This process structure is accepted with §2.8, within the scope and exclusions in §6; A5-1, A5-2, A5-4 and A5-5 stay Open.*

##### Mail functions — Option A (Proposed), with mandatory controls (revision 2.3)

| Function | Behaviour |
|---|---|
| `mail_prepare(event_id uuid, dispatch_generation bigint, worker_id text)` *(signature revised 2.4)* | Checks the **authorization predicate** (§2.8.4.3). If it holds, **claims a fenced delivery lease** (§2.8.4.4: `mail_lease_generation + 1`, `mail_lease_until`) and returns **only**: `lease_generation`, remaining lease seconds, purpose, recipient email, recipient display name, `tenant_id`, `user_id`, subject ID, `key_id`, `expires_at`, plus a **per-purpose allow-list** of template values (invitation: tenant display name, inviter display name, role; verification and reset: user display name). If the claim succeeds but the linked token record is missing, has another purpose than the event, or is no longer valid (consumed, superseded, expired, revoked, accepted, or the invitation was resent), it closes the event (`mail_outcome = 'skipped'`) and returns `skip`. Otherwise returns `skip` or `busy` (lease held by another mailer instance). |
| `mail_record_token(event_id uuid, lease_generation bigint, token_hash bytea, key_id text)` | Requires the caller's lease generation to be current and live (§2.8.4.4). §2.8.2 c) step 3. *(2.5)* Also requires the record's purpose to match the event and `key_id` to equal the record's fixed key; on `send` appends the generation to `mail_send_generations` (§2.8.5.2–§2.8.5.3). Atomic, idempotent; returns `send`, `skip`, `stale` or `mismatch`. |
| `mail_mark_sent(event_id uuid, lease_generation bigint, provider_message_id text)` | *(Revised 2.5)* Accepts only a generation that received `send` from `mail_record_token`, on an incomplete event; write-once. Sets `mail_completed_at`, `mail_outcome = 'sent'`, `mail_provider_message_id`, `mail_completed_generation`, and `auth_tokens.sent_at` if NULL. Never touches lease columns or the hash (§2.8.5.2). |

**Eligibility.** *Superseded in revision 2.4:* the revision 2.3 rule did not require a relay dispatch, so a mailer could have claimed an undispatched event. Eligibility is now the authorization predicate in §2.8.4.3, which requires the relay's committed dispatch record and the matching `dispatch_generation`.

**Claim state.** The lease prevents two mailer instances from processing the same event concurrently, and binds the three calls of one delivery attempt together. Ownership, expiry, reclaiming and fencing by a monotonic lease generation: §2.8.4.4. Crash behaviour: §2.8.4.5.

**Mandatory controls.** Each item is required before the functions are merged and is verified by the tests in [TESTING](../TESTING.md) §5.5:

| # | Control | Requirement |
|---|---|---|
| 1 | Fixed, safe `search_path` | Every function is declared with `SET search_path = pg_catalog, pg_temp` (`pg_temp` explicitly last, so temporary objects can never shadow anything). Every table, type and function reference inside is **schema-qualified**. No dynamic SQL (`EXECUTE format(...)`). No role can create objects in the schemas the functions use, other than `nexus_migrator`. |
| 2 | Revoke `PUBLIC` execution | `REVOKE EXECUTE ON FUNCTION … FROM PUBLIC` for each function, in the same migration that creates it. `ALTER DEFAULT PRIVILEGES` for `nexus_migrator` revokes `EXECUTE` on new functions from `PUBLIC`, so a future function is never executable by default. |
| 3 | Grant only to `nexus_mailer` | `GRANT EXECUTE` to `nexus_mailer` only. Not to `nexus_app`, `nexus_outbox_relay` or any other role. Verified by a catalog test against `pg_proc.proacl`. |
| 4 | Narrow, allow-listed return values | Fixed composite return types; columns listed explicitly (never `SELECT *` or `row_to_json` of a table); the template allow-list is fixed per purpose in the function body. Adding a field is a reviewed migration. |
| 5 | Verify eligibility and claim state | *(revised 2.4)* `mail_prepare` claims only under the authorization predicate of §2.8.4.3 (relay-committed dispatch with matching generation). `mail_record_token` refuses any generation other than the current live one; `mail_mark_sent` follows §2.8.4.4. |
| 6 | Prevent arbitrary event enumeration | No function lists, searches or counts events; each takes exactly one event ID. Every ineligible ID (nonexistent, non-email, undispatched, wrong dispatch generation, completed, outside the window, or a business event of any tenant) yields the **same** `skip` with no further detail, so the caller cannot distinguish "does not exist" from "not eligible". *Revision 2.4:* uniform responses prevent probing only; **authorization** rests on the dispatch predicate and invariants I1–I6 (§2.8.4.3), not on response uniformity or ID secrecy. Event IDs carry 74 random bits ([ADR-006](ADR-006-PRIMARY-KEYS.md)), so guessing an eligible ID is infeasible, and an eligible ID yields only what the mailer is meant to receive anyway. Function call counts are tracked by PostgreSQL (`track_functions = 'pl'`) and compared with the number of dispatched email events; a large excess raises an alert. |
| 7 | No general tenant-table permissions | `nexus_mailer` has **no** privileges on any table, sequence or view, only `EXECUTE` on the three functions and `CONNECT`/`USAGE` as required. Verified by a catalog test (`has_table_privilege` over every table returns false). |
| 8 | Explicit function-owner privileges | The owner `nexus_mail_definer` is defined below with an exhaustive privilege list. Nothing outside the list is granted. |

**Function owner `nexus_mail_definer`: exhaustive privileges.**

- Attributes: `NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOINHERIT`; a member of no other role; owns **only** the three functions and their return types; no `CREATE` on any schema.

| Table | `SELECT` columns | `UPDATE` columns | RLS policy for `nexus_mail_definer` |
|---|---|---|---|
| `outbox_events` | `id`, `tenant_id`, `event_type`, `payload`, `created_at`, `dispatched_at`, `dispatch_generation`, `mail_lease_generation`, `mail_lease_until`, `mail_lease_holder`, `mail_send_generations`, `mail_completed_at`, `mail_outcome`, `mail_provider_message_id`, `mail_completed_generation` *(revised 2.4, 2.5)* | `mail_lease_generation`, `mail_lease_until`, `mail_lease_holder`, `mail_send_generations`, `mail_completed_at`, `mail_outcome`, `mail_provider_message_id`, `mail_completed_generation` (all further restricted by the §2.8.5.5 guard trigger) | `FOR SELECT` and `FOR UPDATE` limited to rows whose `event_type` is an email purpose |
| `auth_tokens` | `id`, `user_id`, `purpose`, `outbox_event_id`, `token_hash`, `key_id`, `expires_at`, `sent_at`, `consumed_at`, `superseded_at` | `token_hash`, `sent_at` | `FOR SELECT` and `FOR UPDATE` using `true` |
| `invitations` | `id`, `tenant_id`, `email`, `role`, `invited_by_user_id`, `current_send_event_id`, `token_hash`, `token_key_id`, `token_expires_at`, `expires_at`, `accepted_at`, `revoked_at` | `token_hash` | `FOR SELECT` and `FOR UPDATE` limited to rows with `current_send_event_id IS NOT NULL` |
| `users` | `id`, `email`, `display_name` | — | Not applicable (global table without RLS); column grants only |
| `tenants` | `id`, `name` | — | Not applicable (global table without RLS); column grants only |

- No `INSERT` or `DELETE` on anything, and no privileges on any other table.
- **Creation:** `nexus_migrator` creates the functions and transfers ownership with `ALTER FUNCTION … OWNER TO nexus_mail_definer`. That requires `nexus_migrator` to be a member of `nexus_mail_definer`, granted `WITH INHERIT FALSE, SET TRUE` (PostgreSQL 16+), so the migrator does not inherit the definer's privileges in normal operation.

*Correction (revision 2.3):* revision 2.2 listed an `UPDATE` on `invitations.sent_at`. That column does not exist. Invitation delivery state is held on the outbox event (`mail_completed_at`, `mail_outcome`).

**Final failure.** An email event still incomplete when its delivery window ends is no longer eligible. The relay's maintenance job records `last_error` and raises an operator alert; the user or tenant admin can request a new email. Retention clean-up never deletes an email event before `mail_completed_at` is set or the delivery window has ended.

*Option B* remains a fallback if Phase 2 shows that function maintenance is impractical. It would require an amendment, with the internal operation's authentication method specified.

#### 2.8.4 Mail delivery protocol (revision 2.4)

This section is normative for token-bearing emails. Where §2.8.2 c) and §2.8.3 give a shorter description, this section governs. Values marked `OQ-30` (lease duration, redispatch interval, delivery window, token lifetimes) remain **Open**.

##### 2.8.4.1 End-to-end sequence, owners and transaction boundaries

Example: email verification. Password reset is identical; invitations differ only in the record (`invitations` instead of `auth_tokens`) and in the endpoint that consumes the token.

| Step | Owner (role) | Transaction | What happens |
|---|---|---|---|
| 1. Request | FastAPI `/auth/register` or `/auth/request-password-reset` (`nexus_app`) | **T1**: the request's unit of work | Insert the `auth_tokens` row (`token_hash` NULL; `key_id` = active key **identifier**; `expires_at` fixed). Supersede older unconsumed tokens of the same purpose (§2.8.2 e). Insert the outbox event (`dispatched_at` NULL, `dispatch_generation` 0). Commit, then respond with the uniform response. **No token exists yet anywhere.** |
| 2. Dispatch | Outbox relay (`nexus_outbox_relay`) | **T2**: short, relay-owned | Claim the event (`FOR UPDATE SKIP LOCKED`), set `dispatched_at = now()` and `dispatch_generation = dispatch_generation + 1`, **commit**. Only then publish the message `{event_id, dispatch_generation}` to the mailer queue (outside any transaction). |
| 3. Claim | Mailer (`nexus_mailer`) via `mail_prepare` | **T3**: one statement, autocommit | Authorize the claim against the relay's dispatch record (§2.8.4.3), take a fenced lease (§2.8.4.4), and return the allow-listed delivery data and `lease_generation`. |
| 4. Derive | Mailer, in memory | none | Derive the token from the fixed fields (§2.8.2 b) and compute `SHA-256(token)`. |
| 5. Persist hash | Mailer via `mail_record_token` | **T4**: one statement, autocommit | Store the hash, fenced by the lease (§2.8.2 c step 3). **T4 must commit before step 6 starts.** |
| 6. Send | Mailer → email provider | none; **no database transaction is open during the network call** | Send over TLS, with the event ID as provider idempotency key (where supported) and a deterministic `Message-ID`. |
| 7. Record completion | Mailer via `mail_mark_sent` | **T5**: one statement, autocommit | Set `auth_tokens.sent_at`, `mail_completed_at`, `mail_outcome = 'sent'`. |
| 8. Consume | FastAPI `POST /auth/verify-email` ([ADR-003](ADR-003-AUTHENTICATION-AND-SESSIONS.md) §2.5) (`nexus_app`) | **T6**: the request's unit of work | Hash the presented token; one conditional `UPDATE … RETURNING` (§2.8.2 f) filtered by expected purpose; apply the side effect (mark the email verified) **in the same transaction**; commit; uniform response. |

**Core invariant.** *No email containing a token leaves the mailer unless that token's hash is already committed in the database.* Consequences:

- A link can never arrive before it is valid.
- A crash after T4 leaves only a hash; that is useless without the token, and the retry re-derives the same token (§2.8.4.5).

**Rules:**

- Each mailer database call is its **own transaction**: autocommit, one function call per transaction. The mailer never holds a transaction or row lock across key use or a network call.
- The verification endpoint never needs the key. It only hashes and compares (§2.8.2 f).

**Plaintext token handling.** The plaintext token exists only in the mailer process's memory, from derivation (step 4) until the provider call returns (step 6). It is transmitted **only** inside the email body, to the provider, over TLS. It is never:

- written to the database, local disk or a spool directory;
- placed in Celery task arguments or results (mail tasks ignore results; a retry re-derives instead of carrying the token);
- logged, included in exceptions or tracebacks, captured by error reporting (local variables excluded), or recorded in metrics;
- placed in provider metadata (tags, custom headers).

**Provider configuration:**

- Link rewriting and click tracking are **disabled** for token-bearing emails, so the token does not pass through a tracking redirect.
- How long the provider retains message bodies is part of the provider choice (`OQ-08`).

**How the link carries the token** is **Open** (`OQ-31`): a query parameter versus a URL fragment read by the frontend and then POSTed. ADR-003 specifies only the POST endpoint.

##### 2.8.4.2 Persisting the token hash — options compared

| Option | Description | Verdict |
|---|---|---|
| **A. Fenced database function accepting the hash** | The mailer derives the token and passes only its hash to `mail_record_token`, which checks the lease and record validity and stores the hash **before** sending | **Chosen (Proposed).** The key stays in the mailer; the API and the database never see it. The database enforces lease, validity and idempotency; the mailer keeps no table privileges. |
| B. API generates a random token at request time | Store its hash in T1 and pass the token to the mailer | Rejected: the plaintext token would cross the outbox or broker. |
| C. API holds the key and derives at request time | Store the hash in T1; the mailer re-derives | Rejected: the key would be in the API process (revision 2.2 decision). |
| D. Database computes the HMAC | `pgcrypto` with the key supplied to the database | Rejected: key material in database sessions, parameters or logs; adds an extension. |
| E. Store no hash; verification recomputes the HMAC | — | Rejected: the verification endpoint would need the key. |
| F. Persist the hash after sending | — | Rejected: a link could be used before it is valid, and a crash after the send would leave a delivered link that never works. |
| G. Grant the mailer direct `UPDATE` on `token_hash` | — | Rejected: no lease or eligibility enforcement; contradicts "no table privileges" (§2.8.3). |

##### 2.8.4.3 Relay claim verification — why `mail_prepare` cannot authorize an arbitrary event

**Dispatch record.** For email events, the relay's T2 records the dispatch **before** the message exists: `dispatched_at` set and `dispatch_generation` incremented, then commit, then publish. A message carries `{event_id, dispatch_generation}`. Both are identifiers, not secrets, so the rule that messages carry event identifiers only (§2.8.3) still holds.

**Authorization predicate in `mail_prepare`.** A claim (lease) is created **only** if **all** of the following hold. This replaces the revision 2.3 eligibility rule, which did not require a dispatch.

1. `event_type` is one of the three email purposes;
2. `dispatched_at IS NOT NULL` **and** `dispatch_generation` equals the value supplied by the caller;
3. `mail_completed_at IS NULL`;
4. `created_at` lies within the delivery window (`OQ-30`);
5. *(withdrawn 2026-12-16; the number is kept so that references stay valid)* the linked token record is checked **after** the claim, as described below;
6. no live lease is held (`mail_lease_until IS NULL OR mail_lease_until <= clock_timestamp()`).

The check and the lease write are **one** `UPDATE … WHERE <predicate> RETURNING` statement, so there is no gap between check and claim.

**Linked record: checked after the claim (amended 2026-12-16).** Once the claim has succeeded, `mail_prepare` looks for the linked record (`auth_tokens.outbox_event_id` or `invitations.current_send_event_id` equals the event ID) in the same transaction. If the record is missing, has another purpose than the event, or is no longer valid, `mail_prepare` closes the event (`mail_outcome = 'skipped'`) and returns `skip`. The event keeps its raised `mail_lease_generation`.

*Rationale.* Earlier text made the record's existence condition 5 of the claim, which contradicted §2.8.5.4, item 2: conditions on other tables are not part of the atomic claim, because after waiting for a concurrent change of the event row, PostgreSQL re-evaluates the conditions with the new version of that row only, and still reads other tables from the statement's original snapshot. Claim and closure commit together, so no other session ever sees a usable lease on such an event, and the caller receives no generation. Closing the event also stops the relay from redispatching an event that can never be delivered. `mail_record_token` still re-checks the record under its row lock before any send is authorized.

*What this depends on.* Closing cannot be undone, so the event and its record must be committed by the same transaction (§2.8.2 a); otherwise the mailer could close an event whose record is still to come. The database does not enforce this; it is an obligation of the application, to be covered by a Phase 2 test. An event closed because its invitation had expired stays closed: the invitation must be resent, which creates a new event.

**Argument.** These invariants hold whenever the mail functions run:

| # | Invariant | Enforced by |
|---|---|---|
| I1 | Only `nexus_outbox_relay` can set `dispatched_at` or `dispatch_generation` | Column grants: the relay has `UPDATE (dispatched_at, dispatch_generation, attempts, last_error)`. `nexus_mail_definer` has no `UPDATE` on these columns. `nexus_mailer` has no table privileges. `nexus_app` has no `UPDATE`. |
| I2 | No event is created already dispatched or leased | `nexus_app`'s `INSERT` `WITH CHECK` additionally requires `dispatched_at IS NULL AND dispatch_generation = 0 AND mail_lease_generation = 0 AND mail_lease_until IS NULL AND mail_completed_at IS NULL` (§2.8.1). The relay and the definer have no `INSERT`. |
| I3 | `event_type` never changes after insert | No role has `UPDATE` on `event_type` |
| I4 | A lease can only be created by `mail_prepare` | Only `nexus_mail_definer` can write the `mail_lease_*` columns, and only `mail_prepare` writes them |
| I5 | `mail_prepare` creates a lease only under the predicate above | Function body, single statement; reviewed and tested |
| I6 | `mail_record_token` and `mail_mark_sent` act only for the current lease generation (`mail_mark_sent`'s stale-report exception is in §2.8.4.4) | Fencing (§2.8.4.4) |

**Trust assumptions.** `nexus_migrator` credentials are not available at runtime, and no superuser is used by any process. Both are already required by §2.1.

**Conclusion.** From I1–I5, every lease corresponds to an event that the relay committed as dispatched, with the dispatch generation named in the message. From I6, no token hash is stored and no completion is recorded without such a lease. So a mailer, even a compromised one, **cannot turn an arbitrary or undispatched event ID into a delivery claim**. Its only power is to process events the relay actually dispatched, which is its job.

**What else the predicate rules out:**

- A business event of any tenant fails condition 1.
- An email event the relay has not yet dispatched fails condition 2.
- A message from a superseded dispatch also fails condition 2.

**Recipients are never taken from the event or the message.** The recipient is always read from the linked record: the user's email, or the invitation's email. A forged or replayed event can therefore only cause an email to the record's own legitimate recipient.

**Uniform responses are not authorization.** For every failed predicate, `mail_prepare` still returns the identical `skip`, so callers cannot probe whether events exist. Authorization rests **only** on the predicate and the invariants above, never on the secrecy of event IDs or on the uniformity of responses. `busy` is returned only to a caller whose message names the event's current dispatch.

**Redispatch sweep (recovery for relay crashes).** A relay crash after T2 commits but before the message is published would leave a dispatched event without a message. The relay therefore periodically re-dispatches email events where all of these hold, **checked on the row locked with `FOR UPDATE SKIP LOCKED`, in the same transaction that increments `dispatch_generation`** (revision 2.5, §2.8.5.4):

- `dispatched_at` is older than the redispatch interval (`OQ-30`) — the redispatch **resets `dispatched_at = now()`** and increments `attempts` up to a cap (revision 2.6, finding D10);
- `mail_completed_at IS NULL`;
- the event is inside the delivery window;
- no live lease is held.

A redispatch increments `dispatch_generation`, which invalidates older messages still queued. The redispatch interval must exceed normal queue latency, so healthy messages are not invalidated. Business (non-email) events keep the original ordering (enqueue, then set `dispatched_at`); their consumers are idempotent.

##### 2.8.4.4 Delivery lease and fencing

| Aspect | Rule |
|---|---|
| Columns (`outbox_events`) | `mail_lease_generation bigint NOT NULL DEFAULT 0`: monotonic, **never decremented or reset**. `mail_lease_until timestamptz`. `mail_lease_holder text`: worker instance identifier, **diagnostic only, never used for authorization**. (Replaces the revision 2.3 random `mail_lease_id`.) |
| Ownership | The lease belongs to whoever received the **current** `mail_lease_generation` from `mail_prepare`, until `mail_lease_until`. Ownership is proven only by presenting that generation. |
| Acquisition | `mail_prepare` sets `mail_lease_generation = mail_lease_generation + 1`, `mail_lease_until = clock_timestamp() + lease duration`, `mail_lease_holder = :worker_id`, and returns the new generation plus the **remaining lease time in seconds, computed by the database**, so the worker never compares its own clock with the database clock. |
| Expiry | A lease is live while `mail_lease_until > clock_timestamp()`. Duration: **Open** (`OQ-30`). It must exceed the provider call's hard timeout plus a safety margin. |
| Reclaiming | An expired lease can be taken by the next `mail_prepare` call that satisfies the authorization predicate (§2.8.4.3): a redelivered message, a Celery retry, or a redispatch. Reclaiming increments the generation, so the previous holder becomes stale. There is **no lease renewal**: one lease covers one delivery attempt. |
| Fencing | `mail_record_token(event_id, lease_generation, …)` acts only if, in the same statement, `mail_lease_generation = :lease_generation AND mail_lease_until > clock_timestamp() AND mail_completed_at IS NULL`. Otherwise it returns `stale` and writes nothing. Because generations only increase, a stale worker's generation can **never** match again. |
| Completion report | *Superseded in revision 2.5 by §2.8.5.2 (finding F1): completion is accepted only for a generation that received `send`.* Revision 2.4 text: `mail_mark_sent(event_id, lease_generation, provider_message_id)` records completion for the current, live generation. It also accepts a **stale** generation (`1 ≤ generation ≤ current`) **only** as a completion report, when `mail_completed_at IS NULL` and the stored `token_hash` is not NULL. A send that happened is a fact, and recording it avoids a further duplicate. It never changes `token_hash` and never extends a lease. A generation greater than the current one is always rejected. |
| Worker send rule | After `mail_record_token` returns `send`, the worker sends **only if** the remaining lease time (database-reported remaining time minus locally elapsed monotonic time) exceeds the provider timeout plus the margin. Otherwise it abandons the attempt without sending and lets the lease expire. |
| Limit of fencing | Fencing protects **database writes**, not the external send. A worker paused (GC, VM suspend) between its last check and the provider call can still send after its lease expired. Consequence: at most a **duplicate email with the identical link**, because the token is deterministic. Mitigated by the provider idempotency key (event ID) where supported. Accepted. |

**Stale worker behaviour**

| Where the worker discovers it is stale | Result |
|---|---|
| `mail_record_token` returns `stale` | Sends nothing; ends the task as successful (another holder owns delivery); logs at info level |
| Local deadline check before sending fails | Sends nothing; ends the task; the lease expires and is reclaimed |
| `mail_mark_sent` after a completed send | Accepted as a completion report (above) |

##### 2.8.4.5 Crash and retry behaviour

**Task semantics:**

- Mail tasks use late acknowledgement (`acks_late`), and are rejected back to the queue if the worker process is lost. A message is therefore redelivered after a crash.
- Retries use bounded exponential backoff. A retry never carries the token: it re-derives it.

| Crash point | State left behind | Recovery | Outcome |
|---|---|---|---|
| Relay, before T2 commits | Event pending | Next relay cycle claims it | Normal delivery |
| Relay, after T2 commits, before publish | Event dispatched; no message | Redispatch sweep (§2.8.4.3); `dispatch_generation + 1` | Normal delivery, delayed |
| Mailer, after `mail_prepare`, before T4 | Lease live; no hash | Lease expires; redelivered message or redispatch reclaims it (generation + 1) | Same token derived; normal delivery |
| **Mailer, after T4 commits, before the send** (token prepared, not delivered) | Hash committed; no email sent | Lease expires; reclaimed; same token derived; `mail_record_token` sees the **same hash** and returns `send` | One email with the original link; no second token |
| Mailer, after provider acceptance, before T5 | Hash committed; email delivered; not marked | Reclaimed; same token; `send`; provider idempotency key de-duplicates where supported | At most a duplicate email with the identical link |
| Mailer, after T5 | Completed | Redelivered message → `skip` (condition 3) | Nothing further |
| Token consumed, superseded or expired while a retry is pending | Record invalid | `mail_prepare` closes the event as `skipped` | No email sent |
| Delivery window exceeded | Not completed | No longer eligible; relay maintenance records `last_error` and alerts (§2.8.3 *Final failure*) | User or tenant admin requests a new email |

#### 2.8.5 Security review of the delivery protocol (revision 2.5)

> **Revision 2.7:** references below to `nexus_mail_definer` mean the owner of the function concerned (§2.8.8.1). For example, the guard's "not while `current_user = 'nexus_mail_definer'`" now applies to all three mail owners, and only `nexus_mail_token_owner` may set a hash.

A review of §2.8.2–§2.8.4. Each property is mapped to what **actually** enforces it, in four categories:

- **Grant**: privileges and column grants;
- **Constraint**: table constraints and guard triggers, independent of function bodies;
- **Function**: the predicate in a function body;
- **Trust**: an assumption about the `nexus_mailer` process that the database **cannot** verify.

Where revision 2.4 relied only on a function body, or was incomplete, a change is specified and marked **Change**. This section is accepted within the scope and exclusions in §6; A5-1, A5-2, A5-4 and A5-5 stay **Open**.

##### 2.8.5.1 Findings summary

| # | Finding | Severity | Change |
|---|---|---|---|
| F1 | The stale-report rule in revision 2.4 (`1 ≤ generation ≤ current`) accepted a generation that never passed `mail_record_token`. A worker that crashed or abandoned **before** sending could report success. | High | Completion is accepted only for a generation that received `send` (§2.8.5.2) |
| F2 | `provider_message_id` was accepted but there was **no column** to store it, and nothing made completion write-once beyond the function body | Medium | New columns; write-once completion enforced by a guard trigger (§2.8.5.2, §2.8.5.5) |
| F3 | Immutability of the token hash, recipient, purpose, expiry and lease columns rested on function bodies alone. `nexus_mail_definer` owns all three functions and holds `UPDATE` on the lease columns, so a bug in **any one** function could break the others' guarantees | Medium | Column-transition **guard triggers** (§2.8.5.5) |
| F4 | `mail_record_token` stored a `key_id` parameter but did not require it to equal the record's fixed `key_id`, and did not check that the event's purpose matches the record's purpose | Medium | Both checks are required (§2.8.5.3) |
| F5 | The atomicity of the claim depended on unstated assumptions: transaction isolation level, and that the relay's redispatch is a conditional update on a locked row | Medium | Both stated as requirements (§2.8.5.4) |
| F6 | Whether the hash corresponds to the token actually sent cannot be verified by the database. This was implicit. | Inherent | Stated as a **trust** boundary; mailer self-check required (§2.8.5.3) |
| F7 | Whether a reported provider success is genuine cannot be verified by the database | Inherent | Stated as a **trust** boundary; reconciliation recommended (§2.8.5.2) |

##### 2.8.5.2 Stale `mail_mark_sent` — review and revised rule

**Change: new columns on `outbox_events`** (email events only; written by `nexus_mail_definer`):

- `mail_send_generations bigint[] NOT NULL DEFAULT '{}'`: every lease generation for which `mail_record_token` returned `send`. Its size is bounded by the maximum number of attempts (`OQ-30`), enforced by a `CHECK` on its cardinality.
- `mail_provider_message_id text`: from the provider success response. Write-once. `CHECK`: 1–255 printable ASCII characters.
- `mail_completed_generation bigint`: the generation whose report completed the event. Write-once.

**Change: when `mail_record_token` returns `send`**, the same statement appends the caller's generation to `mail_send_generations`.

**Revised rule (replaces the §2.8.4.4 *Completion report* row).** `mail_mark_sent(event_id, lease_generation, provider_message_id)` writes only if **all** hold, in one conditional `UPDATE`:

1. `mail_completed_at IS NULL`;
2. `:lease_generation = ANY(mail_send_generations)`: this generation was authorized to send, and its hash was recorded;
3. *(withdrawn in revision 2.7, §2.8.8.1; the number is kept so that references stay valid)* no stored `token_hash` is required. Condition 2 already implies that the hash was recorded. A completion can therefore still be recorded after an invitation's hash was cleared by acceptance, revocation or a resend;
4. `provider_message_id` satisfies the format `CHECK`.

It does **not** require the lease to be live. Current and stale generations are treated alike: what matters is that the generation was authorized to send. The rule protects a fact that has already happened (the provider accepted the message). It does not grant permission to act.

**Writes:**

- **Only** `mail_completed_at`, `mail_outcome = 'sent'`, `mail_provider_message_id` and `mail_completed_generation`.
- `auth_tokens.sent_at`, only if it is NULL.

**Return values:**

- `recorded`
- `already_recorded`: the event is already complete with the same provider message ID
- `already_recorded_other`: complete, with a different provider message ID, or with the outcome `skipped` or `cancelled`. The mailer emits a duplicate-send metric, with no token.
- `rejected`: condition 2 or 4 failed. The mailer raises an alert.

**Verification of the requested properties**

| Property | Holds? | Enforced by |
|---|---|---|
| Cannot modify the current lease holder or generation | Yes | Function (writes no lease column); **Constraint**: guard trigger allows `mail_lease_*` changes only as a +1 claim while incomplete (§2.8.5.5) |
| Cannot modify or replace the stored token hash | Yes | Function (writes no hash); **Grant**: `mail_mark_sent` touches only the columns above; **Constraint**: hash write-once trigger |
| Cannot overwrite newer delivery information | Yes | Function condition 1; **Constraint**: completion columns are write-once once `mail_completed_at` is set |
| Cannot mark an already completed event again | Yes | Same; returns `already_recorded` / `already_recorded_other` without writing |
| Records provider message identity consistently | Yes | Stored once, with the generation that reported it; later differing reports are refused and counted |
| Cannot report success without a genuine provider success | **Partly**: only a generation that was authorized to send can report (F1 closed). Whether the provider really accepted the message is **Trust** (F7). | Mailer rule: report **only** on a definitive provider success (2xx with a message ID). A timeout or ambiguous response is treated as failure: the task retries and sends the identical link again (§2.8.2 d). A compromised mailer could falsely report success and suppress one email. It could equally just not send, so the boundary is not weakened. **Recommended:** reconcile `mail_provider_message_id` against the provider's delivery events. Its feasibility depends on the provider chosen (`OQ-08`). |

**Remaining race conditions (accepted, documented)**

| Race | Outcome |
|---|---|
| A stale holder A (generation g, authorized) and the current holder B (g+1) both send before either reports | Duplicate email with the **identical** link; the first report wins; the second gets `already_recorded_other` |
| A's report lands before B's `mail_record_token` | B gets `skip` (event complete) and sends nothing. No duplicate. |
| `mail_prepare` closes the event as `skipped` (token consumed or superseded) while A's send is in flight | A's later report gets `already_recorded_other`. The outcome stays `skipped` although an email went out. This is diagnostic inaccuracy only: the link in that email is already invalid or consumed. |
| A token is superseded between `mail_record_token` and the send | The email contains a link that no longer works. This is intended: a newer email exists. |
| The compromise runbook cancels the event mid-send | Same: the link is dead on arrival. The runbook's purpose is met. |

##### 2.8.5.3 Token-hash persistence — review

| Property | Enforced by |
|---|---|
| The function cannot create arbitrary authentication-token records | **Grant**: `nexus_mail_definer` has **no `INSERT`** on `auth_tokens` or `invitations`; `nexus_mailer` has no table privileges. Only `nexus_app` creates records, in the API transaction T1. |
| The hash can be persisted only for the record linked to the authorized event | **Function**: the record is located **by the event**: `auth_tokens.outbox_event_id = :event_id` (unique), or `invitations.current_send_event_id = :event_id`. The caller never supplies a record ID. **Function**: the caller must hold the current live lease, which requires a relay-committed dispatch (§2.8.4.3). |
| **Change (F4):** the event and the record belong together | **Function**: the record's purpose must equal the purpose implied by `event_type`; otherwise `skip` and an alert. **Function**: the supplied `key_id` must equal the record's fixed `key_id` (`token_key_id` for invitations); otherwise `mismatch`, nothing written, alert. |
| Recipient, purpose, expiry and request identity cannot change | **Grant**: the definer's `UPDATE` covers only `auth_tokens.token_hash`, `auth_tokens.sent_at` and `invitations.token_hash`. **Constraint**: the guard trigger makes `user_id`, `purpose`, `outbox_event_id`, `key_id`, `expires_at` (and for invitations `email`, `tenant_id`, `current_send_event_id`, `token_key_id`, `token_expires_at`, `expires_at`) immutable for **every** role, except that `nexus_app` may change the invitation's send fields, and `expires_at` with a new send, under the rules in §2.8.5.5. The recipient is never read from the event or the message (§2.8.4.3). |
| An existing committed hash cannot be replaced by a different hash | **Function**: `SET token_hash = :h WHERE … AND token_hash IS NULL`; if the stored value differs, `mismatch`. **Constraint**: guard trigger: `token_hash` may go from NULL to a value; it may **never** change from one value to another; it may be cleared to NULL only by `nexus_app` (invitation resend or cancelled send, acceptance, revocation) or the maintenance runbook, **never** while `current_user = 'nexus_mail_definer'`. **Constraint**: unique index on `token_hash`; `CHECK (octet_length(token_hash) = 32)`. |
| The persisted hash corresponds to the exact token sent (F6) | **Trust**, made explicit. The database has no key and cannot check the relationship. **Mailer requirement:** derive the token once; compute the hash from the exact string; after rendering the email, **extract the token from the rendered body and re-hash it**; send only if it equals the hash for which `mail_record_token` returned `send`. Fixed HMAC test vectors. A compromised mailer could record a hash for a different token, but it holds the keys anyway, so this does not widen its power. |
| Retries reproduce the same valid token and never invalidate a delivered link | **Function plus constraint**: all derivation inputs are fixed in T1 and immutable (above). Same inputs give the same token and hash, so the retry gets `send` with **no write that changes anything**. A `mismatch` writes nothing, so the delivered link stays valid. A key is retired only when no deliverable record uses it (§2.8.2 g). Only intentional actions invalidate a link: supersession, resend, revocation, the compromise runbook. All of them happen outside the delivery path. |

##### 2.8.5.4 Dispatch generation and lease acquisition — atomicity review

**Mechanism.** `mail_prepare` performs the check and the claim in **one** `UPDATE outbox_events SET <lease> WHERE id = :e AND <predicate incl. dispatch_generation = :g and no live lease> RETURNING …`.

Under PostgreSQL's **READ COMMITTED**, a concurrent `UPDATE` of the same row waits for the row lock. Once the other transaction commits, PostgreSQL **re-evaluates the `WHERE` clause against the newly committed row version** before writing. Two writers therefore cannot both satisfy the predicate on the same row version.

**Change (F5), requirements:**

1. The mailer's connections run at **READ COMMITTED**. A catalog/connection test asserts this. Under a stricter level the claim stays safe but fails with serialization errors, which are treated as `busy`.
2. The **claim-relevant conditions** (generation, lease, completion, type, dispatch) are all columns of the row being updated. Conditions on other tables (the linked record exists and is valid) are **not** part of the atomic claim. They are re-checked under row lock by `mail_record_token`, which is the step that matters.
3. `mail_prepare` does not use `SKIP LOCKED`, so a contended claim is resolved by re-evaluation, never by silent skipping.
4. The relay's redispatch **locks the row** (`FOR UPDATE SKIP LOCKED`) and checks "not completed, no live lease, dispatched long enough ago" **on the locked row, in the same transaction** that increments `dispatch_generation`.

**Scenarios**

| Scenario | Interleaving | Result |
|---|---|---|
| Two mailers receive the same dispatch g | Both run `mail_prepare(e, g)` | One updates; the other waits, re-evaluates, finds a live lease, updates 0 rows → `busy`. **One lease.** |
| New dispatch g+1 committed while message g is in transit | Redispatch requires no live lease, so no lease exists for g | Message g arrives → `dispatch_generation = g` is false → `skip`, no lease |
| Redispatch and `mail_prepare(e, g)` race | Both target the same row | Relay first: it holds the row lock; the mailer waits, re-evaluates, sees g+1 → `skip`. Mailer first: lease live; the relay locks afterwards, sees a live lease, does not redispatch. **Never both.** |
| Old message g arrives after g+1 is committed | — | `skip`, no lease |
| Relay crash after dispatch commit, before publish | — | No message; the sweep redispatches g+1 once the interval passes; recovered |
| Old relay instance publishes `{e, g}` late (paused between commit and publish) after the sweep committed g+1 | — | Mailer: `skip`. The g+1 message is processed normally. |
| `busy` received | The holder is alive, or crashed with a live lease | The mailer acknowledges and drops the message. Recovery uses the holder's own redelivered message (late acknowledgement) or, if the holder abandoned the attempt, the redispatch sweep. |

**Conclusion.** Given requirements 1–4, **no interleaving lets a stale dispatch obtain a valid lease**. A lease is created only when the row's current `dispatch_generation` equals the message's value at the moment of the write, under the row lock. The one residual that is not a lease problem: a stale **lease** holder can still complete an external send (R-28, §2.8.4.4).

##### 2.8.5.5 Change: column-transition guard triggers

`BEFORE UPDATE` row triggers, owned by `nexus_migrator`. Only the table owner can disable them, and no runtime role is the owner. They enforce the invariants above independently of function bodies (F3). Trigger functions are not `SECURITY DEFINER` and use a fixed `search_path`.

| Table | Rule (violations raise an error and abort the statement) |
|---|---|
| `outbox_events` | `id`, `tenant_id`, `event_type`, `payload`, `created_at` immutable. `dispatch_generation` changes only by +1. `mail_lease_generation` changes only by +1, and only while `mail_completed_at IS NULL`. `mail_send_generations` may only gain elements. Once `mail_completed_at` is set, `mail_completed_at`, `mail_outcome`, `mail_provider_message_id`, `mail_completed_generation` and all `mail_lease_*` columns are immutable. |
| `auth_tokens` | `id`, `user_id`, `purpose`, `outbox_event_id`, `key_id`, `created_at`, `expires_at` immutable. `token_hash`: NULL → value only; never changed or cleared. `sent_at`, `consumed_at`, `superseded_at`: write-once. |
| `invitations` *(amended 2026-12-24)* | `id`, `tenant_id`, `email` immutable. `accepted_at`, `revoked_at`: write-once. `token_hash`: never changed from one value to another; cleared to NULL only when the caller is not `nexus_mail_definer`; NULL whenever `accepted_at` or `revoked_at` is set. **Send fields** (`current_send_event_id`, `token_key_id`, `token_expires_at`): never changed when the caller is `nexus_mail_definer`; all set or all NULL; any change to them also changes `current_send_event_id` and leaves `token_hash` NULL; the key and the expiry may equal their previous values. An `UPDATE` that changes the send fields to a set state (first send or resend) requires `expires_at` equal to `token_expires_at` and later than `clock_timestamp()`. `expires_at` changes only in such an `UPDATE`. A cancelled send (all three to NULL) therefore leaves `expires_at` unchanged, and an unrelated `UPDATE` is not checked for a future expiry. |

`current_user` inside the `SECURITY DEFINER` mail functions is `nexus_mail_definer`. That is how the trigger distinguishes the delivery path from the API path.

#### 2.8.6 Database security boundary review (revision 2.6)

> **Revision 2.7:** the matrix in §2.8.6.3 is superseded by §2.8.8.4; `OQ-32` is resolved (§2.8.8.1).

**Scope:** the guard triggers (§2.8.5.5), the privileges of every database role, and the concurrency assumptions behind the delivery protocol. This section is accepted within the scope and exclusions in §6; A5-1, A5-2, A5-4 and A5-5 stay **Open**.

**What this section does and does not establish.** It is a design review. It establishes what the design **requires**. It does **not** demonstrate that a running system meets those requirements. That evidence comes from the catalog, privilege and interleaving tests in [TESTING](../TESTING.md) §5.5 and §10, the G2 prototype, and the security review of the actual SQL (R-27).

##### 2.8.6.1 Findings

| # | Finding | Severity | Resolution |
|---|---|---|---|
| D1 | Ordinary triggers **do not fire** when `session_replication_role = replica`. A role granted `SET` on that parameter (possible since PostgreSQL 15) could bypass every guard. | High | Guard triggers are created `ENABLE ALWAYS`; no role is granted `SET` on `session_replication_role` (§2.8.6.2) |
| D2 | `BEFORE` triggers fire in **alphabetical order**, and a later one can still modify `NEW` after the guard has checked it | Medium | Guard triggers are named to sort **last** (`zz_guard_<table>`); catalog test (§2.8.6.2) |
| D3 | Guards covered `UPDATE` only. A role able to `DELETE` and re-`INSERT` a row could change its identity, and `nexus_app` could `INSERT` an `auth_tokens` row with a **pre-chosen `token_hash`**, creating a usable reset token for any user without the mail path. | High | Column-level `INSERT` grants, `BEFORE INSERT` and `BEFORE DELETE` guards (§2.8.6.2–§2.8.6.3) |
| D4 | `nexus_app` holds `UPDATE` on `invitations.token_hash` (to clear it on resend), which would also allow setting an arbitrary value | High | Guard: `nexus_app` may set `invitations.token_hash` only to NULL |
| D5 | The relay can read `outbox_events.payload`, which it never needs (it publishes identifiers only) | Low | Column-level `SELECT` excluding `payload` |
| D6 | The relay's `DELETE` could remove pending email events, suppressing delivery | Low | `BEFORE DELETE` guard: an email event can be deleted only after completion or after its delivery window |
| D7 | One owner role (`nexus_mail_definer`) holds the union of the privileges of three functions. Each function can therefore do more than it needs; the guard triggers limit, but do not remove, that excess. | Medium | Split into three owner roles: **recommended, decision Open** (`OQ-32`, §2.8.6.3) |
| D8 | `PUBLIC` defaults (`TEMPORARY` and `CONNECT` on the database, `CREATE` on schemas in older clusters, `EXECUTE` on new functions) are not revoked anywhere in the documents | Medium | Revoked explicitly (§2.8.6.3) |
| D9 | No document gave the per-table privileges of `nexus_app`, only "as granted per table" | Medium | Matrix in §2.8.6.3 (Proposed) |
| D10 | **Redispatch storm:** the sweep re-dispatched events whose `dispatched_at` is older than the interval but did not say that it **resets** `dispatched_at`, so the same event could be re-dispatched on every cycle | Medium | The redispatch sets `dispatched_at = now()` and increments `attempts`, with a cap (§2.8.6.4) |
| D11 | Several concurrency assumptions were implicit: snapshots inside multi-statement functions, lock order, primary-only execution, Celery visibility timeout, retryable SQLSTATEs, timeouts | Medium | Stated as requirements in §2.8.6.4 |
| D12 | §2.1 was inconsistent with later revisions: the relay row lacked `dispatch_generation`, and the `nexus_mail_definer` row was malformed | Low | Corrected in §2.1 |
| D13 | Predefined roles such as `pg_write_all_data` would override table privileges if granted to a runtime role | Medium | Catalog test: no runtime role is a member of any predefined role |

##### 2.8.6.2 Guard triggers and trigger functions — security properties

| Property | Requirement | How a runtime role is prevented from bypassing it |
|---|---|---|
| Ownership | The tables and the trigger functions are owned by `nexus_migrator`. No runtime role is the owner. | Only the owner (or a superuser) can `DROP`/`ALTER` a trigger, `ALTER TABLE … DISABLE TRIGGER`, `CREATE OR REPLACE` the function, or create a rewrite `RULE`. No runtime role is a superuser, and **no runtime role is a member of `nexus_migrator`** (checked in `pg_auth_members`), so none can act as the owner via `SET ROLE` or inheritance. |
| Execution context | Trigger functions are **not** `SECURITY DEFINER`. They run as the role performing the statement, read **only** `OLD`, `NEW`, `TG_OP` and `current_user`, and access no tables. | They need no privileges, so ownership confers nothing usable at runtime |
| `EXECUTE` | `REVOKE EXECUTE … FROM PUBLIC` on every trigger function. PostgreSQL checks `EXECUTE` when a trigger is **created**, not when it fires, so revoking does not disable the guard. A trigger function cannot be called directly. | No role can attach the function to another table (`TRIGGER` privilege is withheld, below) |
| `search_path` | `SET search_path = pg_catalog, pg_temp`; built-ins only | Nothing can be shadowed |
| Enablement | `ALTER TABLE … ENABLE ALWAYS TRIGGER zz_guard_*` (D1) | It fires even under `session_replication_role = replica`. No role holds `SET` on that parameter (checked in `pg_parameter_acl`). |
| Order | Named `zz_guard_<table>`, so it is the last `BEFORE` row trigger (D2) | Later-firing triggers cannot alter `NEW` after the check |
| `TRIGGER` privilege | No runtime role has `TRIGGER` on any table | A runtime role cannot add a competing trigger. It also has no `CREATE` on any schema, so it could not own a trigger function anyway. |
| `TRUNCATE` | No runtime role has `TRUNCATE` | `TRUNCATE` fires no row triggers, so it would bypass `BEFORE DELETE` guards |
| Superuser and `BYPASSRLS` | No runtime role is `SUPERUSER`. `BYPASSRLS` does **not** bypass triggers. | A superuser can do anything; superuser credentials are outside the runtime (§2.1) |
| Role identity | Guards that depend on the caller test `current_user`. They **never** trust session settings such as `app.*`, which any session can set. Inside the mail functions `current_user` is the owning role; elsewhere it is the login role. | No runtime role is a member of any `NOLOGIN` owner role (`pg_auth_members`), so none can `SET ROLE` to impersonate it |
| Concurrency | Every guard compares `OLD` with `NEW` for **one row**. Under READ COMMITTED, a `BEFORE UPDATE` trigger runs on the row version actually being updated, while the row lock is held (after any re-check of the `WHERE` clause). Guards perform **no cross-row reads**, because those would be subject to concurrent changes. | Race-free by construction for row-local rules |
| Migrations | Guards also apply to `nexus_migrator` (triggers ignore ownership unless disabled). A migration that must change a guarded column disables the guard explicitly, inside its own transaction, and re-enables it. This is visible in the migration diff and requires security review. | — |
| Other privileged functions | Guards apply to **every** role and every path: the invitation lookup, the mail functions, any future `SECURITY DEFINER` function, and maintenance runbooks. A catalog test enumerates all `SECURITY DEFINER` functions (`pg_proc.prosecdef`) and fails if any is not on the reviewed allow-list. | A new privileged function cannot appear unreviewed |

**Complete guard rules** (extends §2.8.5.5; caller "mail owner" means any role owning a mail function):

| Table | `BEFORE INSERT` | `BEFORE UPDATE` | `BEFORE DELETE` |
|---|---|---|---|
| `outbox_events` | `dispatched_at` NULL, `dispatch_generation` 0, `mail_lease_generation` 0, `mail_send_generations` empty, all other `mail_*` NULL (also covered for `nexus_app` by the RLS `WITH CHECK`) | §2.8.5.5 rules | An email event may be deleted only if `mail_completed_at` is set or its delivery window has ended (D6) |
| `auth_tokens` | `token_hash`, `sent_at`, `consumed_at`, `superseded_at` NULL; `expires_at > created_at` (D3) | §2.8.5.5 rules | Only rows that expired, or were consumed or superseded, longer ago than the retention period (value with `OQ-30`) (D3) |
| `invitations` | `token_hash` NULL (D3). Send fields all set or all NULL; if set, `expires_at` equals `token_expires_at` and is later than `clock_timestamp()`. An unsent invitation (all NULL) has no equality or future-time requirement *(2026-12-24)* | §2.8.5.5 rules; **additionally** a caller that is not a mail owner may change `token_hash` only to NULL (D4) | Not granted to any runtime role. Tenant purge is a maintenance operation. |

##### 2.8.6.3 Role-versus-operation matrix (Proposed)

Legend:

- **S I U D** = `SELECT` / `INSERT` / `UPDATE` / `DELETE`. Column lists in parentheses mean column-level grants.
- **RLS** = also limited by row-level security.
- **G** = also limited by a guard trigger.
- — = no privilege.

| Object | `nexus_app` | `nexus_outbox_relay` | `nexus_mailer` | `nexus_mail_definer` *(see `OQ-32`)* | `nexus_invitation_lookup` | `nexus_migrator` |
|---|---|---|---|---|---|---|
| Tenant-owned business tables (incl. `tenant_memberships`) | S I U D, RLS | — | — | — | — | Owner (FORCE RLS applies) |
| `audit_events`, `task_activity` (append-only) | S I, RLS | — | — | — | — | Owner |
| `tenants` | S I U | — | — | S (`id`, `name`) | — | Owner |
| `users` | S I U | — | — | S (`id`, `email`, `display_name`) | — | Owner |
| `user_credentials` | S I U | — | — | — | — | Owner |
| `sessions` | S I U D | — | — | — | — | Owner |
| `auth_tokens` | S (`id`, `user_id`, `purpose`, `token_hash`, `expires_at`, `consumed_at`, `superseded_at`); I (`id`, `user_id`, `purpose`, `outbox_event_id`, `key_id`, `created_at`, `expires_at`); U (`consumed_at`, `superseded_at`); D, G | — | — | S (listed, §2.8.3); U (`token_hash`, `sent_at`), G | — | Owner |
| `invitations` | S I U, RLS, G (`token_hash` only to NULL) | — | — | S (listed); U (`token_hash`), RLS, G | S (minimal columns), role-specific policy | Owner |
| `outbox_events` | I only, RLS `WITH CHECK`, G | S (all columns **except `payload`**, D5); U (`dispatched_at`, `dispatch_generation`, `attempts`, `last_error`); D, G | — | S (listed, incl. `payload`); U (`mail_*` only), RLS, G | — | Owner |
| `TRUNCATE`, `REFERENCES`, `TRIGGER` on any table | — | — | — | — | — | Owner |
| `EXECUTE`: invitation lookup function | ✓ | — | — | — | (owner) | (creates) |
| `EXECUTE`: `mail_prepare`, `mail_record_token`, `mail_mark_sent` | — | — | ✓ | (owner) | — | (creates) |
| `EXECUTE`: guard trigger functions | — | — | — | — | — | Owner (`PUBLIC` revoked) |
| Sequences | None exist: IDs are application-generated UUIDs ([ADR-006](ADR-006-PRIMARY-KEYS.md)). Any future sequence grants `USAGE` only to the role that needs it. | | | | | |
| Schema | `USAGE` | `USAGE` | `USAGE` | `USAGE` | `USAGE` | Owner, `CREATE` |
| Database | `CONNECT` | `CONNECT` | `CONNECT` | — (`NOLOGIN`) | — (`NOLOGIN`) | `CONNECT` |
| `TEMPORARY` on the database | — | — | — | — | — | — |
| Role attributes | `NOSUPERUSER NOBYPASSRLS NOCREATEROLE NOCREATEDB NOREPLICATION`; member of no role | same | same | `NOLOGIN`, same | `NOLOGIN`, same | `NOSUPERUSER NOBYPASSRLS`; member of the `NOLOGIN` owner roles `WITH INHERIT FALSE, SET TRUE` (to transfer function ownership) |

**`PUBLIC` revocations (D8):**

- `REVOKE ALL ON DATABASE … FROM PUBLIC` (`CONNECT` and `TEMPORARY` are granted explicitly per role).
- `REVOKE CREATE ON SCHEMA public FROM PUBLIC` (already the default since PostgreSQL 15; stated for clarity).
- `ALTER DEFAULT PRIVILEGES … REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC`.
- No runtime role is a member of any predefined role (`pg_read_all_data`, `pg_write_all_data`, `pg_signal_backend`, …) (D13).

**Privileges that remain broader than strictly necessary:**

| Item | Why it remains | Mitigation |
|---|---|---|
| One mail owner role for three functions (D7) | Splitting adds two roles. **Recommendation:** three owners (`nexus_mail_prepare_owner`, `nexus_mail_record_owner`, `nexus_mail_complete_owner`), each holding only its own function's column privileges. Guard rules then test membership in that set. | Guard triggers; decision **Open** (`OQ-32`), to be taken at ADR-005 acceptance |
| `nexus_mail_definer` reads `users.email` and `display_name` of **any** user (`users` has no RLS) | Selecting by the linked record is enforced only inside the function | Function review; allow-listed outputs; the mailer cannot run its own queries |
| `nexus_app` reads `auth_tokens.token_hash` | Needed in the consumption `WHERE` clause | Hashes of high-entropy tokens are not usable as tokens |
| `nexus_migrator` can `SET ROLE` to the owner roles | Needed for `ALTER FUNCTION … OWNER TO` | The migrator already owns the tables; its credentials never reach the runtime |
| `nexus_app` S I U on global identity tables | Required by sign-up, sign-in and profile flows; global tables have no RLS | Accepted limitation (R-24); application authorization |

##### 2.8.6.4 Concurrency and transaction requirements

**Transitions and their protection**

| Transition | Actor | Protection |
|---|---|---|
| Insert event | `nexus_app` (T1) | Insert-only; initial state enforced by the RLS `WITH CHECK` and the `BEFORE INSERT` guard |
| Initial dispatch | Relay (T2) | `SELECT … WHERE dispatched_at IS NULL … FOR UPDATE SKIP LOCKED LIMIT n`, then update the locked rows **in the same transaction**, commit, then publish |
| Redispatch | Relay | Lock with `FOR UPDATE SKIP LOCKED`; check "incomplete, no live lease, `dispatched_at` older than the interval, inside the window, `attempts` below the cap" **on the locked row**; set `dispatched_at = now()`, `dispatch_generation + 1`, `attempts + 1` (D10); commit; publish |
| Claim lease | `mail_prepare` | A single conditional `UPDATE` on the event row as the function's **first** statement. The row lock is held until the function's transaction ends. |
| Close as skipped | `mail_prepare` | After the claim, under the same lock; completion columns write-once (guard) |
| Record hash | `mail_record_token` | **First** statement locks the event row and checks the lease (`SELECT … FOR UPDATE`, or a conditional `UPDATE`). Then a single conditional `UPDATE` of the token record. Then the `mail_send_generations` append. All in one transaction. The G2 prototype departs from this (requirement 2). |
| Complete | `mail_mark_sent` | **First** statement: a conditional `UPDATE` of the event row; then `auth_tokens.sent_at` |
| Consume | `nexus_app` (T6) | A single conditional `UPDATE … RETURNING` on the token record. Subject to the known lock-wait limitation under *Sufficiency* (A5-5, Open) |
| Supersede, resend, runbook | `nexus_app`, maintenance | Conditional `UPDATE`s; any statement touching both an event and a token record follows the lock order below |

**Assumptions that were implicit and are now requirements (D11):**

1. **Isolation level.** Every runtime role's connections run at READ COMMITTED. This applies to the relay and to `nexus_app`, not only the mailer.
2. **Snapshots inside functions.** In a multi-statement PL/pgSQL function under READ COMMITTED, **each statement takes a new snapshot**. Every mail function therefore locks the event row in its **first** statement and makes every lease decision on that locked row. Each later check on another table is a **single conditional `UPDATE`** (check and write in one statement), never a read followed by a separate write. *(Amended 2026-12-16)* `mail_prepare` departs from this: it reads the linked record without locking it and then closes the event if the record is missing or invalid (§2.8.4.3). That authorizes no send, and the closure is correct because a missing record cannot still be to come (the event and its record are committed together) and an invalid record does not become valid again (requirement 3). `mail_record_token` in the G2 prototype also departs from it (it locks the record, reads it, then updates it); the amendment for that is proposed, not decided (prototype EVIDENCE §10.2, §13.4).
3. **Monotonic invalidation.** The correctness of 2 relies on token validity only ever moving from valid to invalid: consumed, superseded, expired, revoked, accepted, or resent. The write-once guards enforce this, so a check that passes can only become stale in the safe direction. *(Decided by the project owner, 2026-12-24; open since 2026-12-16, prototype EVIDENCE §13.4)* `invitations.expires_at` changes only as part of a new send, which also clears `token_hash`, and the two expiry times are equal for every send. The guard enforces this (§2.8.5.5), so an expired link cannot become valid again. The G2 prototype did not include this rule; Phase 2 tests must prove it.
4. **Lock order.** Every transaction that locks both rows locks the **`outbox_events` row before the token record** (`auth_tokens` or `invitations`). The compromise runbook follows the same order. A deadlock that still occurs is detected by PostgreSQL. One transaction is aborted, which is safe because each transaction is idempotent and retried.
5. **Retryable errors.** SQLSTATE `40001` (serialization failure) and `40P01` (deadlock) are retried by the relay, the mailer and the unit-of-work layer with bounded backoff. `55P03` (lock not available) is treated as `busy`.
6. **Timeouts.** The relay and the mailer set `lock_timeout` (short) and `statement_timeout`. The cluster sets `idle_in_transaction_session_timeout`, so a stalled process cannot hold event-row locks indefinitely. Values: with `OQ-30`.
7. **Primary only.** All protocol statements run on the **primary**, never on a replica or through a cache. Lease times use the primary's `clock_timestamp()`. After a failover, a lease may be lengthened or shortened by the clock skew between the old and new primary (NTP-synchronised). Fencing remains correct because it relies on generations, not time. Only liveness timing is affected.
8. **Autocommit per function call.** The mailer never wraps more than one function call in a transaction. `mail_record_token` must commit before the send (§2.8.4.1).
9. **Celery redelivery.** With late acknowledgement on the Redis transport, an unacknowledged message is redelivered only after the broker's **visibility timeout**. Crash recovery therefore happens after the visibility timeout or the redispatch interval, whichever comes first. A task that runs longer than the visibility timeout can be delivered a second time while still running. The lease makes that safe. The visibility timeout must exceed the lease duration plus the provider timeout (`OQ-30`).
10. **Network latency.** The database-reported remaining lease time is reduced by the round-trip time before the worker receives it. The send-deadline margin must cover that delay.

**Sufficiency.** With requirements 1–10, the same-transaction rule of §2.8.2 a (see §2.8.4.3) and the guards, every transition in the table except Consume (see the caveats below) is either a single conditional statement on a locked row or begins with one. Every row-local invariant is rechecked by a guard on the version being written. Requirement 3 covers only the validity of the token or invitation record; not every cross-row condition is monotonic. **It does not establish safety for expiry during a lock wait (A5-5, Open), or for a change of tenant status, user status or verified email during invitation acceptance (`OQ-36`, Open).** *Known limitation (A5-5, Open):* a conditional `UPDATE` that waits for a row lock may not evaluate its conditions again if the lock holder changed nothing. A token or invitation that expires during the wait can therefore still pass the check (§2.8.2 f). Requirement 3 does not cover this case, and how to prevent it is not decided here. *Open question (`OQ-36`):* the tenant status, user status or verified email may change between the acceptance checks and the commit. Whether that needs protection is not decided. This is a design argument. The Phase 2 interleaving tests ([TESTING](../TESTING.md) §10) must verify it; the G2 prototype covers it only in part (requirement 3), and this document does not verify it.

#### 2.8.7 Email provider — required capabilities (revision 2.6, clarifies `OQ-08`)

**No provider is selected.** This section defines what a candidate must offer. **Must** items are pass/fail. **Should** items lower the score when absent, and their absence changes the residual risk as stated.

| Capability | Level | Requirement |
|---|---|---|
| **Idempotency keys** | Should | The API accepts a client-supplied key; Nexus uses the event ID. The key is retained for at least the delivery window (`OQ-30`). The same key with the same content returns the original result and message ID **without sending again**. The same key with different content is **rejected**, not sent. Behaviour under concurrent requests with the same key is documented. *If absent:* duplicates after lost acknowledgements are more likely (§5 risk 15); accepted, since each duplicate carries the identical link. |
| **Provider message identifier** | Must | A successful send synchronously returns a stable, unique message ID. The same ID appears in every delivery event for that message. An idempotent retry returns the same ID (Should). Format fits `mail_provider_message_id` (1–255 printable ASCII). |
| **Definitive success signal** | Must | The send API distinguishes "accepted" (2xx with a message ID) from failure. Ambiguous outcomes (timeouts, 5xx after possible acceptance) are documented, because the mailer treats them as failure and retries (§2.8.5.2). |
| **Delivery-event webhooks** | Must | Events for at least: accepted/processed, delivered, deferred, bounced (hard and soft), dropped/rejected, complaint. Each event carries the provider message ID, a **unique event ID**, an event timestamp and the event type. |
| **Webhook signature verification** | Must | Each request is signed over the **raw body plus a timestamp**, using an HMAC with a shared secret or an asymmetric signature. Nexus verifies the signature **before parsing**, with a constant-time comparison, and rejects timestamps outside a short replay window. Signing secrets can be **rotated** with an overlap period. HTTPS only. IP allow-lists or Basic authentication **alone** are not acceptable. |
| **Duplicate and delayed webhooks** | Must (provider supplies event IDs and timestamps); design requirement on Nexus | Nexus de-duplicates by provider event ID (unique constraint), applies events idempotently, tolerates **out-of-order** arrival (status precedence decided by event type and provider timestamp, never by arrival order), and ignores events for unknown or retention-expired message IDs, with a metric. |
| **Provider webhook retries** | Should | The provider retries failed webhook deliveries with backoff for at least 24 hours, and offers replay or an events API for reconciliation. Nexus answers 2xx **only after** durably recording the event, and answers quickly. |
| **Provider delivery retries** | Must (documented) | The provider's own SMTP retry and deferral policy is documented and reported through `deferred` events, so Nexus does not retry what the provider is still retrying |
| **Link handling** | Must | Link rewriting and click tracking can be **disabled per message**, or per stream/category, for token-bearing emails (§2.8.4.1) |
| **Message body retention** | Should | Retention of stored message bodies (which contain token links) can be disabled or limited to a short period. *If absent:* the provider holds valid links until they expire; this is recorded as a provider-side exposure in the evaluation. |
| **Test environment** | Should | A sandbox or test mode that exercises webhooks and idempotency without delivering to real recipients |

**Constraints on the later integration design.** These are not decided here; they bind the design that follows provider selection:

- The webhook endpoint is a REST route, as allowed by [ADR-001](ADR-001-TECHNOLOGY-SELECTION.md) §3.3. It carries no session cookies and is rate-limited.
- Storage and reconciliation of delivery events must **not** give `nexus_app` any access to `outbox_events`. Their role and table design is specified after selection, as an amendment to this ADR.
- Reconciliation compares `mail_provider_message_id` with delivery events (§5 risk 18).

#### 2.8.8 Privileged function ownership and application grants (revision 2.7)

This section **supersedes** the single-owner specification of §2.8.3 (*Function owner `nexus_mail_definer`*) and the matrix in §2.8.6.3. Wherever §2.8.3–§2.8.6 mention `nexus_mail_definer` or "mail owner", read it as **the owner of the function concerned**, as defined below. This section is accepted within the scope in §6, **excluding `auth_consume_token`** (§2.8.8.2 and its entries in §2.8.8.4), which stays **Proposed**; A5-1, A5-2, A5-4 and A5-5 stay **Open**.

##### 2.8.8.1 Split of the mail-function owner — resolves `OQ-32`

**Correction.** §2.3 states that global tables, including `auth_tokens`, have no RLS and are protected by grants. Revision 2.3 nevertheless listed `auth_tokens` RLS policies for the owner role. Those policies would have no effect, so they are withdrawn. On `auth_tokens`, `users` and `tenants`, owner access is governed by **column grants only**. On `outbox_events` (RLS forced) and `invitations` (tenant-owned, RLS forced), role-specific policies **are** required and are listed below.

**Common attributes of every owner role:**

- `NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION NOINHERIT`.
- A member of **no** role. **Not granted to any runtime role.** The only member is `nexus_migrator` (`WITH INHERIT FALSE, SET TRUE, ADMIN FALSE`), needed solely to transfer function ownership.
- Owns **exactly one** function and its return type. Owns no table, schema, sequence or trigger.
- Has no `INSERT`, `DELETE`, `TRUNCATE`, `REFERENCES` or `TRIGGER` on any table.
- Has no `CONNECT` (it cannot log in); `USAGE` on the application schema only. Under `SECURITY DEFINER`, privilege checks use the owner's privileges, while the database connection remains the caller's.

**`nexus_mail_prepare_owner`**: owns `mail_prepare`; executable by `nexus_mailer` only.

| Table | `SELECT` columns | `UPDATE` columns | RLS policy for this role |
|---|---|---|---|
| `outbox_events` | `id`, `event_type`, `created_at`, `dispatched_at`, `dispatch_generation`, `mail_lease_generation`, `mail_lease_until`, `mail_completed_at` | `mail_lease_generation`, `mail_lease_until`, `mail_lease_holder`, `mail_completed_at`, `mail_outcome`, `mail_completed_generation` (completion only when closing an event as `skipped`) | `FOR SELECT` and `FOR UPDATE` where `event_type` is an email purpose |
| `auth_tokens` | `id`, `user_id`, `purpose`, `outbox_event_id`, `key_id`, `expires_at`, `consumed_at`, `superseded_at`. **Not `token_hash`.** | — | n/a (no RLS) |
| `invitations` | `id`, `tenant_id`, `email`, `role`, `invited_by_user_id`, `current_send_event_id`, `token_key_id`, `token_expires_at`, `expires_at`, `accepted_at`, `revoked_at`. **Not `token_hash`.** | — | `FOR SELECT` where `current_send_event_id IS NOT NULL` |
| `users` | `id`, `email`, `display_name` | — | n/a (no RLS) |
| `tenants` | `id`, `name` | — | n/a (no RLS) |

**`nexus_mail_token_owner`**: owns `mail_record_token`; executable by `nexus_mailer` only.

| Table | `SELECT` columns | `UPDATE` columns | RLS policy for this role |
|---|---|---|---|
| `outbox_events` | `id`, `event_type`, `mail_lease_generation`, `mail_lease_until`, `mail_completed_at`, `mail_send_generations` | `mail_send_generations`. This grant also permits the `SELECT … FOR UPDATE` row lock. | `FOR SELECT` and `FOR UPDATE` where `event_type` is an email purpose |
| `auth_tokens` | `id`, `purpose`, `outbox_event_id`, `token_hash`, `key_id`, `expires_at`, `consumed_at`, `superseded_at` | `token_hash` | n/a |
| `invitations` | `id`, `current_send_event_id`, `token_hash`, `token_key_id`, `token_expires_at`, `expires_at`, `accepted_at`, `revoked_at` | `token_hash` | `FOR SELECT` and `FOR UPDATE` where `current_send_event_id IS NOT NULL` |
| `users`, `tenants` | — | — | — |

**`nexus_mail_complete_owner`**: owns `mail_mark_sent`; executable by `nexus_mailer` only.

| Table | `SELECT` columns | `UPDATE` columns | RLS policy for this role |
|---|---|---|---|
| `outbox_events` | `id`, `event_type`, `mail_send_generations`, `mail_completed_at`, `mail_outcome`, `mail_provider_message_id` | `mail_completed_at`, `mail_outcome`, `mail_provider_message_id`, `mail_completed_generation` | `FOR SELECT` and `FOR UPDATE` where `event_type` is an email purpose |
| `auth_tokens` | `outbox_event_id`, `sent_at` | `sent_at` | n/a |
| `invitations`, `users`, `tenants` | — | — | — |

**Change to §2.8.5.2 condition 3.** `mail_mark_sent` no longer reads `token_hash`. "The generation is in `mail_send_generations`" already implies that a hash was recorded under that generation, because only `mail_record_token` appends to it, and only after storing or matching the hash. The completion owner therefore has **no access to token hashes at all**.

**Why one function cannot exercise another function's privileges:**

1. **Separate identities.** Each `SECURITY DEFINER` function runs as its own owner. Owners are not members of one another, so none can `SET ROLE` to another or inherit its privileges (`pg_auth_members` test).
2. **Disjoint write sets.** Lease columns belong to the prepare owner; `mail_send_generations` and `token_hash` to the token owner; the completion columns `mail_provider_message_id` and `auth_tokens.sent_at` to the complete owner. The prepare owner may also write completion columns when it closes an event as `skipped`, and the write-once guard applies to both.
3. **No call graph.** No mail function calls another function, uses dynamic SQL, or calls a user-defined function. `search_path` is fixed and objects are schema-qualified, so an owner's privileges cannot be borrowed through another routine.
4. **The caller cannot choose the identity.** `nexus_mailer` is not a member of any owner role. It holds only `EXECUTE`.
5. **Guards still apply.** Guard triggers test `current_user` against the specific owner where a rule depends on the caller. For example, only `nexus_mail_token_owner` may move `invitations.token_hash` from NULL to a value; any other caller may only clear it.

**`OQ-32`: Resolved (revision 2.7). Three owner roles, as specified above.** The decision is accepted with ADR-005 §2.8, within the scope and exclusions in §6.

##### 2.8.8.2 Application access to token hashes — evaluation

**Today (revision 2.6):** `nexus_app` holds `SELECT` on `auth_tokens.token_hash` and `UPDATE (consumed_at, superseded_at)`, and consumes a token with one conditional `UPDATE … RETURNING` (§2.8.2 f).

**Alternative:** a narrowly scoped function.

```
auth_consume_token(p_purpose text, p_token_hash bytea) RETURNS uuid   -- user_id, or NULL
```

- `SECURITY DEFINER`, owned by a new `NOLOGIN` role `nexus_token_consume_owner`; `EXECUTE` granted to `nexus_app` only.
- One conditional `UPDATE auth_tokens SET consumed_at = clock_timestamp() WHERE token_hash = p_token_hash AND purpose = p_purpose AND consumed_at IS NULL AND superseded_at IS NULL AND expires_at > clock_timestamp() RETURNING user_id`.
- For `password_reset`, in the same call, it supersedes the user's other unconsumed reset tokens.
- It returns **only** `user_id` (or NULL, uniformly, for every failure).
- `p_purpose` is checked against a fixed list.

| Aspect | Direct `SELECT`/`UPDATE` by `nexus_app` | `auth_consume_token` function |
|---|---|---|
| **Application bugs** (missing purpose or expiry filter, or a read-then-write race) | Rules live in application code; a bug in one endpoint can accept a token of the wrong purpose, an expired one, or a reused one | Rules live in one reviewed statement; an endpoint cannot omit them. **Main benefit.** |
| **Compromised `nexus_app`** (arbitrary SQL) | Can read hashes (useless: preimages of 256-bit tokens), mark tokens consumed or superseded (denial of service) | Cannot read hashes; can still consume a token **only if it knows the token**, and can still supersede (it keeps `UPDATE (superseded_at)` for new requests). **However**, `nexus_app` can already write `user_credentials.secret_hash` and `users` directly (§2.8.8.3), so a compromised `nexus_app` can take over accounts without any token. **The function adds no meaningful protection against this threat.** |
| What reaches the database | The hash (the application hashes first) | The same: the application passes `SHA-256(token)`, **never the raw token**, so the token cannot appear in database logs, `pg_stat_statements` or error messages |
| Side effects (verify email, change password, revoke sessions) | In the same application transaction | Unchanged: the function runs **inside the caller's transaction**; the application performs the side effect, then commits. A forgotten side effect leaves a consumed token without effect, so the user requests a new one. Password hashing cannot move into the database. |
| Uniform response and timing | Application responsibility | Uniform NULL; one indexed lookup either way |
| New attack surface | None | A fourth `SECURITY DEFINER` function and owner. It needs the full §2.8.3 controls, catalog tests and a SQL review (adds to R-27). |
| Operations | ORM-native; easy to instrument | Raw SQL call; logic changes require migrations; harder to trace; metrics only around the call |

**Recommendation (Proposed): adopt `auth_consume_token`.** The justification is **correctness**: purpose, expiry, single-use and reset-supersession rules are enforced in one place, independently of application code. It is **not** justified as a defence against a compromised `nexus_app`, which retains stronger capabilities. With the function, `nexus_app`'s grants on `auth_tokens` shrink to:

- `SELECT (id, user_id, purpose, expires_at, consumed_at, superseded_at)`;
- `INSERT (id, user_id, purpose, outbox_event_id, key_id, created_at, expires_at)`;
- `UPDATE (superseded_at)`;
- `DELETE`, guarded.

There is **no access to `token_hash`** and no `UPDATE` of `consumed_at`.

**`nexus_token_consume_owner`:** `SELECT (id, user_id, purpose, token_hash, expires_at, consumed_at, superseded_at)` and `UPDATE (consumed_at, superseded_at)` on `auth_tokens`; nothing else. It has the common owner attributes above.

**Invitations are not changed here.** Acceptance uses the §2.4 lookup function plus a conditional `UPDATE` by `nexus_app` inside the invitation's tenant context, so `nexus_app` can read `invitations.token_hash` within RLS. Applying the same pattern to invitations is possible and is recorded as an open refinement (`OQ-34`).

##### 2.8.8.3 Shared identity tables — review

Legitimate multi-organization behaviour that must keep working:

- one `users` row per person, across many tenants;
- `myTenants` listing every membership (via `member_self_read`);
- a member appearing in each tenant's member list;
- an invitation to an existing user resolving to that user.

| Table | Operation | Needed for | Verdict |
|---|---|---|---|
| `users` | `SELECT (id, email, display_name, avatar_url, status, email_verified_at, last_login_at)` | Sign-in (look up by email before any context), session load, member lists in every tenant the user belongs to, invitation acceptance | **Needed.** Row visibility is **not** restricted: `users` has no RLS, so `nexus_app` can read every user's email. Restricting it is the candidate RLS refinement below. |
| `users` | `INSERT (id, email, display_name, status, created_at)` | Registration | Needed. **Restrict:** a `BEFORE INSERT` guard requires `email_verified_at` and `last_login_at` NULL and `status = 'active'`. |
| `users` | `UPDATE` | Profile (`display_name`, `avatar_url`), verification (`email_verified_at`), sign-in (`last_login_at`) | **Restrict** to `UPDATE (display_name, avatar_url, email_verified_at, last_login_at)`. `email` is **not** updatable until an email-change flow (with re-verification) is designed. `status` is reserved for audited operator access (`OQ-13`, Deferred). Guard: `email_verified_at` write-once. |
| `users` | `DELETE` | Account deletion: not in the MVP; compliance `OQ-11` | **Not granted** |
| `tenants` | `SELECT (id, slug, name, status, plan, settings)` | Tenant resolution, `myTenants`, tenant settings | Needed; row visibility unrestricted (candidate RLS below) |
| `tenants` | `INSERT (id, slug, name, status, settings, created_at, updated_at)` | Tenant creation | Needed; guard: `status = 'active'`, `plan` NULL |
| `tenants` | `UPDATE` | Tenant settings by tenant admins | **Restrict** to `UPDATE (name, settings, updated_at)`. `slug` is immutable after creation (slugs appear in URLs, `OQ-03`); `status` and `plan` are operator- and billing-only (Deferred). |
| `tenants` | `DELETE` | Tenant purge is a maintenance operation | **Not granted** |
| `user_credentials` | `SELECT (id, user_id, kind, secret_hash, last_used_at)` | Password verification at sign-in. Argon2id runs in the application, so the hash must be read. | Needed; the SSO columns are not granted until SSO exists (Deferred) |
| `user_credentials` | `INSERT (id, user_id, kind, secret_hash, created_at)` | Registration | Needed; guard: `kind = 'password'` in the MVP |
| `user_credentials` | `UPDATE` | Password change and reset; `last_used_at` | **Restrict** to `UPDATE (secret_hash, last_used_at)`; `user_id`, `kind`, `identity_provider_id`, `subject` immutable (guard) |
| `user_credentials` | `DELETE` | Removing a method (SSO or MFA): Deferred | **Not granted** |
| `sessions` | `SELECT`, `INSERT`, `UPDATE`, `DELETE` | Sign-in, per-request lookup, revocation, cleanup of expired sessions | Needed. **Restrict** `UPDATE` to `last_seen_at`, `idle_expires_at` (sliding idle timeout) and `revoked_at` (write-once). `user_id`, `token_hash`, `absolute_expires_at`, `auth_methods` and `auth_tenant_id` are immutable (guard). `DELETE` only of expired or revoked rows (guard). |
| `tenant_memberships` | `SELECT`, `INSERT`, `UPDATE` under tenant RLS, plus the `member_self_read` `SELECT` policy | Membership administration; `myTenants` | Needed. `DELETE` **not granted**: removal is a status change, so the history remains (consistent with "deactivated membership is refused"). |

**Candidate further restriction (recommended, Open, `OQ-33`): RLS on `users` and `tenants`.**

- `users`: visible if the row is the current user (`app.user_id`), or a member of the current tenant (`app.tenant_id`).
- `tenants`: visible if it is the current tenant, or one of the current user's memberships.
- Sign-in by email and registration uniqueness would then need a narrow `SECURITY DEFINER` lookup (`auth_find_user_for_login(email)` returning `id`, `status`).

This protects against **accidental** cross-tenant disclosure of user emails (for example, a resolver that loads a user by ID without a membership check), consistent with L5. Like all RLS here, it does **not** protect against arbitrary SQL as `nexus_app` (§2.3.1). It touches sign-in and tenant resolution, so it needs evidence from a prototype before adoption. The G2 prototype is complete (G2 passed 2026-12-19), but its optional experiment for this question (E1) was not run, so that evidence is still missing. `OQ-33` stays **Open**.

**Dominant residual risk (unchanged by any of the above).** `nexus_app` must be able to write `user_credentials.secret_hash`, because password change and reset hash in the application. Arbitrary SQL as `nexus_app` can therefore take over any account in any tenant. This is inherent to application-side password hashing and is covered by R-24. Primary controls remain: injection prevention, credential protection, least privilege elsewhere, audit of credential changes, and session revocation on password change.

##### 2.8.8.4 Final role-versus-operation matrix (revision 2.7, Proposed)

Every privilege not listed is **not granted**. Abbreviations:

- **S I U D** = `SELECT` / `INSERT` / `UPDATE` / `DELETE`; a parenthesised list means **column-level**.
- **RLS** = tenant or role-specific policies also apply.
- **G** = a guard trigger also applies.

**Roles and attributes**

| Role | LOGIN | SUPERUSER | BYPASSRLS | CREATEDB / CREATEROLE / REPLICATION | INHERIT | Member of | Members |
|---|---|---|---|---|---|---|---|
| `nexus_app` | yes | no | no | no / no / no | — | none | none |
| `nexus_outbox_relay` | yes | no | no | no / no / no | — | none | none |
| `nexus_mailer` | yes | no | no | no / no / no | — | none | none |
| `nexus_migrator` | yes (deployment pipeline only) | no | no | no / no / no | yes | the five `NOLOGIN` owner roles, each `INHERIT FALSE, SET TRUE, ADMIN FALSE` | none |
| `nexus_invitation_lookup` | no | no | no | no / no / no | no | none | `nexus_migrator` (as above) |
| `nexus_mail_prepare_owner` | no | no | no | no / no / no | no | none | `nexus_migrator` |
| `nexus_mail_token_owner` | no | no | no | no / no / no | no | none | `nexus_migrator` |
| `nexus_mail_complete_owner` | no | no | no | no / no / no | no | none | `nexus_migrator` |
| `nexus_token_consume_owner` *(Proposed with §2.8.8.2)* | no | no | no | no / no / no | no | none | `nexus_migrator` |

No role above is a member of any predefined role (`pg_*`). No role holds `SET` on `session_replication_role` or any other superuser-only parameter. Roles are created by the cluster administrator, outside the application runtime.

**Ownership**

| Object | Owner |
|---|---|
| Application schema; every table listed below; every guard trigger and guard trigger function | `nexus_migrator` |
| The invitation lookup function (§2.4) | `nexus_invitation_lookup` |
| `mail_prepare` | `nexus_mail_prepare_owner` |
| `mail_record_token` | `nexus_mail_token_owner` |
| `mail_mark_sent` | `nexus_mail_complete_owner` |
| `auth_consume_token` *(Proposed)* | `nexus_token_consume_owner` |
| Sequences | None exist: IDs are application-generated UUIDs ([ADR-006](ADR-006-PRIMARY-KEYS.md)) |

**Database, schema and function privileges**

| Privilege | `nexus_app` | `nexus_outbox_relay` | `nexus_mailer` | `nexus_migrator` | Owner roles | `PUBLIC` |
|---|---|---|---|---|---|---|
| `CONNECT` on the database | ✓ | ✓ | ✓ | ✓ | — | **revoked** |
| `TEMPORARY` on the database | — | — | — | — | — | **revoked** |
| `CREATE` on the database | — | — | — | — | — | — |
| `USAGE` on the application schema | ✓ | ✓ | ✓ | owner | ✓ | **revoked** |
| `CREATE` on any schema | — | — | — | owner of the application schema | — | **revoked** (incl. `public`) |
| `EXECUTE` on the invitation lookup function | ✓ | — | — | — | (owner) | **revoked** |
| `EXECUTE` on `auth_consume_token` *(Proposed)* | ✓ | — | — | — | (owner) | **revoked** |
| `EXECUTE` on `mail_prepare`, `mail_record_token`, `mail_mark_sent` | — | — | ✓ | — | (owner of its own function only) | **revoked** |
| `EXECUTE` on guard trigger functions | — | — | — | owner | — | **revoked** |
| Default privileges (`ALTER DEFAULT PRIVILEGES` for `nexus_migrator`) | — | — | — | — | — | `EXECUTE` on new functions **revoked** |

**Table privileges**

`TRUNCATE`, `REFERENCES` and `TRIGGER` are held by **no role** on **any** table except through ownership (`nexus_migrator`). Rows show S I U D; "—" means none.

| Table | `nexus_app` | `nexus_outbox_relay` | `nexus_mailer` | `nexus_mail_prepare_owner` | `nexus_mail_token_owner` | `nexus_mail_complete_owner` | `nexus_invitation_lookup` | `nexus_token_consume_owner` |
|---|---|---|---|---|---|---|---|---|
| `tenants` | S (`id`, `slug`, `name`, `status`, `plan`, `settings`); I (`id`, `slug`, `name`, `status`, `settings`, `created_at`, `updated_at`), G; U (`name`, `settings`, `updated_at`) | — | — | S (`id`, `name`) | — | — | — | — |
| `users` | S (`id`, `email`, `display_name`, `avatar_url`, `status`, `email_verified_at`, `last_login_at`); I (`id`, `email`, `display_name`, `status`, `created_at`), G; U (`display_name`, `avatar_url`, `email_verified_at`, `last_login_at`), G | — | — | S (`id`, `email`, `display_name`) | — | — | — | — |
| `user_credentials` | S (`id`, `user_id`, `kind`, `secret_hash`, `last_used_at`); I (`id`, `user_id`, `kind`, `secret_hash`, `created_at`), G; U (`secret_hash`, `last_used_at`), G | — | — | — | — | — | — | — |
| `sessions` | S (all columns); I (all columns except `revoked_at`), G; U (`last_seen_at`, `idle_expires_at`, `revoked_at`), G; D (expired or revoked rows only), G | — | — | — | — | — | — | — |
| `auth_tokens` | S (`id`, `user_id`, `purpose`, `expires_at`, `consumed_at`, `superseded_at`); I (`id`, `user_id`, `purpose`, `outbox_event_id`, `key_id`, `created_at`, `expires_at`), G; U (`superseded_at`), G; D, G *(with §2.8.8.2)* | — | — | S (§2.8.8.1) | S, U (`token_hash`), G | S, U (`sent_at`), G | — | S, U (`consumed_at`, `superseded_at`), G |
| `outbox_events` | I, RLS, G | S (all except `payload`); U (`dispatched_at`, `dispatch_generation`, `attempts`, `last_error`), G; D, G | — | S, U (§2.8.8.1), RLS, G | S, U (`mail_send_generations`), RLS, G | S, U (§2.8.8.1), RLS, G | — | — |
| `tenant_memberships` | S I U, RLS (+ `member_self_read` S) | — | — | — | — | — | — | — |
| `invitations` | S I U, RLS, G (`token_hash` only to NULL) | — | — | S (§2.8.8.1), RLS | S, U (`token_hash`), RLS, G | — | S (minimal columns), RLS role policy | — |
| `audit_events`, `task_activity` | S I, RLS | — | — | — | — | — | — | — |
| `projects`, `project_members`, `workflow_statuses`, `tasks`, `labels`, `task_labels`, `comments`, `task_watchers`, `notifications` | S I U D, RLS | — | — | — | — | — | — | — |

The business-table row (last line) is **provisional**. Column-level and `DELETE` grants for those tables are confirmed table by table when their migrations are written, and the generated privilege test (§5.5) makes any deviation fail. No tenant-owned table grants `DELETE` without a stated reason in its migration.

## 3. Alternatives Considered (summary)

| Topic | Alternative | Why not proposed |
|---|---|---|
| Tenant context | Set once when the request context is built | Fails after any additional transaction in the same request (§1) |
| Tenant context | Session-level `SET` with reset on pool return | One missed reset leaks context between tenants |
| Isolation | ORM filter only, no RLS | Raw SQL and bulk paths are unprotected (T10) |
| Migrations | Migrator with `BYPASSRLS` by default | Broader than needed. Per-tenant loops keep the migrator restricted (§2.1.1). |
| Invitations | Global token table | Duplicates invitation data outside its tenant (§2.4) |
| Concurrency | A lock around `execute()` | Not safe (§2.5.2) |
| Events | Enqueue after commit only | Can lose events (§2.8) |

## 4. Consequences

**Advantages.** The database refuses cross-tenant access when application code **accidentally** omits a tenant filter (not when an attacker can run arbitrary SQL as the application role, §2.3.1). Context cannot leak between pooled connections. Transaction outcomes are well defined. Workers are fork-safe. Events are not lost, and only the relay role can read them. Email retries never create inconsistent tokens.

**Disadvantages.** One extra statement per transaction. Hand-written policies, roles and one `SECURITY DEFINER` function that need careful review. A prototype is required before Phase 3. Part of the Celery foundation moves earlier, into Phase 2. A separate relay process and credentials. A token-derivation key to protect and rotate.

## 5. Unresolved Technical Risks

| # | Risk | Status / gate |
|---|---|---|
| 1 | No AsyncSession concurrency strategy has been proven yet | **Open.** Gate: the §2.5.4 prototype, before Phase 3. |
| 2 | Running `set_config` inside `after_begin` through the AsyncSession greenlet bridge behaves as expected in every code path (including after a commit and a reconnect from `pool_pre_ping`) | **Open.** Gate: Phase 2 prototype and pool-reuse tests. |
| 3 | No transaction-owner mechanism is yet proven to follow the §2.7 lifecycle (execute → serialize in memory → commit/rollback → send) in every Strawberry execution path, including serialization errors. A schema extension is not assumed to do so. | **Open.** Gate: §2.5.4 prototype (G3). |
| 4 | RLS policy cost on large tables | **Open.** Gate: `EXPLAIN` checks in Phase 2 and load tests in Phase 7. |
| 5 | Per-tenant data migrations become slow with many tenants | **Open.** Revisit at the first large data migration (§2.1.1). |
| 6 | A future pooler or managed-database proxy changes connection semantics | **Deferred.** ADR amendment and re-test required before adoption. |
| 7 | The outbox relay becomes a bottleneck or single point of delay | Monitored from Phase 7. `LISTEN/NOTIFY` is **Deferred**. |
| 8 | `SECURITY DEFINER` function misconfiguration | Mitigated by §2.4 controls and the security tests in [TESTING](../TESTING.md) §6 |
| 9 *(2.1)* | Arbitrary SQL execution as `nexus_app` (injection, process compromise, leaked credentials) can set any tenant context. RLS does not prevent this. | **Accepted limitation** (§2.3.1). Mitigated by parameterized SQL only, least-privilege grants and credential protection. Stronger designs remain options. |
| 10 *(2.1)* | A separate relay process adds an operational component and credentials | **Open.** Process shape chosen in Phase 2. Fallback in §2.8.1. |
| 11 *(2.1, revised 2.2)* | Compromise of a token-derivation key lets an attacker derive still-deliverable email tokens | Keys held only by the email-delivery worker; per-key retirement and compromise procedure; short token lifetimes (§2.8.2 g). Key storage depends on `OQ-09`. |
| 13 *(2.2)* | The mail functions are a second `SECURITY DEFINER` surface; a mistake could expose more than delivery data | Same controls as §2.4; per-purpose allow-list of returned fields; security review; tests that `nexus_mailer` has no table privileges ([TESTING](../TESTING.md) §5.5) |
| 14 *(2.2, resolved 2.3)* | Running the relay and the email-delivery worker as separate processes adds operational components | **Accepted trade-off**: two processes agreed in revision 2.3 (`OQ-28` resolved) for key and data isolation. |
| 15 *(2.2)* | An email provider without idempotency keys makes duplicates after lost acknowledgements more likely | Accepted: duplicates carry the identical link. Provider capability considered in `OQ-08`. |
| 16 *(2.4)* | Fencing cannot stop a paused stale worker from completing an external send | Accepted: at most a duplicate with the identical link; worker send-deadline rule; provider idempotency key (§2.8.4.4) |
| 17 *(2.4)* | The redispatch interval is set too short and invalidates healthy queued messages, delaying delivery | Interval above normal queue latency (`OQ-30`); monitoring of `skip` rates for wrong-generation messages |
| 18 *(2.5)* | A compromised or faulty mailer reports a provider success that did not happen, suppressing one email | Only send-authorized generations can report (§2.8.5.2); report only on definitive provider success; recommended reconciliation with provider delivery events (`OQ-08`). Not wider than the mailer's existing power to not send. |
| 19 *(2.5)* | The database cannot verify that the stored hash matches the token in the sent email | Trust boundary made explicit; mailer self-check on the rendered body; HMAC test vectors (§2.8.5.3) |
| 20 *(2.5)* | Running mail functions at a stricter isolation level, or implementing the redispatch as an unlocked update, would break the atomicity argument | Requirements in §2.8.5.4; connection-level test; interleaving tests ([TESTING](../TESTING.md) §10) |
| 21 *(2.5)* | Guard triggers add per-update cost and must be maintained with schema changes | Small, row-local checks; catalog test that the triggers exist and are enabled |
| 22 *(2.6)* | A role granted `SET` on `session_replication_role`, or membership in `nexus_migrator` or a predefined role, would bypass the guards or the grants | `ENABLE ALWAYS` triggers; catalog tests on `pg_parameter_acl`, `pg_auth_members`, `pg_roles` (§2.8.6.2) |
| 23 *(2.6)* | A future `SECURITY DEFINER` function, or a migration that disables a guard, weakens the boundary | Allow-list catalog test for `prosecdef`; guard changes visible in migration diffs and security-reviewed |
| 24 *(2.6)* | The concurrency requirements (§2.8.6.4) are design-level; a misconfigured connection, timeout or broker setting could break them | Connection-setting tests, interleaving tests, G2 prototype |
| 25 *(2.6)* | No provider may satisfy every Must capability (§2.8.7) | Provider evaluation under `OQ-08`; a shortfall requires an amendment stating the residual risk |
| 26 *(2.7)* | Five `NOLOGIN` owner roles and four `SECURITY DEFINER` functions (five with `auth_consume_token`) raise review and maintenance cost | Per-function owners make each review local; generated catalog tests (§5.5 of [TESTING](../TESTING.md)) |
| 27 *(2.7)* | `nexus_app` can read every user's email and every tenant's name (no RLS on `users`/`tenants`) | Accidental disclosure risk; candidate RLS refinement `OQ-33` |
| 28 *(2.7)* | Arbitrary SQL as `nexus_app` can rewrite `user_credentials.secret_hash` and take over any account | Inherent to application-side password hashing; R-24; primary controls (§2.8.8.3) |
| 12 *(2.1)* | Duplicate emails are still possible in the crash window after provider acceptance | Accepted. The duplicate carries the identical valid link; a provider idempotency key reduces it where available (`OQ-08`). |

## 6. Acceptance record

*Formal decision of the project owner, 2026-12-22; scope clarified by the project owner, 2026-12-24 (point 5).*

1. **Accepted:** §2.1–§2.4 and §2.6–§2.8, based on the G2 database security prototype, its independent SQL security review and its results (prototype EVIDENCE §11, §14, §15). **Excluded:** `auth_consume_token` (§2.8.8.2, and its entries in §2.1, §2.8.2 and §2.8.8.4), which stays **Proposed** (point 5).
2. **Not accepted, stays Open:** §2.5 (AsyncSession concurrency strategy; `OQ-22`, gate G3) and the §2.7 transaction-owner mechanism (proven by the §2.5.4 prototype, item 7).
3. **A5-1 to A5-5 stay Open:** the roadmap ([DEVELOPMENT_ROADMAP](../DEVELOPMENT_ROADMAP.md) §1.1) asked for the open points A5-1 to A5-5 (prototype EVIDENCE §14.5) to be settled before this decision. They were not settled then and are still Open. On 2026-12-24 the project owner accepted the scope in point 1 with these points open (point 5). They are carried forward as required amendments to this ADR, each made before Phase 2 implements the mechanism it affects. They do not reopen the accepted decisions. *Update, 2026-12-24: A5-3 is now **Closed** (point 7); A5-1, A5-2, A5-4 and A5-5 are still Open.*
4. This decision does not pass gate G1, does not authorize Phase 1 or Phase 2, and does not change any other ADR or gate. *(G1 was passed by a separate decision of the same date.)*
5. **Clarification by the project owner, 2026-12-24.** *This is a decision of 2026-12-24, not of 2026-12-22.* The statement of 2026-12-22 was "first of all i accept the adr-005" (Claude Code session `5c1f0d09`); it named no sections. The project owner now states the scope: §2.1–§2.4 and §2.6–§2.8 are accepted, **excluding** `auth_consume_token` and the open §2.7 mechanism. §2.5 and A5-1 to A5-5 remain **Open**. `auth_consume_token` remains **Proposed**, because the acceptance did not explicitly include it. An earlier uncommitted draft of this section recorded its inclusion, and a deviation for A5-1 to A5-5, as decisions of 2026-12-22; both were wrong and are corrected here.
6. **Project-owner decisions on invitations, 2026-12-24. A5-3 and A5-4 stay Open.** These decisions are recorded in the sections named; recording them does not close either point, authorize Phase 2 or prove the rules. *Update, later the same day: A5-3 is now **Closed** (point 7).*
   - *A5-3:* equal expiry times for every send, and `expires_at` changed only by a new send (§2.8.2 a, §2.8.5.5); both times checked at acceptance with `clock_timestamp()` (§2.8.2 f); `token_hash` cleared on acceptance and revocation (§2.8.2 e); lowercase, case-insensitive email, an `active` tenant, an enabled user and a matching verified email (§2.4); no change to the lookup (§2.4).
   - *A5-4, `invitations` only:* `id` immutable; `accepted_at` and `revoked_at` write-once; a change of any send field also changes `current_send_event_id` and leaves `token_hash` NULL; send fields all set or all NULL, on `INSERT` and `UPDATE` (§2.8.5.5, §2.8.6.2). The rest of A5-4 is not covered here.
   - *Carried forward:* consumption of a disabled user's verification or reset token (§2.8.2 f).
7. **A5-3 Closed.** *Formal decision of the project owner, 2026-12-24.* The owner decisions for A5-3 are complete and documented (point 6). **Closed does not mean implemented or tested:** Phase 2 tests must still prove the rules, and acceptance is not implemented before A5-5 is settled (§2.8.2 f). A5-1, A5-2, A5-4 and A5-5 and `OQ-36` stay **Open**, `auth_consume_token` stays **Proposed**, and Phase 2 is not authorized.
