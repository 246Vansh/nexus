# Nexus — Tenant Isolation

| | |
|---|---|
| **Status** | **Approved as the Phase 1 baseline** by the project owner, 2026-12-24, as of commit `22452b7`. Items marked Open, Proposed or Deferred keep that status. Phase 1 is not authorized by this approval |
| **Last updated** | 2026-12-28 (result of the G2 prototype for the `after_begin` hook, §5); before that 2026-12-24 (project-owner decisions for A5-4: role of `member_self_read`, §5.2, and the `nexus_meta` exemption, §9; ADR-005 §6, point 8); 2026-12-12 (revision 2.2 — see [REVISION_SUMMARY](REVISION_SUMMARY.md)) |
| **Related** | [ADR-004](decisions/ADR-004-TENANT-RESOLUTION.md), [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md), [SECURITY](SECURITY.md), [DATABASE_DESIGN](DATABASE_DESIGN.md), [SYSTEM_ARCHITECTURE](SYSTEM_ARCHITECTURE.md) §6–§9, [GRAPHQL_ARCHITECTURE](GRAPHQL_ARCHITECTURE.md), [TESTING](TESTING.md) |

> **Isolation guarantee (NFR-01):** a user acting within tenant A can never read, infer, modify or delete tenant B's data, through any channel: API, background jobs, caches, files, search, logs, exports, notifications or error messages.

Nexus uses **shared database, shared schema** tenancy (ADR-001 §3.2). All tenants' rows sit side by side in the same tables, so isolation is entirely a software property. This makes cross-tenant leakage the system's most serious risk (`R-01`). The design therefore uses **defense in depth**: several independent layers, each of which would prevent a leak on its own if the others failed.

---

## 1. Threat Model

| # | Threat | Example |
|---|---|---|
| T1 | **Missing tenant filter** | A developer writes `select(Task).where(Task.id == id)` without `tenant_id` |
| T2 | **ID substitution (IDOR)** | A user of tenant B sends tenant A's task ID in `updateTask` |
| T3 | **Cross-tenant reference** | Assigning a task to a user from another tenant, or linking a label from another tenant |
| T4 | **Forged tenant claim** | A client sends `X-Nexus-Tenant: acme` while not a member of `acme` |
| T5 | **Context bleed** | Tenant context left over from a previous request on a reused connection or worker thread |
| T6 | **Background job confusion** | A job runs without tenant context, or with the wrong one |
| T7 | **Shared cache poisoning** | Cache key `project:123` is shared across tenants; a DataLoader is cached globally |
| T8 | **Side channels** | Error messages, timing differences or uniqueness errors reveal that another tenant's data exists |
| T9 | **Privileged bypass misuse** | Operator or support tooling reads tenant data without authorization or an audit record |
| T10 | **Raw SQL / bulk operations** | Raw SQL that skips the ORM hooks |
| T11 *(new)* | **Identity linking across tenants** | Tenant A's future SSO identity provider asserts the email of a user who belongs only to tenant B |
| T12 *(new)* | **Stale or missing context in a later transaction** | A request commits, starts a second transaction on another pooled connection, and runs without `app.tenant_id` (or with `''`) |
| T13 *(new)* | **Shared-session concurrency** | Two concurrent resolvers interleave work on one `AsyncSession`, so one flush writes the other's pending changes |

## 2. Defense-in-Depth Layers

```mermaid
flowchart TB
    L1["L1 · Tenant resolution & membership verification<br/>(request boundary)"]
    L2["L2 · Service-layer authorization<br/>(every use case)"]
    L3["L3 · ORM automatic tenant filter<br/>(SQLAlchemy session hook)"]
    L4["L4 · Composite foreign keys<br/>(DB integrity)"]
    L5["L5 · PostgreSQL Row-Level Security<br/>(DB enforcement — Agreed (review), ADR-005)"]
    L6["L6 · Automated isolation tests<br/>(CI gate)"]
    L1 --> L2 --> L3 --> L4 --> L5
    L6 -.verifies.-> L1 & L2 & L3 & L4 & L5
```

