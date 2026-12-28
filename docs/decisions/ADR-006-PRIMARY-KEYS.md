# ADR-006: Primary Key Strategy

| | |
|---|---|
| **Status** | **Accepted within the verified scope of §2.2** (project owner, 2026-12-25): UUIDv7, also for `tenants.id`; the UUIDv4 fallback conditions stay in force. *Before that:* Proposed, conditional. Revision 2.1: the condition was evaluated against the proposed runtimes (§2.2.1). The Python and PostgreSQL UUIDv7 capability conditions are met; the rest of the toolchain was smoke-checked on 2026-12-22 (§2.2.1). That check alone did not accept the ADR. UUIDv7 was selected by the project owner on 2026-12-19 under §2.2. |
| **Date** | 2026-12-12 |
| **Resolves** | `OQ-16` (once the condition in §2.2 is settled) |
| **Related** | [DATABASE_DESIGN](../DATABASE_DESIGN.md) §1 and §9, [GRAPHQL_ARCHITECTURE](../GRAPHQL_ARCHITECTURE.md) §3 |
| **Blocks** | Phase 2 (the first tables) |

## 1. Context

Every table needs a primary key. IDs are exposed to clients inside opaque Relay global IDs. The expected scale (NFR-04, placeholder) is around 10 million tasks. Shared-schema tenancy puts `tenant_id` first in most indexes, but the primary-key index is on `id` alone.

`bigint` identity columns were considered earlier and are not proposed: sequential numbers are easy to enumerate, cannot be generated before insert, and would expose tenant activity volumes.

## 2. Decision

> **Direction: Agreed (review, 2026-12-12)** — UUIDv7 is preferred but stays **conditional** on runtime and dependency compatibility, with **UUIDv4 as the documented fallback**. This ADR must not be treated as approved until the condition is settled. *Settled: accepted by the project owner, 2026-12-25, within the verified scope of §2.2 (§2.2.1).*

### 2.1 Common rules (apply to either outcome)

1. Primary keys are `uuid` columns.
2. IDs are **generated in the application**, at object construction (an SQLAlchemy column `default`). The application then knows the ID before flush. That matters for composite foreign keys, outbox payloads and audit records written in the same transaction.
3. A database-side default may exist only as a fallback for manual or administrative SQL, and must produce the same UUID version.
4. **An ID is never a secret and never proof of access.** Session, invitation, verification and reset tokens are separate high-entropy random values, stored hashed ([ADR-003](ADR-003-AUTHENTICATION-AND-SESSIONS.md)). Authorization never depends on an ID being hard to guess.

### 2.2 The condition

**UUIDv7 is used if all of the following hold once `OQ-21` is answered:**

| Condition | Satisfied by |
|---|---|
| The pinned Python runtime generates UUIDv7 in the standard library | Python **3.14 or later** (`uuid.uuid7()`) |
| The database-side fallback (§2.1 rule 3) can produce UUIDv7 without an extension | PostgreSQL **18 or later** (`uuidv7()`). If the pinned PostgreSQL is older, the database-side fallback is dropped and only application-side generation is allowed. |
| The rest of the toolchain accepts the chosen Python version | SQLAlchemy, psycopg 3, Strawberry, Pydantic, Celery, Alembic, Mypy and Ruff support the pinned Python version (checked in Phase 1) |

**Otherwise, UUIDv4 is used** (`uuid.uuid4()`, available in every Python version, and `gen_random_uuid()` in PostgreSQL 13+).

Using a **third-party UUIDv7 package** on an older Python is a third option. It adds a dependency and needs separate approval under working rule 3. It is not the default.

#### 2.2.1 Evaluation against the proposed runtimes (revision 2.1)

Runtime versions proposed in [ADR-001](ADR-001-TECHNOLOGY-SELECTION.md) §2.1 (`OQ-21`): Python 3.14.11, Node.js 26 LTS, PostgreSQL 18.x, Redis 8.2.x.

