# Nexus — Database Design

| | |
|---|---|
| **Status** | **Approved as the Phase 1 baseline** by the project owner, 2026-12-24, as of commit `22452b7`. Items marked Open, Proposed or Deferred keep that status. Phase 1 is not authorized by this approval. **Conceptual design only: no migrations have been written or run.** |
| **Last updated** | 2026-12-24 (invitation expiry, email and guard rules, §4.5); earlier the same day (event classification and access for `global_security_events`, §4.6.1); earlier the same day (separate `global_security_events` table recorded, design not approved, §2 and §4.6.1); before that 2026-12-12 (revision 2.7 — see [REVISION_SUMMARY](REVISION_SUMMARY.md)) |
| **Related** | [TENANT_ISOLATION](TENANT_ISOLATION.md), [SYSTEM_ARCHITECTURE](SYSTEM_ARCHITECTURE.md) §8, [PROJECT_REQUIREMENTS](PROJECT_REQUIREMENTS.md) §3, [ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md), [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md), [ADR-006](decisions/ADR-006-PRIMARY-KEYS.md), [ADR-008](decisions/ADR-008-OBJECT-STORAGE.md), [ADR-009](decisions/ADR-009-RICH-TEXT-FORMAT.md) |

This document describes the proposed entities, their relationships and the conventions that every table follows. The project-management entities follow the **proposed** MVP in [PROJECT_REQUIREMENTS](PROJECT_REQUIREMENTS.md) §3.2. That scope is not yet agreed (`OQ-01`), so this model will change.

---

## 1. Conventions

| Convention | Rule | Reason |
|---|---|---|
| Naming | `snake_case`, plural table names (`tasks`), singular FK columns (`project_id`) | Consistency |
| Primary keys | `id uuid`, **generated in the application**. **UUIDv7 if** the pinned runtimes support it (Python 3.14+, PostgreSQL 18+ for the DB-side fallback); **otherwise UUIDv4**. **UUIDv7 selected** by the project owner 2026-12-19; ADR-006 stays Proposed and **conditional** ([ADR-006](decisions/ADR-006-PRIMARY-KEYS.md)). | v7: time-ordered index locality. v4: reveals nothing. Either way IDs are never secrets and never proof of access. |
| Tenant column | `tenant_id uuid NOT NULL` on **every tenant-owned table** | Shared-schema tenancy ([TENANT_ISOLATION](TENANT_ISOLATION.md)) |
| Tenant-safe foreign keys | Every tenant-owned table has `UNIQUE (tenant_id, id)`. Foreign keys between tenant-owned tables are **composite**: `(tenant_id, x_id) → x(tenant_id, id)`. | The **database itself** prevents a row from pointing at another tenant's row (§3) |
| Index order | Indexes used by tenant queries start with `tenant_id` | Query efficiency and noisy-neighbour control |
| Timestamps | `created_at timestamptz NOT NULL DEFAULT now()`, `updated_at timestamptz NOT NULL` | Auditing and sync |
| Soft delete | `deleted_at timestamptz NULL` only where recovery or history is needed (projects, tasks, comments). Other tables use hard deletes. | Soft delete everywhere complicates uniqueness and queries |
| Optimistic locking | `version integer NOT NULL` on rows people edit concurrently (tasks, projects) | Detects lost updates in collaborative editing |
| Enumerations | `text` + `CHECK` constraint, rather than PostgreSQL `ENUM` types | Changing a `CHECK` is easier than `ALTER TYPE` in migrations |
| Text | `text` with `CHECK (length(...) <= n)` where a limit matters | Flexible, with explicit limits |
| Money / quantities | Not applicable yet | — |

## 2. Entity Classification

| Scope | Meaning | Tables |
|---|---|---|
| **Global** | Not owned by any tenant | `tenants`, `users`, `user_credentials`, `sessions`, `auth_tokens`, `outbox_events`, `global_security_events` (design not approved, §4.6.1) |
| **Tenant-owned** | Has `tenant_id`, isolated per tenant | Everything else |