| Layer | Stops threats | Weakness covered by |
|---|---|---|
| L1 Resolution | T4, T11 (SSO sessions bound to their tenant, [ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md) §2.8) | — |
| L2 Authorization | T2, T9 | L3, L5 if a check is forgotten |
| L3 ORM filter | T1, T2 | L5 for raw SQL (T10) |
| L4 Composite FKs | T3 | — (enforced by the database) |
| L5 RLS | T1, T2, T5, T10, T12 (context set on every transaction, `NULLIF`-safe) — **accidental** omissions only | Not a defence against arbitrary SQL executed as `nexus_app`, which can set any tenant context ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.3.1). Covered by parameterized SQL only, least-privilege grants and credential protection. |
| L6 Tests | All of the above | — |

T13 is not covered by a layer above. It is a correctness rule on how the database session is used ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.5, strategy **Open** until prototyped).

---

## 3. Layer 1 — Tenant Resolution (request boundary)

Details are in [ADR-004](decisions/ADR-004-TENANT-RESOLUTION.md) and [SYSTEM_ARCHITECTURE](SYSTEM_ARCHITECTURE.md) §6. The security-relevant rules:

1. The tenant identifier from the client is **untrusted**. The only accepted claim is `X-Nexus-Tenant: <tenant UUID>`; slugs are never accepted by the API (Agreed (review)).
2. A `TenantContext` is created **only** after an `active` membership in an `active` tenant has been confirmed.
3. `TenantContext` is **immutable** and lives for exactly one request or job, stored in a `contextvars.ContextVar` and on the DB session. It is never stored in module-level globals.
4. An unknown tenant, a suspended tenant and a tenant the user does not belong to all produce **the same response**, so the existence of a tenant is not revealed (T8).
5. Membership and role are **verified on every request with no cache** (Agreed (review)). A deactivated membership, a lowered role or a suspended tenant therefore takes effect on the next request. Sessions are not tenant-bound, so they do not need to be invalidated for this. *(Revision 2: replaces "affected sessions are invalidated or cached roles refreshed".)*

## 4. Layer 2 — Service-Layer Authorization

- Every service method takes an `Actor` (user plus `TenantContext`) as its first argument. There is no tenant-scoped service method without one.
- Resources are loaded **through the tenant-scoped session**. A resource from another tenant is therefore simply *not found*, so it is never necessary to check `resource.tenant_id == ctx.tenant_id` after loading. That kind of after-the-fact check is a known source of bugs.
- Entities in a write (for example the task's `status_id`, `assignee`, `label_ids`) are each validated as belonging to the current tenant **and** to the correct parent (the same project).

## 5. Layer 3 and Layer 5 — Database Enforcement

### 5.1 L3: SQLAlchemy automatic filter

- Tenant-owned models inherit from a `TenantScoped` mixin (`tenant_id` column + marker).
- A `do_orm_execute` session event applies `with_loader_criteria(TenantScoped, lambda cls: cls.tenant_id == current_tenant_id, include_aliases=True)` to every ORM `SELECT`, including relationship loads.
- On insert, a `before_flush` hook **sets** `tenant_id` from the context when it is missing and **raises** when it is set to a different tenant.
- If a tenant-scoped model is queried with **no** tenant context, the hook raises an error. It does not return unfiltered rows: the layer fails closed.
- **Known gaps:** Core `text()` and raw SQL, and some bulk `UPDATE`/`DELETE` paths. *Rule:* raw SQL on tenant tables is not allowed outside reviewed repository functions that include `tenant_id` explicitly. L5 covers these gaps.
- **One reviewed exception:** the `myTenants` repository function reads `tenant_memberships` without the ORM tenant filter, relying on the `member_self_read` RLS policy (§5.2). No other code may opt out of the filter without a reviewed change to this document.

### 5.2 L5: PostgreSQL Row-Level Security — Agreed (review), recorded in [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) (Accepted, §6 scope)

**Adopt RLS.** It is a native PostgreSQL feature, not a new technology, and it makes the database refuse cross-tenant access when application code **accidentally** omits a tenant filter. Because the tenant context is a custom setting chosen by the application, RLS is **defence in depth, not a standalone defence** against arbitrary SQL executed as the trusted application role ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.3.1, revision 2.1). ADR-005 is authoritative; this is a summary.

