# Nexus — GraphQL Architecture

| | |
|---|---|
| **Status** | **Approved as the Phase 1 baseline** by the project owner, 2026-12-24, as of commit `22452b7`. Items marked Open, Proposed or Deferred keep that status. Phase 1 is not authorized by this approval |
| **Last updated** | 2026-12-25 (error code `TENANT_HEADER_NOT_ALLOWED`, §6.2); before that 2026-12-12 (revision 2.1 — see [REVISION_SUMMARY](REVISION_SUMMARY.md)) |
| **Related** | [SYSTEM_ARCHITECTURE](SYSTEM_ARCHITECTURE.md) §4, [TENANT_ISOLATION](TENANT_ISOLATION.md), [SECURITY](SECURITY.md), [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md), [ADR-007](decisions/ADR-007-GRAPHQL-CLIENT.md), [TESTING](TESTING.md) |

GraphQL is the main application API between the Nuxt frontend and the backend. It is built **code-first** with Strawberry and mounted in FastAPI at `POST /graphql`.

---

## 1. Design Principles

1. **Resolvers are thin adapters.** They translate between GraphQL and the service layer and contain no business rules or authorization decisions (`R-10`).
2. **The schema models the product domain, not database tables.** Fields are added deliberately. Columns are never exposed automatically.
3. **Every request is either tenant-scoped or explicitly tenant-less.** The default is tenant-scoped, and the request fails if no tenant context exists.
4. **Pagination is mandatory for lists** that can grow without bound.
5. **Expected failures are data, unexpected failures are errors** (§6).
6. **Protective limits from day one:** depth, aliases, tokens, page size, timeouts (§9). In production, only **trusted documents** are executed (§9.1).
7. **Authentication is not a GraphQL concern.** Sign-in, sign-out, registration and password reset are REST `/auth/*` ([ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md) §2.5). GraphQL exposes read-only identity data (`me`, `myTenants`).
8. **No shared-session concurrency.** Resolvers and DataLoaders must never use one database session from several asyncio tasks at once (§8.1).

## 2. Schema Organization

Each backend module owns its part of the schema:

```
modules/<module>/graphql/
  types.py       # Strawberry object types, enums, interfaces
  inputs.py      # Strawberry input types
  queries.py     # @strawberry.type class <Module>Query
  mutations.py   # @strawberry.type class <Module>Mutation
  loaders.py     # DataLoader factories for this module's entities
  errors.py      # Module-specific error types (members of payload unions)
platform/graphql/
  schema.py      # Merges all module Query/Mutation classes into the root schema
  context.py     # Builds the per-request context
  extensions.py  # Limits, error masking, logging, timing
  permissions.py # Shared permission classes
  errors.py      # Shared error types and interfaces
  scalars.py     # DateTime, Date, custom scalars
```