*Revision 2:* `sessions` is a PostgreSQL table, not Redis-only ([ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md)). `outbox_events` is global because the relay must read every tenant's events ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8). Its payloads contain identifiers only.

Every table must appear in exactly one of these lists. An automated test fails the build if a table is neither tenant-scoped nor on the global allow-list ([TENANT_ISOLATION](TENANT_ISOLATION.md) §9).

---

## 3. Entity-Relationship Overview

```mermaid
erDiagram
    TENANTS ||--o{ TENANT_MEMBERSHIPS : has
    USERS ||--o{ TENANT_MEMBERSHIPS : "belongs via"
    TENANTS ||--o{ INVITATIONS : issues
    TENANTS ||--o{ PROJECTS : owns
    PROJECTS ||--o{ PROJECT_MEMBERS : has
    TENANT_MEMBERSHIPS ||--o{ PROJECT_MEMBERS : "is"
    PROJECTS ||--o{ WORKFLOW_STATUSES : defines
    PROJECTS ||--o{ LABELS : defines
    PROJECTS ||--o{ TASKS : contains
    WORKFLOW_STATUSES ||--o{ TASKS : "current status of"
    TASKS ||--o{ TASKS : "parent of"
    TASKS ||--o{ TASK_LABELS : tagged
    LABELS ||--o{ TASK_LABELS : applied
    TASKS ||--o{ COMMENTS : has
    TASKS ||--o{ TASK_WATCHERS : watched
    TASKS ||--o{ TASK_ACTIVITY : history
    TENANT_MEMBERSHIPS ||--o{ TASKS : "assignee / reporter"
    TENANT_MEMBERSHIPS ||--o{ NOTIFICATIONS : receives
    TENANTS ||--o{ AUDIT_EVENTS : records
```

### Why tasks reference memberships rather than users

`users` is **global**. If `tasks.assignee_user_id` referenced `users(id)` directly, the database could not stop someone from assigning a task to a user from another tenant. Instead, assignee and reporter are composite foreign keys into `tenant_memberships (tenant_id, user_id)`, so **an assignee must be a member of the same tenant**. This is enforced by the database itself.

---

## 4. Platform Entities

### 4.1 `tenants` (global)

| Column | Type | Notes |
|---|---|---|
| `id` | uuid PK | |
| `slug` | text UNIQUE NOT NULL | URL-safe, lowercase, 3–63 characters, a reserved-word blocklist (`admin`, `api`, `www`, …) |
| `name` | text NOT NULL | Display name |
| `status` | text NOT NULL | `active` \| `suspended` \| `pending_deletion` |
| `plan` | text NULL | Placeholder until `OQ-12` |
| `settings` | jsonb NOT NULL DEFAULT `'{}'` | Non-relational preferences only, validated by Pydantic |
| `created_at`, `updated_at` | timestamptz | |

### 4.2 `users` (global)

| Column | Type | Notes |
|---|---|---|
| `id` | uuid PK | |
| `email` | `text` UNIQUE NOT NULL | Stored lower-cased (or `citext`, which needs an extension). Globally unique because one person can belong to many tenants. |
| `display_name` | text NOT NULL | |
| `avatar_url` | text NULL | Depends on `OQ-07` |
| `status` | text NOT NULL | `active` \| `disabled` |
| `email_verified_at` | timestamptz NULL | |
| `last_login_at` | timestamptz NULL | |

### 4.3 `user_credentials` (global) — [ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md)

One row per authentication method. It is kept separate from `users` so that adding SSO or MFA does not change the `users` table.

| Column | Type | Notes |
|---|---|---|
| `id` | uuid PK | |
| `user_id` | uuid NOT NULL FK → `users` | |
| `kind` | text NOT NULL | `CHECK` allows `password`, `totp`, `webauthn`, `oidc`, `saml`. **Only `password` is used in the MVP.** The others are reserved (Deferred). |
| `secret_hash` | text NULL | For `password`: the Argon2id hash. Future MFA secrets would need encryption at rest (decided in the MFA ADR). |
| `identity_provider_id` | uuid NULL | Future SSO: the provider configuration (`tenant_identity_providers`, Deferred) |
| `subject` | text NULL | Future SSO: the provider's immutable subject identifier |
| `created_at`, `last_used_at` | timestamptz | |
| **Constraints** | | `UNIQUE (identity_provider_id, subject)` for external identities. At most one `password` row per user (partial unique index). |