| Element | Design |
|---|---|
| Policy | `USING` and `WITH CHECK` `tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid` on every tenant-owned table, with `ENABLE` and `FORCE ROW LEVEL SECURITY` |
| Why `NULLIF` | A transaction-local setting reads back as `''` (not NULL) in later transactions on the same connection. Without `NULLIF`, `''::uuid` raises an error. With it, "unset" behaves the same on every connection: no rows visible or writable. |
| Setting the variables | `set_config('app.tenant_id', …, true)` and `set_config('app.user_id', …, true)` run by a SQLAlchemy **`after_begin` hook on every transaction**, from values on the session. Never plain `SET` or `set_config(..., false)`. |
| Tenant-less reads | `tenant_memberships` has an extra **SELECT-only** policy `member_self_read`, which applies only to `nexus_app` (`FOR SELECT TO nexus_app`): `user_id = NULLIF(current_setting('app.user_id', true), '')::uuid`. It lets `myTenants` list the caller's own memberships, and nothing else. |
| Invitation acceptance | One `SECURITY DEFINER` lookup function, owned by a `NOLOGIN` role, exact token-hash match, pinned `search_path`, minimal result columns, `EXECUTE` granted only to `nexus_app` ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.4) |
| Roles | `nexus_app`: owns nothing, `NOSUPERUSER`, `NOBYPASSRLS`. `nexus_migrator`: owns the schema, `NOBYPASSRLS`, used only by the migration pipeline; data migrations run tenant by tenant. `nexus_invitation_lookup`: `NOLOGIN`. `nexus_platform_admin`: **Deferred** (`OQ-13`, §8). |
| Global tables | `tenants`, `users`, `user_credentials`, `sessions`, `outbox_events`: no tenant policy. Access is restricted by grants and by the service layer. |

**Risks and how they are handled (`R-07`, `R-19`, `R-22`):**

- *Variable leaking between requests on pooled connections.* Prevented by transaction-local settings applied on every transaction. Pool-reuse tests ([TESTING](TESTING.md) §5.3) prove it with a single-connection pool, including commit-then-continue and reconnect cases.
- *Context missing in a later transaction (T12).* Covered by the `after_begin` hook. The G2 prototype confirmed that the hook works through the `AsyncSession` greenlet bridge, for one session at a time (G2 passed 2026-12-19). The Phase 2 code does not exist yet and must prove it again, also for a synchronous worker session (P2-11). Concurrent resolvers stay **Open** (`OQ-22`, G3).
- *Migrations.* `FORCE ROW LEVEL SECURITY` applies to the owner, so data migrations set `app.tenant_id` per tenant. A `BYPASSRLS` data-migration role is **Open** and needs an ADR-005 amendment.
- *External poolers.* None is in the stack. If PgBouncer is added later, it must use **transaction** pooling, and the design and tests must be re-validated.
- *Performance.* The policy predicate is `tenant_id = constant`, which uses the tenant-leading indexes. It will be verified with `EXPLAIN` during Phase 2.
- *Developer experience.* Ad-hoc SQL sessions see nothing until `app.tenant_id` is set. This is intentional and will be documented in developer onboarding.

### 5.3 L4: Composite foreign keys

