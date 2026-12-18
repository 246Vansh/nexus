# ADR-007: GraphQL Client, Code Generation and Trusted Documents

| | |
|---|---|
| **Status** | Proposed — **subject to the prototype in §2.5**. Not approved. |
| **Date** | 2026-12-12 |
| **Resolves** | `OQ-05` (after the prototype) |
| **Related** | [SYSTEM_ARCHITECTURE](../SYSTEM_ARCHITECTURE.md) §2, [GRAPHQL_ARCHITECTURE](../GRAPHQL_ARCHITECTURE.md) §3, §9, [ADR-004](ADR-004-TENANT-RESOLUTION.md) §2.4, [SECURITY](../SECURITY.md) §4.5 |
| **Blocks** | Phase 4 |

## 1. Context

The frontend needs a GraphQL client that:

- holds **server data** (Pinia holds only client and session state, `C-07`)
- supports Relay-style cursor connections and payload unions (`__typename`-based error handling)
- supports optimistic updates for board moves (FR-PM-10)
- produces TypeScript types from the backend schema
- can be **replaced cleanly on tenant switch**
- works with Nuxt in SPA mode (`OQ-04`, proposed)

Because the only API client is the first-party frontend, the server can also restrict itself to the queries that frontend was built with (**trusted documents**).

## 2. Decision

> **Direction: Agreed (review, 2026-12-12)** — propose **urql + Graphcache + GraphQL Code Generator**, **subject to a small prototype**; fresh client and cache on tenant switch; trusted documents. **Proposed:** the details below.

### 2.1 Libraries (Proposed)

| Concern | Choice |
|---|---|
| Client | **urql** with its official Vue bindings (`@urql/vue`) |
| Cache | **Graphcache** (normalized cache), configured with schema awareness built from the **committed SDL snapshot**, so production introspection can stay disabled |
| Types | **GraphQL Code Generator** with the **client preset** (`TypedDocumentNode` for every operation) |
| Operations | `.graphql` documents or `graphql()` tagged documents in `app/graphql/`. Ad-hoc query strings elsewhere are not allowed (lint rule, [ADR-002](ADR-002-FRONTEND-QUALITY-TOOLING.md) §2.1). |

### 2.2 Client factory and tenant switching

- One factory creates the client. It is the **only** place that sets `X-Nexus-Client: web` and `X-Nexus-Tenant: <tenant UUID>` ([ADR-004](ADR-004-TENANT-RESOLUTION.md)).
- **On tenant switch, a new client with a new, empty cache is created** and the previous one is discarded. Clearing an existing cache is not relied on, because in-flight responses for the old tenant could still be written into it.
- Tenant-scoped Pinia stores are reset at the same moment ([SYSTEM_ARCHITECTURE](../SYSTEM_ARCHITECTURE.md) §2.3).
- On sign-out, the client is discarded and nothing is persisted. Persisting the cache to browser storage is **not allowed**.

### 2.3 Cache rules (Proposed)

| Rule | Reason |
|---|---|
| Entity keys use the Relay global `id` | A stable, unique key per object |
| Connection fields use Graphcache's Relay pagination helper | Cursor pagination merges correctly |
| Payload unions are configured via the schema awareness above | `__typename` resolution for success and error members |
| Fields that contain **signed URLs** (attachments, exports) are never cached; they are requested again when needed | Signed URLs expire and are bearer credentials ([ADR-008](ADR-008-OBJECT-STORAGE.md), deferred) |
| Optimistic updates only for board moves and similar small, reversible changes | Keeps rollback of failed optimistic updates manageable |

### 2.4 Trusted documents (persisted operations)

| Element | Decision |
|---|---|
| Manifest | At build time, codegen produces a manifest that maps a hash of each operation to its document |
| Client | Sends the operation **hash**, not the document, in production |
| Server | In production, executes **only** operations whose hash is in the manifest deployed with that release. Unknown hashes and raw documents are rejected. |
| Development | Raw documents allowed, so developers can iterate |
| Deployment | The manifest must be deployed **together with** the API, so a new frontend never sends hashes the API does not know. A short overlap window, where the API accepts the previous release's manifest too, is Proposed. |
| Server implementation | A small component in `platform/graphql/`. Not a new dependency. Built in Phase 3/4. |

**Effect:** arbitrary or abusive queries cannot run in production. Depth, alias and token limits stay in place as defense in depth and for development. Introspection can stay disabled in production.

### 2.5 Prototype requirement (gate before Phase 4)

A small throw-away prototype must demonstrate, against a stub schema shaped like the proposed one:

1. Typed operations from the client preset, including a payload union mutation handled by `__typename`.
2. A Relay connection with "load more", merged correctly in Graphcache.
3. An optimistic board move that is rolled back when the server returns an error member.
4. Tenant switch: a new client is created, no data from tenant A remains visible or cached, and a response for tenant A that arrives late is not shown under tenant B.
5. Trusted documents: the manifest is produced, the server accepts a known hash and rejects an unknown one.
6. Works in Nuxt SPA mode with the pinned Nuxt version.

If the prototype fails on a point that cannot be fixed cheaply, the fallbacks are evaluated in this order: **Apollo Client for Vue**, then a **lightweight typed client without a normalized cache**. Either needs an amendment to this ADR.

## 3. Alternatives Considered

| Alternative | Assessment |
|---|---|
| **Apollo Client** (with Vue bindings) | Mature normalized cache and wide adoption. The project is React-first, and its Vue bindings and Nuxt module have historically trailed Apollo releases. Larger bundle. The first fallback. |
| **Lightweight typed client** (`$fetch` or a minimal GraphQL request library + `TypedDocumentNode`) | Smallest. No normalized cache, so optimistic board updates and pagination merging must be written by hand. This tends to push server data into Pinia, against `C-07`. |
| **Type generation at the TypeScript level without codegen** (e.g. gql.tada) | Interesting, but a younger approach. Codegen's client preset also produces the trusted-documents manifest. |

## 4. Consequences

**Advantages.** A normalized cache suited to boards and pagination; official Vue bindings; a small bundle; schema-typed operations; trusted documents remove most query-abuse risk.

**Disadvantages.** Graphcache cache-update configuration takes some learning. Its community is smaller than Apollo's. Trusted documents tie API and frontend deployments together.

## 5. Unresolved Risks

| Risk | Status |
|---|---|
| Graphcache handling of payload unions and optimistic rollbacks in real screens | **Open.** Gate: prototype §2.5. |
| Deployment coupling between the frontend build and the API manifest | **Open.** Settled with the deployment design (`OQ-09`). Overlap window Proposed. |
| Late responses after a tenant switch | **Open.** Prototype §2.5 point 4. |