**Identity linking rule (Agreed (review)):** an external identity is matched **only** by `(identity_provider_id, subject)`, never by email. An email claim never links to an existing user by itself ([ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md) §2.8).

### 4.4 `tenant_memberships` (tenant-owned)

| Column | Type | Notes |
|---|---|---|
| `id` | uuid PK | |
| `tenant_id` | uuid NOT NULL FK → `tenants` | |
| `user_id` | uuid NOT NULL FK → `users` | |
| `role` | text NOT NULL | `owner` \| `admin` \| `member` \| `guest` |
| `status` | text NOT NULL | `active` \| `deactivated` |
| `joined_at` | timestamptz NOT NULL | |
| **Constraints** | | `UNIQUE (tenant_id, user_id)` (target for the composite FKs); `UNIQUE (tenant_id, id)` |

Deactivating a member keeps the row, so historic authorship (`reporter`, `comment author`) remains valid. A deactivated membership grants no access.

**Invariant:** every tenant has at least one active `owner`. This is enforced in the service layer, with an optional deferred-constraint trigger.

### 4.5 `invitations` (tenant-owned)

`tenant_id`, `email`, `role`, `token_hash` (the raw token is never stored; NULL until the email-delivery worker records it through `mail_record_token`), `current_send_event_id` (revision 2.1: the outbox event of the latest send or resend; only that event may set `token_hash`), `token_key_id` and `token_expires_at` (revision 2.2: fixed when the send is requested; inputs to the token derivation, [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.2; revision 2.6: a `BEFORE INSERT` guard requires `token_hash` NULL, and a caller other than a mail-function owner may change `token_hash` only to NULL; revision 2.5: a guard trigger forbids changing `token_hash` from one value to another, forbids the mail-function owners (revision 2.7: `nexus_mail_prepare_owner`, `nexus_mail_token_owner`, `nexus_mail_complete_owner`) from clearing it or changing the send fields, and only `nexus_mail_token_owner` may set it from NULL to a value, and, as amended 2026-12-24, requires `current_send_event_id`, `token_key_id` and `token_expires_at` to be all set or all NULL, and `current_send_event_id` to change whenever any of them changes, §2.8.5.5), `invited_by_user_id`, `expires_at`, `accepted_at`, `revoked_at`. A partial unique index on `(tenant_id, lower(email))` WHERE `accepted_at IS NULL AND revoked_at IS NULL` prevents duplicate pending invitations. A unique index on `token_hash` supports the lookup.

**Rules decided by the project owner, 2026-12-24** ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.4, §2.8.2, §2.8.5.5 and §2.8.6.2, which give the complete guard):

- `email` is stored in lowercase, enforced by both the database and the service, and compared case-insensitively.
- For every send, `expires_at` equals `token_expires_at` and is in the future. `expires_at` changes only as part of a new send. An invitation with no send fields set has no such requirement.
- `token_hash` is cleared when the invitation is accepted or revoked, enforced by both the database and the service.
- `id` is immutable; `accepted_at` and `revoked_at` are write-once.