Covered in [DATABASE_DESIGN](DATABASE_DESIGN.md) §1 and §3. `(tenant_id, x_id) → x(tenant_id, id)` makes a cross-tenant reference **impossible to store**, whatever the application code does.

## 6. API-Level Rules

- Any ID from the client, including Relay global IDs, is looked up **only** through tenant-scoped queries.
- Cross-tenant IDs produce `NOT_FOUND`, never `FORBIDDEN`.
- Uniqueness errors are reported in tenant-local terms ("a project with this key already exists in your organization"). Uniqueness constraints on tenant data always include `tenant_id`, so they cannot reveal another tenant's data.
- List endpoints never accept a `tenantId` argument. The tenant always comes from the context.

## 7. Non-Database Channels (mitigates `R-02`)

| Channel | Rule |
|---|---|
| **Celery jobs** | `tenant_id` is an explicit, required argument. A `TenantTask` base class verifies that the tenant is active, sets `TenantContext` on the task's own `Session` and owns its transaction; the `after_begin` hook sets `app.tenant_id`. Platform-wide jobs use a separate `PlatformTask` base class and must not touch tenant tables except through an audited, explicitly scoped tenant-by-tenant loop. The worker engine is created after fork ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.6). |
| **Outbox** | `outbox_events` is a global table. `nexus_app` may only **insert** events for its current tenant context; only the dedicated `nexus_outbox_relay` role can read, update or delete them. Payloads contain **identifiers only** — no tenant business content, no tokens. Consumers reload data under the tenant's context ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8, §2.8.1). |
| **Redis cache** | Every tenant data key is `t:{tenant_id}:…`, built by a single key-builder helper. Raw key strings are not allowed. Tenant purge deletes `t:{tenant_id}:*` with `SCAN`. Sessions are **not** in Redis ([ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md)). |
| **DataLoaders** | Per request only, **and visibility-aware**: batch functions use the same visibility-filtered repository queries as top-level queries ([GRAPHQL_ARCHITECTURE](GRAPHQL_ARCHITECTURE.md) §8). The tenant filter alone is not authorization. |
| **Rate limits** | Keyed by tenant and user; this also contains noisy neighbours |
| **Object storage** (`OQ-07`) | Pattern Agreed (review), details **Deferred** ([ADR-008](decisions/ADR-008-OBJECT-STORAGE.md)). Keys `tenants/{tenant_id}/attachments/{attachment_id}`, generated by the server. The browser uploads and downloads directly using short-lived signed URLs, issued by GraphQL only after authorization. Buckets are private. The tenant prefix organizes data; **authorization before signing is the security boundary**. |
| **Email and notifications** | Recipients come from the tenant's own memberships. Templates render only data from the job's tenant. *Revision 2.2:* token-bearing emails are sent by the email-delivery worker (`nexus_mailer`), which has no table access and receives, per pending event, only the recipient and a per-purpose allow-list of template values through `SECURITY DEFINER` functions ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.3). Notification emails: design **Open** (`OQ-29`). |
| **Search** | PostgreSQL full-text search runs through the same scoped session. A future external search index would need a per-tenant filter enforced on the server side. |
| **Logs and traces** | They include `tenant_id` for diagnosis, but never another tenant's data. Log access is restricted to operators. |
| **Exports** | Generated by a `TenantTask` and stored under the tenant prefix. The download link is authorized again when it is used. |
| **Real-time** (`OQ-06`) | Pub/sub channels are named by tenant, and subscriptions are authorized when they start. |

## 8. Privileged Cross-Tenant Access (`OQ-13`)

Some operations legitimately span tenants: support investigations, platform analytics, tenant deletion.

### 8.1 Approved policy for Phase 2 and the MVP (`OQ-13` Answered, project owner, 2026-12-19)

1. Platform operators have **no** access to tenant data in Phase 2 or the MVP. There is no "god mode" in the application.
2. There is no operator write access, and no exceptional-access or second-approval workflow.
3. `nexus_platform_admin` stays **Deferred**. It is not created.
4. Any future operator access needs a **separate**, documented, security-reviewed approval by the project owner before any role, path or workflow for it is built.

