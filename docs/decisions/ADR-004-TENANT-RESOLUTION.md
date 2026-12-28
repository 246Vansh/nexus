# ADR-004: Tenant Resolution

| | |
|---|---|
| **Status** | **Accepted** (2026-12-19) for the scope in §7.5. Of the four gated exceptions in §7.2, two were decided on 2026-12-25 (error code, field marking) and user disabling is not part of Phase 2. The order relative to GraphQL parsing and validation stays **Open** until before Phase 3. |
| **Date** | 2026-12-12 (accepted by the project owner 2026-12-19, §7.5; 2026-12-24: verification phases clarified in §7.4, and the phase of tenant-scoped GraphQL handling corrected to Phase 3 in §7.2; no decision changed, the four exceptions stay Open; 2026-12-25: error code and field marking decided, user disabling not in Phase 2, slugs immutable in the MVP (§2.1, §7.2); 2026-12-24: effect of the ADR-005 A5-4 decisions checked, §2.3, no decision changed) |
| **Resolves** | `OQ-03` |
| **Related** | [SYSTEM_ARCHITECTURE](../SYSTEM_ARCHITECTURE.md) §6, [TENANT_ISOLATION](../TENANT_ISOLATION.md) §3, [ADR-003](ADR-003-AUTHENTICATION-AND-SESSIONS.md), [ADR-005](ADR-005-RLS-AND-DATABASE-SESSIONS.md) |
| **Blocks** | Phase 2 |

## 1. Context

A user can belong to several tenants (FR-P-04). Every tenant-scoped API request must identify the tenant it acts in, and the server must never trust that identification without checking it. The earlier draft proposed a URL path plus an `X-Nexus-Tenant` header carrying "slug or id". The review found that:

- Tenant slugs are immutable in the MVP (A4, project owner, 2026-12-25; originally: "can change", FR-P-06). If a later phase allows renaming, a renamed or released slug could make an in-flight request act on the wrong tenant.
- Caching tenant or membership lookups delays suspension and membership removal.
- Under RLS, the membership lookup itself needs a tenant context, so the order of operations must be defined ([ADR-005](ADR-005-RLS-AND-DATABASE-SESSIONS.md)).

## 2. Decision

> **Direction: Agreed (review, 2026-12-12)** — `X-Nexus-Tenant` with the immutable tenant UUID, membership verified on every request, fresh GraphQL client and Pinia reset on tenant switch. **Proposed:** the step-by-step details.

### 2.1 Canonical mechanism

The **only** tenant claim the API accepts is the request header:

```
X-Nexus-Tenant: <tenant UUID>
```

- The value is the tenant's **immutable `tenants.id`**. Slugs are never accepted as a tenant claim by the API.
- The **URL slug is for people only** (`/{tenantSlug}/…` in the frontend). The frontend maps slug → ID using the `myTenants` query result, which it loads after sign-in.
- An operation is **tenant-less** only if every top-level field is marked tenant-less (`me`, `myTenants`, `acceptInvitation`, `createTenant`). `/auth/*` is also tenant-less. Every other operation is **tenant-scoped**.
- **Where the classification is defined.** Each top-level field is classified in the GraphQL schema, as [SYSTEM_ARCHITECTURE](../SYSTEM_ARCHITECTURE.md) §6 and [GRAPHQL_ARCHITECTURE](../GRAPHQL_ARCHITECTURE.md) §1 (principle 3) require. A field without a tenant-less marking is tenant-scoped. The server classifies an operation from its top-level fields alone, never from the request headers. `/auth/*` endpoints are outside the GraphQL schema and are tenant-less by route. *Decided (project owner, 2026-12-25):* a tenant-less field carries a marking in the schema, which the server reads. A test checks the set of marked fields.
- Tenant-scoped operation, header missing → `TENANT_REQUIRED`.
- Tenant-scoped operation, header malformed (not a UUID) → `TENANT_NOT_FOUND`, the same as an unknown tenant.
- Tenant-less operation, header present → **rejected**, whatever its value, at §2.3 step 3, before any tenant-scoped transaction opens. The header is never silently ignored. The error code is `TENANT_HEADER_NOT_ALLOWED` (*project owner, 2026-12-25*).

### 2.2 Verification on every request

