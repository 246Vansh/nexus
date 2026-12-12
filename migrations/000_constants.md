# Migration constants (never applied: `.md`)

`scripts/apply.py migrate` applies only `NNN_*.sql` files. This file documents values that
are defined once and inlined or referenced elsewhere. Task 2 plan §3.5 and Global Constraints.

## Placeholders: **not decisions**

| Name | Value | Used in | Status |
|---|---|---|---|
| `OQ-30` maximum mail attempts | **8** | `migrations/020_tables.sql`: `CHECK (cardinality(mail_send_generations) <= 8)` on `nexus.outbox_events` | Placeholder for the open question `OQ-30`. Not a decision; changing it is a new migration. |

## Migrate tooling constants

Defined once in `scripts/apply.py`; listed here so the values are reviewable next to the migrations.

| Name | Value | Meaning |
|---|---|---|
| `MIGRATE_LOCK_KEY` | `(0x4E58, 0x0001)` = `(20056, 1)` | `pg_advisory_xact_lock` key: class `0x4E58` ("NX"), object 1 ("migrate"). Taken first in every migrate transaction (FC-1). Cooperative: it serialises `migrate` runs only, is released at every commit, and needs no privilege to take (plan §3.5.3, L-1 to L-8). |
| `MIGRATE_LOCK_TIMEOUT` | `5s` | Transaction-local `lock_timeout` that `migrate()` sets on its own connection at the start of every transaction. Bounds the advisory-lock and ledger table-lock waits. |

## Ownership transfers (plan §3.5.2)

A migration that hands a function or type to an owner role wraps the transfer in a temporary
schema-`CREATE` bracket, all in the file's one transaction:

```
GRANT CREATE ON SCHEMA nexus TO <owner role>;
ALTER FUNCTION nexus.<fn>(<args>) OWNER TO <owner role>;   -- and/or ALTER TYPE nexus.<type> ...
REVOKE CREATE ON SCHEMA nexus FROM <owner role>;
DO $assert$ ... $assert$;   -- no role but the schema owner holds CREATE on nexus
```

Canonical text: `tests/owner_transfer.py` (`bracket()`). `apply.check_owner_transfers` rejects any
other `CREATE` grant, any ownership change outside a bracket, and an unclosed bracket.