### 8.2 Possible future controls (not approved)

These controls are kept for reference only. They are **not** approved, and they apply only if a future approval under §8.1 item 4 adopts them:

1. Operator access goes through a **separate** admin path and DB role (`nexus_platform_admin`).
2. Every operator access to tenant data needs a reason, is limited in time, and writes an `audit_events` row in the **target tenant** (`actor_type = platform_operator`).
3. Read-only by default. Write access needs a second approval (policy to be defined in that future approval).
4. Aggregate analytics use only non-sensitive metrics, or a separately approved data pipeline.

## 9. Verification — Layer 6 (mitigates `R-01`)

The full strategy is in [TESTING](TESTING.md). **All database tests run as `nexus_app`, the non-superuser application role** (Agreed (review)); a fixture fails the run otherwise. A superuser or table owner would bypass RLS, and the tests would pass without testing anything (`R-18`).

| Test | What it proves |
|---|---|
| **Table coverage check** | Every table either has `tenant_id` + the `NULLIF`-form RLS policy + `FORCE RLS`, or is on the global allow-list; the only exemption is Alembic's migration version table in the `nexus_meta` schema, on which no runtime role has any privilege ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.1); `nexus_app` owns nothing and lacks `BYPASSRLS`. The build fails otherwise. |
| **Operation matrix (generated)** | For **every** GraphQL query and mutation: with two seeded tenants, the operation runs as tenant B using tenant A's IDs and must return `NOT_FOUND`, `TENANT_NOT_FOUND` or an empty result, with no side effects in A. **CI fails if an operation has no registered case.** |
| **RLS without the ORM** | Raw SQL as `nexus_app`: no context → zero rows; context set in an earlier transaction on the same connection → zero rows and **no error**; tenant A set → only A's rows; `member_self_read` returns only the caller's memberships |
| **Pool reuse** | Single-connection pool: A then B; failure mid-request; commit-then-continue; reconnect → no leakage, correct context |
| **Authorization through edges** | A guest cannot reach private-project data through any edge or `node(id:)` (visibility-aware DataLoaders) |
| **Invitation lookup** | Exact hash match only, minimal columns, `EXECUTE` not granted to `PUBLIC` |
| **Job isolation** | A `TenantTask` given tenant A cannot read B; a task called without `tenant_id` fails |
| **Outbox payloads** | Identifiers only; never tokens |
| **Cache key lint** | Static check or test that every cache call goes through the key builder |
| **Composite FK** | Inserting a cross-tenant reference raises an integrity error |
| **Penetration test** | An external IDOR and tenant-escape test before the beta (Phase 8) |

## 10. Noisy Neighbours (`R-06`)

Not a confidentiality issue, but an isolation of **availability**:

- Rate limits per tenant, and per-query `statement_timeout`.
- Tenant-leading indexes keep each query to one tenant's slice of the data.
- Metrics broken down by `tenant_id` (`OQ-14`), so heavy tenants can be identified.
- Long-running work (exports, purges) runs on a dedicated Celery queue.
- **Future option:** move very large tenants to dedicated infrastructure. This is hard with shared schema and should be planned only if `OQ-10` shows a need.

## 11. Tenant Lifecycle and Isolation

| Phase | Isolation consideration |
|---|---|
| Creation | The creator becomes `owner`. Default workflow data is created inside the new tenant's context. |
| Suspension | The tenant resolves as unavailable. Sessions keep their identity but cannot obtain a tenant context. Jobs for the tenant are skipped. |
| Deletion | A purge job deletes `WHERE tenant_id = X` table by table, together with cache keys, pending outbox rows for the tenant and storage prefixes. Backups keep the data until they expire. This must be disclosed (`OQ-11`). |