Membership is verified **on every tenant-scoped request, before the tenant-scoped transaction opens, with no cache**:

- No `tenant:slug:*` or membership cache in the MVP. A cache is **Deferred** until measurements show a need. If one is added later, it must be invalidated synchronously on membership and tenant-status changes, and that needs an ADR amendment.
- The role used for authorization comes from this check, not from the session.

### 2.3 Resolution steps

**Authentication transaction** (no tenant or user context)

1. Authenticate the session ([ADR-003](ADR-003-AUTHENTICATION-AND-SESSIONS.md)): look up `sessions` by token hash, check that it is not revoked or expired, and require `users.status = 'active'` on every request. Both are global tables with no RLS policy; column grants give `nexus_app` read access ([ADR-005](ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.3, §2.8.8.4). The **authenticated `user_id` is `sessions.user_id`** from this lookup. No header, body or variable supplies a user identity. An operation that needs a session and has no valid one, or whose user is disabled, is rejected as `UNAUTHENTICATED`.
2. Write any due session activity update (`last_seen_at`, `idle_expires_at`) and **commit**. A later rollback cannot discard it.

**Header check** (no transaction; every operation, including `/auth/*`)

3. Classify the operation (§2.1) and apply the header rules in §2.1. This step runs no query and opens no transaction:
   - Tenant-less operation **with** the header → rejected here. No further transaction opens for it, tenant-scoped or otherwise. The error code is `TENANT_HEADER_NOT_ALLOWED` (*project owner, 2026-12-25*).
   - Tenant-less operation without the header → continues in its own transaction, without tenant context.
   - Tenant-scoped operation, header missing → `TENANT_REQUIRED`; header malformed → `TENANT_NOT_FOUND`.
   - Tenant-scoped operation with a well-formed UUID → continues to step 4.

**Verification transaction** (read-only; tenant-scoped operations only)

4. Open a transaction whose context is the **claimed** `tenant_id` and the **authenticated** `user_id` from step 1 ([ADR-005](ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.2). It runs only the verification reads: the tenant, and the membership `WHERE tenant_id = :claimed AND user_id = :authenticated_user AND status = 'active'`. Both values are bound from the same server-side values used to set the context. The transaction ends with a rollback.
5. If the tenant does not exist, is not `active`, or there is no active membership → **`TENANT_NOT_FOUND`** in all three cases. The response does not reveal which case applied (`R-11`). A returned row whose `tenant_id` or `user_id` differs from the context counts as no membership.
6. Check the tenant's authentication policy against the session. The check uses only data already loaded: the tenant row read in step 4 and the session row read in step 1 (`auth_methods`, `auth_tenant_id`). It adds no database query. In the MVP there is no policy data and the check always passes. It is the hook for future SSO/MFA enforcement ([ADR-003](ADR-003-AUTHENTICATION-AND-SESSIONS.md) §2.7). If that design needs policy data outside those two rows, this step is amended.
7. Build an immutable, **verified** `TenantContext(tenant_id, membership_id, role)`.

**Tenant-scoped transaction**

8. Only now open the operation's transaction, using the verified context. Apart from the reads in step 4, **no tenant-scoped query runs before verification succeeds**. Tenant-scoped resolvers fail closed without a verified context.

The transactions run one after another, never nested. Their order relative to GraphQL parsing and validation remains Open (§7.2). Whatever that order, step 3 needs the operation's top-level fields, so it runs once the operation document is known and before step 4.

**Verification context (selected direction).** The verification transaction uses the claimed tenant and the authenticated user as context. In that transaction RLS shows every membership in the claimed tenant, so the `user_id` filter in step 4, not RLS, binds the result to the caller. A context of the user alone would let RLS bind the user, but it would need a second reviewed exception to the ORM tenant filter, and so changes to ADR-005 and TENANT_ISOLATION. It is not selected.

**Disabled users.** Disabling a user also revokes all of that user's sessions, in the same transaction as the status change. The per-request status check still applies.

**Dependency on ADR-005.** This sequence relies on ADR-005 §2.2 (context set at the start of each transaction, and not changed during one outside the reviewed helper), §2.3 (no RLS on `sessions`, `users` and `tenants`; the `tenant_isolation` and `member_self_read` policies) and §2.8.8.4 (column grants). ADR-005 §2.7 lists the authentication and verification transactions as units of work *(since 2026-12-25, A1)*. Accepting this ADR does **not** accept ADR-005. This sequence must be revisited if any of those sections changes. *Checked 2026-12-24:* the project-owner decisions for A5-4 (ADR-005 §6, point 8) change ADR-005 §2.3 and §2.8.8.4. This sequence does not change: its reads, and the session activity update in step 2 (`last_seen_at`, `idle_expires_at`), keep the grants and policies they need. The session expiry check in step 1 follows the database-clock rule in ADR-005 §2.8.6.4, requirement 7.

### 2.4 Tenant switching (frontend)

Switching tenant in the frontend:

1. Navigates to the new tenant's slug route.
2. **Creates a fresh GraphQL client and cache** for the new tenant. The previous client is discarded, not cleared ([ADR-007](ADR-007-GRAPHQL-CLIENT.md)).
3. **Resets every tenant-scoped Pinia store** to its initial state.
4. Sends the new tenant UUID in `X-Nexus-Tenant` on tenant-scoped operations from then on. Tenant-less operations are sent without the header.

Each browser tab holds its own active tenant. Two tabs can work in two different tenants without interfering.

## 3. Alternatives Considered

| Option | Why not proposed |
|---|---|
| Header with slug | Slugs are immutable only in the MVP (A4, 2026-12-25); if they could change or be reused later, a request could land in the wrong tenant |
| Subdomain per tenant | Wildcard DNS and TLS, cookie scoping across subdomains, harder local development; and it conflicts with the `__Host-` cookie and same-origin design in [ADR-003](ADR-003-AUTHENTICATION-AND-SESSIONS.md) |
| Active tenant stored in the session | Tabs interfere with each other: a write from one tab can land in the tenant selected in another. Changing it is also a state change that needs its own CSRF protection. |
| Tenant ID in every GraphQL operation's variables | Easy to forget and harder to enforce centrally than a header |

## 4. Security Implications

| Property | How it is achieved |
|---|---|
| The claim is untrusted | Verified against an active membership on every request |
| No existence oracle | Unknown, suspended and non-member tenants all return the same `TENANT_NOT_FOUND` |
| Immediate revocation | No cache: a deactivated membership, suspended tenant or disabled user takes effect on the next request |
| CSRF | `X-Nexus-Tenant` is a non-simple header, so cross-origin use triggers a preflight that same-origin deployment never grants. It complements, and does not replace, `X-Nexus-Client` ([ADR-003](ADR-003-AUTHENTICATION-AND-SESSIONS.md) §2.6). |
| Rename safety | Slugs are immutable in the MVP (A4, 2026-12-25); a later slug rename would never change which tenant a request acts on |
| Limits of RLS | RLS does **not** verify membership. It trusts the tenant ID the application sets, so a forged claim would expose that tenant's rows to any query run before verification. The membership check is the control; RLS only guards against missing tenant filters ([ADR-005](ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.3.1). |

## 5. Consequences

**Advantages.** One unambiguous mechanism; safe across tabs; no DNS or TLS work; revocation is immediate.

**Disadvantages.** Each tenant-scoped request uses three short sequential transactions and one indexed membership query. A membership change made after verification takes effect on the next request. The frontend must resolve slugs to IDs and attach the header to tenant-scoped operations only, which is centralized in the GraphQL client factory.

## 6. Unresolved Risks

| Risk | Status |
|---|---|
| Per-request membership query cost | Measured in Phase 7. Caching is **Deferred**. |
| A slug that no longer exists in an old bookmarked URL | The frontend shows "not found" and offers the tenant list. UX detail for Phase 4. |

## 7. Acceptance

### 7.1 Scope

| | Items |
|---|---|
| **Submitted for acceptance** | §2.1–§2.4, except the items in §7.2 |
| **Selected direction** | Verification transaction context: claimed tenant and authenticated user (§2.3) |
| **Open** | §7.2 |
| **Deferred** | Membership caching; SSO/MFA policy enforcement |
| **Depends on** | ADR-005 §2.2, §2.3, §2.7, §2.8.8.4 (§2.3, "Dependency on ADR-005") |

### 7.2 Open items

| Item | Decide before |
|---|---|
| Error code for an unexpected tenant header (GraphQL and `/auth/*`) | **Decided** (project owner, 2026-12-25): `TENANT_HEADER_NOT_ALLOWED` |
| Who can disable a user, and through what mechanism (`OQ-13`; `nexus_app` cannot update `users.status`) | Any user-disable feature. Not part of Phase 2 (project owner, 2026-12-25) |
| How a top-level field is marked tenant-less, and how the server reads the marking (§2.1) | **Decided** (project owner, 2026-12-25): a marking in the schema, checked by a test |
| Order of the authentication, verification and tenant-scoped transactions relative to GraphQL parsing and validation (§2.3). **Already decided, not part of this exception:** the three transactions run one after another, never nested (§2.3 steps 1–8), and step 3 runs once the operation document is known and before step 4. Only the broader ordering against parsing and validation is open | Decided and documented before Phase 3 tenant-scoped GraphQL handling |

### 7.3 Group A: criteria for accepting this ADR

1. The scope names what is accepted, open and deferred.
2. Transaction order, RLS wording, header handling and disabled users are each decided, or listed as exceptions with a gate.
3. The ADR-005 dependency is stated.
4. Every error code this ADR selects (`UNAUTHENTICATED`, `TENANT_REQUIRED`, `TENANT_NOT_FOUND`) matches [GRAPHQL_ARCHITECTURE](../GRAPHQL_ARCHITECTURE.md) §6.2. The code for an unexpected tenant header is not selected. It is a gated exception (§7.2), chosen before Phase 2 header handling, and added to §6.2 if it is new.
5. Each Group B criterion has a named phase.

### 7.4 Group B: implementation criteria (not G2 blockers)

| # | Criterion | Phase |
|---|---|---|
| 1 | Unknown, suspended, non-member and malformed claims return an identical `TENANT_NOT_FOUND` | 2 |
| 2 | A deactivated membership, suspended tenant or lowered role takes effect on the next request | 2 |
| 3 | No tenant-scoped query except the §2.3 step 4 reads runs before verification, including with a forged claim | 2 |
| 4 | A slug is never accepted as the tenant identifier. *(A4, 2026-12-25)* `nexus_app` cannot change a slug | 2 |
| 5 | A missing header, an unexpected header and a disabled user behave as §2.1 and §2.3 define | 2 |
| 6 | Two tabs work in different tenants, and no old data appears after a switch, including late responses | 4 |
| 7 | Verification uses only the session's `user_id`: a non-member claiming a tenant where another user is a member gets `TENANT_NOT_FOUND`, never that user's role | 2 |

*Verification phases (clarified by the project owner, 2026-12-24, [DEVELOPMENT_ROADMAP](../DEVELOPMENT_ROADMAP.md) §1.1, C8).* For the criteria marked 2, Phase 2 verifies the tenant-context and service-level behaviour. Phase 3 verifies the GraphQL client-facing responses, including missing-header handling and tenant-less field marking, because the GraphQL operations are built then. A criterion with a GraphQL response is fully met only after both. This changes no requirement, no decision in §2, no acceptance scope (§7.5) and no open item or gate in §7.2.

### 7.5 Acceptance record

*Accepted by the project owner on 2026-12-19 for exactly the scope below. Within that scope, this acceptance supersedes the "Proposed" labels in §2. It does not pass gate G2 and does not accept ADR-005.*

1. **Accepted:** the established decisions in §2.1–§2.4, as submitted in §7.1, including the selected verification context (§2.3).
2. **Open exceptions:** the four items in §7.2, unchanged, each to be decided by its stated gate. Acceptance selects no option for any of them. *Update, 2026-12-25: the error code and the field marking were decided separately (§7.2).*
3. **Deferred:** membership caching and SSO/MFA policy enforcement (§7.1).
4. **Dependency:** ADR-005 §2.2, §2.3, §2.7 and §2.8.8.4 (§7.1). ADR-005 was Proposed at this acceptance; those sections were accepted on 2026-12-22 (scope clarified 2026-12-24, ADR-005 §6), except the §2.7 transaction-owner mechanism, which stays Open, and the `auth_consume_token` entries of §2.8.8.4 (adoption and contract decided 2026-12-25). This sequence is revisited if any of those sections changes.
5. **Group B (§7.4):** implementation criteria, verified in their named phases. Acceptance does not mark any of them met.