**Lookup without tenant context:** accepting an invitation is tenant-less, so `tenant_isolation` hides the row. The only path is the secured `SECURITY DEFINER` lookup function described in [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.4 (exact hash match, minimal columns, pinned `search_path`, `EXECUTE` granted only to `nexus_app`). The function reads through a role-specific policy, `invitation_lookup ... TO nexus_invitation_lookup`.

### 4.6 `audit_events` (tenant-owned, append-only) — MVP scope per `OQ-19`

`tenant_id`, `actor_user_id`, `actor_type` (`user` \| `system` \| `platform_operator`), `action` (e.g. `member.role_changed`), `entity_type`, `entity_id`, `metadata jsonb`, `ip`, `user_agent`, `request_id`, `occurred_at`. The application role has `INSERT` and `SELECT` only, with no `UPDATE` or `DELETE`. Candidate for time-based partitioning if volume is high.

Platform-level events (such as an operator accessing a tenant) are also recorded here, using the target `tenant_id`.

**MVP scope (`OQ-19`, Answered by the project owner, 2026-12-19):** the events recorded, Owner/Admin visibility for the tenant's own events only, append-only integrity and the provisional 12-month retention (subject to `OQ-11`) are listed in [SECURITY](SECURITY.md) §9. The answer sets the initial scope for G2; the full audit-log functionality is built in Phase 2. *Clarified 2026-12-24:* `audit_events` records only the `OQ-19` events that have verified tenant context. Those without it belong in `global_security_events` (§4.6.1), whose retention is unresolved.

**Read authorization (Phase 2 requirement):** the application role's database `SELECT` on `audit_events`, scoped by RLS to the current tenant, does **not** by itself let every tenant member view audit events. Before any API or GraphQL path exposes tenant audit events, Phase 2 must enforce in the service layer that the caller is an Owner or Admin of that tenant, and deny everyone else.

> **Operator access is not authorized in the MVP.** The `platform_operator` actor type and the operator-access example above are **proposed** schema provisions only. Under `OQ-13` there is no platform-operator access to tenant data in Phase 2 or the MVP, and under `OQ-19` audit events have no cross-tenant or operator visibility. Neither the actor type nor the example authorizes operator access; any future operator access needs the separate, security-reviewed approval described in [TENANT_ISOLATION](TENANT_ISOLATION.md) §8.

#### 4.6.1 `global_security_events` (global) — separate table approved, design not approved

*Project-owner decision, 2026-12-24 ([DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md) §1.1, C12).* Security events that occur **before a tenant is known** are stored in a separate `global_security_events` table. `audit_events` (§4.6) does not change: it stays tenant-owned, and its `tenant_id` stays mandatory and is not made nullable.

**Classification (C13, C14).** An event belongs here when there is no verified tenant context at the time of the event; with verified tenant context it belongs in `audit_events`. A tenant that is only claimed does not count. Account-wide events belong here: successful and failed sign-ins, sign-outs, session revocations, password changes and resets, and email verification. Whether password-reset *requests* are recorded is **unresolved**.

**Access (C16).** No runtime reader and no runtime writer is approved; each needs a separate project-owner approval. Tenant Owners and Admins cannot read this table. This neither creates nor implies a platform-admin role, operator access or any other privileged reader; `OQ-13` is unchanged.

**Also not approved,** each needing approval before the migration that creates the table: the writer, the complete schema, retention, the event catalogue, grants, the RLS policy, the transaction mechanism and the implementation.

The no-reader policy (C16) is sufficient for that migration and for Phase 2 exit criterion 8; neither needs a reader decision. `OQ-35` (**Open**) tracks the event catalogue, the remaining classification details and whether a reader should ever be approved. The catalogue question includes the audit event that the key-compromise runbook requires ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.2). The events that `OQ-19` requires are unchanged; its Owner/Admin visibility is clarified to cover `audit_events` only (C14). Phase 2 audit logging is not complete until the points listed as not approved above are approved and tested ([DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md), Phase 2 exit criterion 8).

### 4.7 `sessions` (global) — [ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md)

| Column | Type | Notes |
|---|---|---|
| `id` | uuid PK | |
| `user_id` | uuid NOT NULL FK → `users` | Index `(user_id)` for "log out everywhere" and the device list |
| `token_hash` | bytea UNIQUE NOT NULL | `sha256` of the cookie token. The raw token is never stored. |
| `created_at`, `last_seen_at` | timestamptz NOT NULL | `last_seen_at` updates are throttled |
| `idle_expires_at`, `absolute_expires_at` | timestamptz NOT NULL | Values **Open** (`OQ-26`) |
| `auth_methods` | text[] NOT NULL | e.g. `{password}`. Reserved for future MFA/SSO policy checks. |
| `auth_tenant_id` | uuid NULL | NULL for password sessions. Reserved: a future SSO session is bound to the tenant whose identity provider authenticated it. |
| `user_agent`, `ip` | text NULL / inet NULL | For the device list and audit |
| `revoked_at` | timestamptz NULL | |