The root `Query` and `Mutation` types are composed from the module classes (for example with Strawberry's `merge_types`). A module never edits another module's types. When module B needs a field on module A's type, A exposes a resolver hook through `public.py`, or B extends the type in a single agreed place. The extension rule will be finalized when Phase 3 is implemented.

### 2.1 Naming conventions

| Element | Convention | Example |
|---|---|---|
| Types | PascalCase nouns | `Project`, `Task`, `TenantMembership` |
| Queries | camelCase nouns | `project(id:)`, `projects(first:, after:, filter:)` |
| Mutations | `verbNoun` | `createTask`, `updateTask`, `moveTask`, `inviteMember` |
| Inputs | `<Mutation>Input` | `CreateTaskInput` |
| Payloads | `<Mutation>Payload` (a union) | `CreateTaskPayload` |
| Enums | SCREAMING_SNAKE values | `TaskPriority.HIGH` |

### 2.2 Relationship between Strawberry, Pydantic and ORM models (resolves `C-02`)

```
GraphQL input (Strawberry input type)
   │  explicit mapping in the resolver
   ▼
Service input (Pydantic model)  ← validation, normalization, business invariants
   │
   ▼
Service  →  ORM models (SQLAlchemy)
   │
   ▼
Domain result  →  explicit mapping  →  Strawberry output type
```

- The **experimental Strawberry–Pydantic integration is not used** (`R-04`).
- ORM objects are **not** returned directly as GraphQL types. Strawberry types are built from them through explicit `from_model()` constructors, so that adding a database column never exposes it by accident.

## 3. Identity and Pagination

**Global IDs (proposed).** Every node type implements the Relay `Node` interface with an opaque ID: base64 of `"<TypeName>:<uuid>"`. A generic `node(id:)` query resolves any object, and it applies the same tenant scoping and authorization as the typed queries. **Decoding an ID is never proof of access.** It only tells the server where to look.

**Pagination (proposed).** Relay-style cursor connections (`first`/`after`, `edges { node cursor }`, `pageInfo`) for all unbounded lists. Cursors are opaque and encode the sort key plus `id`, which makes them stable. Maximum page size: **100**. The default is 25.

## 4. Queries (initial surface, proposed)

| Query | Tenant-scoped | Description |
|---|---|---|
| `me: User!` | No | The authenticated user |
| `myTenants: [TenantMembership!]!` | No | The tenants the user can switch to |
| `currentTenant: Tenant!` | Yes | The active tenant and the caller's role in it |
| `members(first, after, filter): TenantMembershipConnection!` | Yes | Tenant members |
| `projects(first, after, filter): ProjectConnection!` | Yes | The projects the caller can see |
| `project(id: ID, key: String): Project` | Yes | Lookup by ID or key |
| `tasks(projectId, first, after, filter, orderBy): TaskConnection!` | Yes | List and board views |
| `task(id: ID, key: String): Task` | Yes | Lookup by ID or `NEX-142` |
| `searchTasks(query, first, after): TaskConnection!` | Yes | Full-text search (FR-PM-13) |
| `notifications(first, after, unreadOnly): NotificationConnection!` | Yes | The caller's notifications |
| `node(id: ID!): Node` | Yes | Generic lookup. Uses the same visibility-aware DataLoaders as typed fields (§8). |

Nested fields (`Project.tasks`, `Task.comments`, `Task.assignee`, `Task.labels`) resolve through DataLoaders (§8).

`myTenants` reads the caller's memberships across tenants through the `member_self_read` RLS policy. It is the only reviewed exception to the ORM tenant filter ([TENANT_ISOLATION](TENANT_ISOLATION.md) §5.1).

## 5. Mutations (initial surface, proposed)

| Area | Mutations |
|---|---|
| Tenancy | `createTenant`, `updateTenant`, `inviteMember`, `revokeInvitation`, `acceptInvitation` *(tenant-less)*, `changeMemberRole`, `deactivateMember` |
| Projects | `createProject`, `updateProject`, `archiveProject`, `deleteProject`, `addProjectMember`, `removeProjectMember`, `createWorkflowStatus`, `reorderWorkflowStatuses` |
| Tasks | `createTask`, `updateTask` (requires `expectedVersion`), `moveTask` (status + rank), `assignTask`, `deleteTask`, `addLabelToTask`, `removeLabelFromTask` |
| Collaboration | `addComment`, `editComment`, `deleteComment`, `watchTask`, `unwatchTask` |
| Notifications | `markNotificationRead`, `markAllNotificationsRead` |

Rules:

- **One input argument** (`input: XInput!`) and a **payload union** per mutation (§6).
- **Concurrency:** `updateTask` and similar mutations take `expectedVersion`. A version mismatch returns `ConflictError` with the current state.
- **One top-level mutation field per operation** (Proposed). Operations with more are rejected at validation. This is now a **prerequisite** for rollback-only semantics (§6.1, [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.7).
- **Attachments** (when [ADR-008](decisions/ADR-008-OBJECT-STORAGE.md) is accepted): `requestAttachmentUpload` returns a short-lived signed upload; `completeAttachmentUpload` verifies the stored object. File bytes never pass through GraphQL or the API. Multipart GraphQL uploads stay disabled.
- **Idempotency:** creation mutations accept an optional `clientMutationId` that the frontend uses to deduplicate retries. Server-side deduplication is **Open**.

## 6. Error Handling

Errors are split into two categories.

### 6.1 Expected (domain) errors → returned as data

They are returned as members of the mutation's payload union, so the client handles them with full typing:

```graphql
union CreateTaskPayload = CreateTaskSuccess | ValidationError | NotFoundError | PermissionDeniedError

interface UserError { message: String!  code: ErrorCode! }
type ValidationError implements UserError { message: String! code: ErrorCode! fieldErrors: [FieldError!]! }
type FieldError { field: String!  message: String! }
```

Examples: validation failures, version conflicts, `NOT_FOUND`, business-rule violations (such as "cannot remove the last owner").

**Rollback-only rule (Agreed (review), [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.7).** Services signal expected failures by raising a typed `DomainError`. The resolver converts it into the matching payload union member **and marks the unit of work rollback-only**. The operation boundary then rolls back. **A payload error member is never returned together with a committed transaction.** Only a `…Success` member commits. The order is: execute → serialize the response in memory → commit or roll back → send (revision 2.1). If the commit fails, the serialized response is discarded and the client gets an error, never the success payload. The mechanism that guarantees this order is **Open** until the G3 prototype proves it.

### 6.2 Unexpected and protocol errors → the top-level `errors` array

| `extensions.code` | When |
|---|---|
| `UNAUTHENTICATED` | No valid session |
| `TENANT_REQUIRED` | A tenant-scoped field was requested without an `X-Nexus-Tenant` header |
| `TENANT_NOT_FOUND` | Unknown tenant, inactive tenant, no active membership, or a malformed header. One code for all cases ([ADR-004](decisions/ADR-004-TENANT-RESOLUTION.md)). |
| `TENANT_HEADER_NOT_ALLOWED` *(2026-12-25)* | A tenant-less operation was sent with an `X-Nexus-Tenant` header. `/auth/*` uses the same code |
| `PERSISTED_QUERY_NOT_FOUND` | Production: the operation hash is not in the trusted-documents manifest (§9.1) |
| `FORBIDDEN` | Coarse permission-class rejection (for example a non-admin calling admin-only fields) |
| `RATE_LIMITED` | Rate limit exceeded |
| `QUERY_TOO_COMPLEX` | A depth, alias or token limit was exceeded |
| `INTERNAL_ERROR` | Any unhandled exception |

- In production, **unhandled exceptions are masked** (Strawberry's `MaskErrors` extension). The client receives `INTERNAL_ERROR` and the `request_id`. The full stack trace is logged on the server with the tenant ID and user ID.
- Error messages never contain SQL, stack traces, other tenants' identifiers or internal hostnames.
- A resource belonging to another tenant is reported as `NOT_FOUND`, never `FORBIDDEN` ([TENANT_ISOLATION](TENANT_ISOLATION.md) §6).

## 7. Resolvers and Authorization

```python
# Illustrative pseudocode only — not application code.
@strawberry.mutation(permission_classes=[IsAuthenticated, HasTenantContext])
async def create_task(self, info: Info, input: CreateTaskInput) -> CreateTaskPayload:
    ctx = info.context
    result = await ctx.services.tasks.create_task(ctx.actor, input.to_service_input())
    return CreateTaskPayload.from_result(result)
```

| Layer | Responsibility | Example |
|---|---|---|
| Permission classes | Coarse gate; rejects early | `IsAuthenticated`, `HasTenantContext`, `HasTenantRole(ADMIN)` |
| **Service policy** | **Authoritative** per-resource decision | `authorize(actor, "task.update", task)` |
| Repository | Visibility filtering on lists | A guest sees only the projects they belong to |
| ORM auto-filter + RLS | Tenant boundary | [TENANT_ISOLATION](TENANT_ISOLATION.md) |

**Field-level sensitivity.** Fields that only some roles may read (for example `TenantMembership.email` for guests, or invitation tokens, which are never readable) get field-level permission classes **and** are excluded from the data the service returns. Sensitive fields are never fetched first and hidden afterwards.

## 8. DataLoader

**Problem:** listing 50 tasks and their assignees naively runs 1 + 50 queries.

**Approach:**

- DataLoaders are **created per request** inside the context builder. They are never global or module-level singletons. A loader's cache would otherwise leak data across requests and tenants.
- Each loader runs its batch query through the request's tenant-scoped DB session, so the tenant filter and RLS apply automatically.
- **Visibility-aware loaders (Agreed (review)).** The tenant filter is **not** authorization. A batch function calls the **same visibility-filtered repository query** that a top-level query would use for the current user (for example `visible_tasks_by_id(actor, ids)`). A guest who is not a member of a private project therefore cannot reach its tasks through `Comment.task`, `Notification.subject`, `Task.parent`, search results or `node(id:)`. A key the caller may not see resolves to `None`, exactly like a missing key (`R-16`).
- Standard loaders for each module: `by_id` (e.g. `task_by_id`), and `by_parent` for one-to-many relationships (e.g. `comments_by_task_id`, `labels_by_task_id`, `membership_by_user_id`).
- A batch function must **return results in the same order as the keys**, with `None` for missing keys (or a not-found result). A missing key must never return another row.
- After a mutation changes an entity, the affected loader entries are cleared or replaced within the same request, so the mutation's payload does not show stale data.
- Paginated nested lists (such as `Project.tasks(first: 25)`) cannot be batched trivially. *Proposed:* top-level list queries are paginated, while nested lists are either small and bounded (labels, watchers) or require a separate top-level query (`tasks(projectId:)`).

### 8.1 DataLoaders and AsyncSession concurrency

graphql-core resolves sibling query fields **concurrently**, and different loaders can dispatch their batch functions at the same moment. One `AsyncSession` must never be used by more than one asyncio task at once. **A lock around `execute()` alone is not accepted as a solution**, because flushes, autoflush, refreshes and identity-map changes happen outside it, and re-entrant waits can deadlock.

The strategy is **Open** (`OQ-22`). The leading candidates are **serial field execution** and **gated loaders**: resolvers never touch the session; one complete batch function or service call runs at a time. A prototype must validate the chosen strategy before Phase 3 ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.5.4). Until then, no resolver code is written.

## 9. Query Complexity Controls (mitigates `R-05`)

| Control | Initial value (proposed) | Mechanism |
|---|---|---|
| Max query depth | 10 | Strawberry `QueryDepthLimiter` |
| Max aliases | 15 | Strawberry `MaxAliasesLimiter` |
| Max tokens | 2,000 | Strawberry `MaxTokensLimiter` |
| Max page size | 100 | Enforced by connection argument validation |
| Max request body | 100 KB | HTTP middleware |
| Batched operations | Disabled (one operation per request) | Server configuration |
| DB statement timeout | 5 s (API role) | PostgreSQL `statement_timeout` |
| Rate limits | Per IP, per user, per tenant | Redis counters, checked in middleware |
| Nested connections | At most one connection field nested inside another connection per operation (Proposed) | Validation rule; prevents page-size multiplication |
| Field suggestions | Disabled in production ("did you mean…" reveals schema names) | Validation configuration |
| Introspection | Disabled in production. With trusted documents, the frontend never needs it; codegen uses the committed SDL. | Strawberry `DisableIntrospection` |
| HTTP methods | `POST` only; `GET` disabled; `Content-Type: application/json` only; `X-Nexus-Client` required. Enforced by Nexus middleware, not library defaults. | Prevents CSRF via simple requests ([SECURITY](SECURITY.md) §4.1) |

### 9.1 Trusted documents (Agreed (review); details in [ADR-007](decisions/ADR-007-GRAPHQL-CLIENT.md) §2.4)

Because the API's only consumer is the first-party frontend, **production executes only operations whose hash appears in the manifest built with the frontend**. Raw documents and unknown hashes are rejected with `PERSISTED_QUERY_NOT_FOUND`. Development accepts raw documents. The server-side check is a small component in `platform/graphql/`, not a new dependency, built in Phase 3/4. The limits above stay in place as defense in depth.

**Future option**, not in the stack and needing an ADR: cost-based complexity analysis (field weights × page sizes). Trusted documents make it largely unnecessary.

## 10. Subscriptions — Open (`OQ-06`)

They are not part of the MVP design. If they are required: Strawberry over WebSockets (`graphql-transport-ws`), with Redis pub/sub for fan-out between API replicas. **Channels would be namespaced by tenant**, and every subscription would be re-authorized when it starts and when the membership changes. This would affect scaling (long-lived connections) and needs its own ADR.

## 11. Testing Strategy (summary — full strategy in [TESTING](TESTING.md))

- **Schema snapshot test.** The exported SDL is committed, and CI fails on unreviewed schema changes. The frontend's codegen runs against the same SDL (contract test).
- **Resolver/service tests** with Pytest against a real PostgreSQL instance, connected as **`nexus_app`**, not mocks.
- **A generated isolation matrix:** each operation runs as tenant B against tenant A's IDs and must return `NOT_FOUND`, `TENANT_NOT_FOUND` or an empty result. CI fails if an operation has no case ([TENANT_ISOLATION](TENANT_ISOLATION.md) §9).
- **Authorization through edges:** guests cannot reach private-project data through any nested field or `node(id:)`.
- **Transaction tests:** a domain error member never comes with a committed write; a failed commit never returns success.
- **Concurrency tests** for the strategy chosen in §8.1.
- **Query-count assertions** on list resolvers to catch N+1 regressions.
- **Limit and transport tests** for depth, alias, token, nested-connection and trusted-document violations, and for the CSRF rules.