| Condition | Result |
|---|---|
| Python 3.14+ (`uuid.uuid7()` in the standard library) | **Met** by Python 3.14.11 |
| PostgreSQL 18+ (`uuidv7()` for the database-side fallback) | **Met** by PostgreSQL 18.x |
| The rest of the toolchain supports the pinned Python version | **Smoke-checked at G1**, 2026-12-22 ([ADR-001](ADR-001-TECHNOLOGY-SELECTION.md) §2.1). The Mypy check is logged as `FAIL`. Whether this meets the condition is decided by the project owner with this ADR. |

**Project-owner decision (2026-12-19): UUIDv7 selected**, subject to all requirements in §2.2. UUIDv7 is generated in the application with `uuid.uuid7()`, with PostgreSQL `uuidv7()` as the only allowed database-side fallback. No third-party UUID package is needed.

The Python 3.14.11 `uuid.uuid7()` and PostgreSQL 18.7 `uuidv7()` capability checks passed in isolated G1 verification. The rest of the selected toolchain was smoke-checked on Python 3.14.11 on 2026-12-22. This decision selects the UUID version only; it does **not** accept ADR-006 as a whole.

**Fallback stays in force.** If the G1 toolchain check fails and Python is pinned below 3.14 as a result, this ADR reverts to **UUIDv4** (§2.2), unless a UUIDv7 package is separately approved. The `tenants.id` variation in §2.4 was Open until 2026-12-25; it is **not adopted**.

This evaluation did not make the ADR Accepted.

**Acceptance (project owner, 2026-12-25).** ADR-006 is accepted within the verified scope of §2.2. UUIDv7 is used for every primary key, including `tenants.id`. The fallback conditions above stay in force. The acceptance does not claim that the Mypy check of G1 passed.

### 2.3 Comparison

| | UUIDv4 | UUIDv7 |
|---|---|---|
| Primary-key B-tree inserts | Random positions, so more page splits, more write-ahead log and a colder buffer cache as tables grow | Close to the right-hand edge of the index: compact, cache-friendly |
| `(tenant_id, id)` and other tenant-leading indexes | Random within each tenant's range | Roughly time-ordered within each tenant's range |
| Information revealed | None | **Creation time to the millisecond.** For example, a tenant's ID shows when that customer signed up. |
| Unguessability | 122 random bits | Fewer random bits. Some implementations use part of the random field as a counter. Acceptable, because IDs are never secrets (§2.1 rule 4). |
| Sort order | None | Roughly creation order; usable as a cursor tie-breaker |
| Runtime support | Everywhere | Python 3.14+ / PostgreSQL 18+, otherwise a package |

### 2.4 Optional variation (not adopted; project owner, 2026-12-25)

Use UUIDv4 for `tenants.id` only, even if UUIDv7 is chosen for everything else, so tenant IDs do not reveal sign-up dates. Low cost, low benefit. Decided together with the condition.

## 3. Consequences

**If UUIDv7:** better insert performance and index locality at the planned scale; creation times are visible in IDs.

**If UUIDv4:** no information leakage and no version constraint; more index write amplification. At the placeholder scale (NFR-04) this is a performance cost, not a correctness problem, and it can be revisited with measurements (`OQ-10`).

**Either way**, the API contract does not change: global IDs are opaque and clients must not interpret them. Switching later between v4 and v7 for new rows is possible without changing existing rows, because both are `uuid` values.

## 4. Unresolved Risks

| Risk | Status |
|---|---|
| ~~`OQ-21` pins a Python version below 3.14~~ | Revision 2.1: Python 3.14.11 is proposed, so this risk applies only if the G1 check forces a downgrade |
| A dependency does not yet support Python 3.14 when Phase 1 starts | **Reduced.** No such dependency was found in the G1 smoke run of 2026-12-22. If one appears in Phase 1, either pin an earlier Python (→ UUIDv4) or wait for support. Recorded as an amendment. |
| Creation-time leakage is unacceptable for a future compliance requirement (`OQ-11`) | Revisit; §2.4 limits the most sensitive case |