Expired and revoked rows are deleted by a maintenance job. Sessions are **not** tenant-bound; tenant access is verified per request.

*Revision 2.7 — grants on the identity tables (`tenants`, `users`, `user_credentials`, `sessions`) are column-level and listed in [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.8.3–§2.8.8.4.* In summary:

- `users.email`, `users.status`, `tenants.slug`, `tenants.status` and `tenants.plan` are not updatable by `nexus_app`;
- `user_credentials` updates are limited to `secret_hash` and `last_used_at`;
- `sessions` updates are limited to `last_seen_at`, `idle_expires_at` and `revoked_at`;
- `DELETE` is not granted on `users`, `tenants`, `user_credentials` or `tenant_memberships`.

RLS on `users` and `tenants` is a recommended, **Open** refinement (`OQ-33`).

### 4.8 `outbox_events` (global) — [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8

`id`, `tenant_id` (uuid NULL — routing only, not a foreign key, so a tenant purge is not blocked), `event_type`, `payload jsonb` (**identifiers only**; no business content, no tokens or secrets), `created_at`, `dispatched_at`, `attempts`, `last_error`; *revision 2.3, revised 2.4, email events only:* `dispatch_generation bigint NOT NULL DEFAULT 0` (incremented by the relay on each committed dispatch or redispatch), `mail_lease_generation bigint NOT NULL DEFAULT 0` (monotonic fencing counter; never reset), `mail_lease_until`, `mail_lease_holder` (diagnostic only), `mail_completed_at`, `mail_outcome` (`sent` \| `skipped` \| `cancelled`). Revision 2.4 replaces `mail_lease_id` with `mail_lease_generation` ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.4). *Revision 2.5:* `mail_send_generations bigint[] NOT NULL DEFAULT '{}'` (generations authorized to send; cardinality `CHECK` bounded by the maximum attempts), `mail_provider_message_id text` (write-once; `CHECK` 1–255 printable ASCII), `mail_completed_generation bigint` (write-once). A `BEFORE UPDATE` guard trigger enforces column transitions: immutable identity columns, +1-only generation changes, write-once completion ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.5.5). *Revision 2.6:* guards also run `BEFORE INSERT` (initial state) and `BEFORE DELETE` (an email event may be deleted only after completion or after its delivery window); every guard trigger is `ENABLE ALWAYS`, named `zz_guard_<table>` so it fires last, owned by `nexus_migrator`, not `SECURITY DEFINER`; the relay cannot read `payload`; a redispatch resets `dispatched_at` ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.6). Partial index on `(created_at) WHERE dispatched_at IS NULL` for the relay. Dispatched rows are removed after a retention window (value Open).

**Access (revision 2.1, [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.1):** RLS enabled and forced, with role-specific policies. `nexus_app` has `INSERT` only, limited by a `WITH CHECK` policy to its current tenant context (or `tenant_id NULL` when there is none). Only `nexus_outbox_relay` can `SELECT`, `UPDATE` (`dispatched_at`, `dispatch_generation`, `attempts`, `last_error`) and `DELETE`. *Revision 2.4:* `nexus_app`'s `INSERT` check also requires the dispatch and lease columns to be in their initial state; only the relay can mark an event dispatched. *Revision 2.3, split in 2.7:* the three mail-function owners can read only their listed columns of email events and update only their own `mail_*` columns (lease columns: prepare owner; `mail_send_generations`: token owner; completion columns: complete owner and, when closing as skipped, prepare owner) ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.8.1); `nexus_mailer` has no direct access ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.3). Email events are not deleted before `mail_completed_at` is set or their delivery window has ended.

### 4.9 `auth_tokens` (global) — revision 2.1, [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.2

Email-verification and password-reset tokens: `id`, `user_id` (FK → `users`), `purpose` (`email_verification` \| `password_reset`), `outbox_event_id` (unique), `token_hash` (unique; NULL until the email-delivery worker records it), `key_id` (identifier of the key active when the row was created), `created_at`, `expires_at` (fixed when the row is created), `sent_at`, `consumed_at`, `superseded_at`.

*Revision 2.7 (Proposed):* consumption moves into `auth_consume_token` (owner `nexus_token_consume_owner`); `nexus_app` then has `SELECT (id, user_id, purpose, expires_at, consumed_at, superseded_at)`, `UPDATE (superseded_at)` and no access to `token_hash` ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.8.2). *Revision 2.6:* `nexus_app` has column-level `INSERT` (`id`, `user_id`, `purpose`, `outbox_event_id`, `key_id`, `created_at`, `expires_at`) and `UPDATE` (`consumed_at`, `superseded_at`) only; a `BEFORE INSERT` guard requires `token_hash`, `sent_at`, `consumed_at`, `superseded_at` NULL, so **no token can exist except through the mail path**; a `BEFORE DELETE` guard allows deleting only rows past the retention period ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.6.2–§2.8.6.3). *Revision 2.5:* `CHECK (octet_length(token_hash) = 32)`; a `BEFORE UPDATE` guard trigger makes `user_id`, `purpose`, `outbox_event_id`, `key_id`, `created_at`, `expires_at` immutable, allows `token_hash` only to go from NULL to a value (never changed or cleared), and makes `sent_at`, `consumed_at`, `superseded_at` write-once ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.5.5). *Revision 2.4:* `token_hash` is persisted and committed **before** the email is sent; the plaintext token is never stored ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.4.1). *Revision 2.2:* the token is derived from a canonical, domain-separated HMAC input binding purpose, event, tenant, user, subject and expiry (ADR-005 §2.8.2 b). Only the email-delivery worker can write `token_hash` and `sent_at`, and only through the `SECURITY DEFINER` mail functions (ADR-005 §2.8.3). `nexus_mailer` has no direct table access.

The token is derived deterministically from the event, so a retried task reproduces the same token. Only its SHA-256 hash is stored. Consumption is a single conditional update. A new request supersedes the user's older unconsumed tokens of the same purpose. Lifetimes are **Open**.

---

## 5. Project Management Entities (tenant-owned)

### 5.1 `projects`

| Column | Type | Notes |
|---|---|---|
| `id`, `tenant_id` | uuid | `UNIQUE (tenant_id, id)` |
| `key` | text NOT NULL | Short uppercase prefix, e.g. `NEX`. `UNIQUE (tenant_id, key)`. |
| `name` | text NOT NULL | |
| `description` | text NULL | |
| `visibility` | text NOT NULL | `tenant` (every member can view) \| `private` (project members only) |
| `next_task_number` | integer NOT NULL DEFAULT 1 | Counter for task keys (§5.4) |
| `archived_at`, `deleted_at` | timestamptz NULL | |
| `created_by_user_id` | uuid | Composite FK → `tenant_memberships (tenant_id, user_id)` |
| `version`, timestamps | | |

### 5.2 `project_members`

`tenant_id`, `project_id`, `user_id`, `role` (`manager` \| `contributor` \| `viewer`).
`PRIMARY KEY (tenant_id, project_id, user_id)`. FKs: `(tenant_id, project_id) → projects`, `(tenant_id, user_id) → tenant_memberships`.

### 5.3 `workflow_statuses`

`tenant_id`, `project_id`, `name`, `category` (`todo` \| `in_progress` \| `done`), `position`, `color`.
`UNIQUE (tenant_id, project_id, name)`. A set of default statuses is created along with each project.

### 5.4 `tasks`

| Column | Type | Notes |
|---|---|---|
| `id`, `tenant_id` | uuid | `UNIQUE (tenant_id, id)` |
| `project_id` | uuid NOT NULL | FK `(tenant_id, project_id) → projects` |
| `number` | integer NOT NULL | `UNIQUE (tenant_id, project_id, number)` → key `NEX-142` |
| `title` | text NOT NULL | Length-checked |
| `description` | jsonb NULL (proposed) | **Structured rich-text document** (Agreed (review)), validated against a schema on write. The schema and editor are **Deferred** to [ADR-009](decisions/ADR-009-RICH-TEXT-FORMAT.md) (gate: before Phase 5). A derived plain-text column for search is expected. |
| `status_id` | uuid NOT NULL | FK `(tenant_id, status_id) → workflow_statuses`. A trigger or service check confirms the status belongs to the same project. |
| `priority` | text NOT NULL | `none` \| `low` \| `medium` \| `high` \| `urgent` |
| `assignee_user_id` | uuid NULL | FK `(tenant_id, assignee_user_id) → tenant_memberships(tenant_id, user_id)` |
| `reporter_user_id` | uuid NOT NULL | Same as above |
| `parent_task_id` | uuid NULL | FK `(tenant_id, parent_task_id) → tasks`. Depth limited to 1 by the service layer. |
| `due_date` | date NULL | |
| `rank` | text NOT NULL | Fractional/lexicographic rank for manual ordering without renumbering every row |
| `completed_at`, `deleted_at` | timestamptz NULL | |
| `version`, timestamps | | |

**Task numbering:** the service increments `projects.next_task_number` with `UPDATE … RETURNING` inside the same transaction. This takes a row lock, so numbers are gap-free per project and safe under concurrency. The cost is serialized task creation within one project, which is acceptable at the expected rates.

**Key indexes (proposed):**
- `(tenant_id, project_id, status_id, rank)` — board view
- `(tenant_id, assignee_user_id) WHERE deleted_at IS NULL` — "my tasks"
- `(tenant_id, project_id, due_date)` — due-date views
- A GIN full-text index on `title` and `description` (FR-PM-13)

### 5.5 `labels`, `task_labels`

`labels`: `tenant_id`, `project_id`, `name`, `color`, with `UNIQUE (tenant_id, project_id, name)`.
`task_labels`: `PRIMARY KEY (tenant_id, task_id, label_id)`, with composite FKs to both.

### 5.6 `comments`

`tenant_id`, `task_id` (composite FK), `author_user_id` (composite FK → memberships), `body` (structured rich-text document, same format as `tasks.description`; [ADR-009](decisions/ADR-009-RICH-TEXT-FORMAT.md), Deferred), `edited_at`, `deleted_at`, timestamps. Index `(tenant_id, task_id, created_at)`.

### 5.7 `task_watchers`

`PRIMARY KEY (tenant_id, task_id, user_id)`. The reporter and assignee are added automatically.

### 5.8 `task_activity` (append-only)

`tenant_id`, `task_id`, `actor_user_id`, `kind` (`created`, `status_changed`, `assigned`, `commented`, …), `changes jsonb` (field → {from, to}), `occurred_at`. Index `(tenant_id, task_id, occurred_at)`.
This is **product history** shown to users. It is distinct from `audit_events`, which is a **security record**.

### 5.9 `notifications`

`tenant_id`, `recipient_user_id` (composite FK → memberships), `kind`, `subject_type`, `subject_id`, `payload jsonb`, `read_at`, `created_at`. Index `(tenant_id, recipient_user_id, read_at, created_at DESC)`.

### 5.10 Deferred / Open entities

| Entity | Depends on |
|---|---|
| `attachments` (`storage_key` = `tenants/{tenant_id}/attachments/{id}`, `filename`, `content_type`, `size_bytes`, `checksum`, `status` = `pending` \| `available`, `uploaded_by`) | `OQ-07`; **Deferred** to [ADR-008](decisions/ADR-008-OBJECT-STORAGE.md) |
| `sprints` / `milestones`, `task_dependencies`, `custom_fields`, `time_entries` | `OQ-01` |
| `tenant_identity_providers` (per-tenant SSO configuration, verified email domains) | SSO is **Deferred** ([ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md) §2.7) |
| `api_keys`, `webhook_subscriptions` | `OQ-20` |
| `subscriptions`, `plan_limits` | `OQ-12` |

---

## 6. Row-Level Security — Agreed (review), [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) (Accepted, §6 scope)

For each tenant-owned table:

```sql
-- Illustrative only — not a migration.
ALTER TABLE tasks ENABLE ROW LEVEL SECURITY;
ALTER TABLE tasks FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON tasks
  USING      (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
  WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
```

`current_setting(..., true)` returns NULL on a connection where the setting was never used, but **`''` on a connection where it was set in an earlier transaction**. `NULLIF` turns both into NULL, so the comparison is never true and **no rows are visible or writable**. Without it, `''::uuid` would raise an error on reused connections. *(Revision 2: the earlier draft omitted `NULLIF` and assumed NULL in every case.)*

Additional policies (illustrative only):

| Table | Policy | Purpose |
|---|---|---|
| `tenant_memberships` | `member_self_read`: `FOR SELECT USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)` | Tenant-less `myTenants` |
| `invitations` | `invitation_lookup`: `FOR SELECT TO nexus_invitation_lookup USING (true)` | Used only by the secured lookup function |

Full details are in [TENANT_ISOLATION](TENANT_ISOLATION.md) §5 and [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.3–§2.4.

## 7. Data Lifecycle

| Event | Behaviour |
|---|---|
| Member deactivated | Membership `status = deactivated`. Access ends on the next request, because membership is verified on every request with no cache. Sessions are not tenant-bound and are not touched. Authored content is kept. *(Revision 2: replaces "sessions for that tenant are invalidated".)* |
| Project deleted | Soft delete (`deleted_at`), then a hard purge after a retention window by a background job (window **Open**) |
| Tenant deleted | `status = pending_deletion` → export window → a background job hard-deletes all rows `WHERE tenant_id = X` in dependency order. **Backups still contain the data until they expire.** The policy must be disclosed (`OQ-11`). |
| User deletes account | Remove credentials; anonymize `display_name`; keep memberships deactivated for authorship. Exact GDPR handling is **Open** (`OQ-11`). |

## 8. Migration Discipline (for later phases)

- Alembic revisions are generated, **reviewed by hand**, and never edited after they are merged.
- RLS policies, grants, triggers and `CHECK` constraints are written explicitly in migrations, because autogenerate does not detect them.
- Backwards-compatible **expand → migrate → contract** changes, so a deployment never needs downtime (`R-13`).
- `CREATE INDEX CONCURRENTLY` on large tables, and a `lock_timeout` set in migrations.
- Migrations run as `nexus_migrator`. The application runs as `nexus_app`.
- `nexus_migrator` is `NOBYPASSRLS`. Because `FORCE ROW LEVEL SECURITY` applies to the owner, **data migrations that touch tenant rows loop over tenants**, setting `app.tenant_id` with `set_config(..., true)` in each tenant's transaction ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.1.1). A `BYPASSRLS` data-migration role is **Open** and needs an ADR amendment.
- RLS policies, the invitation lookup function, roles and grants are written by hand. Any change to them needs security review.

## 9. Open Design Points

1. Primary keys: `bigint` was rejected. UUIDv7 vs. UUIDv4 is **conditional** on `OQ-21` ([ADR-006](decisions/ADR-006-PRIMARY-KEYS.md)).
2. The rich-text document schema for `tasks.description` and `comments.body`. Structured content is Agreed (review); the details are **Deferred** to [ADR-009](decisions/ADR-009-RICH-TEXT-FORMAT.md).
3. Whether `audit_events` and `task_activity` are partitioned from the start.
4. Whether email uniqueness uses `citext` (an extension) or a lower-cased unique index. A lower-cased index is proposed so that no extension is needed.
