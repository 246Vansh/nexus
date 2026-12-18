# G2 Task 2: Schema, Tables and the Privilege Oracle (Implementation Plan, revision 3.4)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (the method fixed by the parent plan, §8). Steps use checkbox (`- [ ]`) syntax for tracking.

**Status (2026-12-16):** **Revision 3.4. All steps are done. Step 10 is closed by the owner's decision, with a disposition for every remaining finding (EVIDENCE §14.4). Criteria 1 to 10 are met; criterion 11 is not met as written, and the owner accepted the deviation (EVIDENCE §14.7). This is the status of Task 2, not of the whole prototype or of gate G2. The independent D2b review that §7 requires has been completed (SR-1; EVIDENCE §12.2). The other steps have been carried out, and the Task 2 checks pass at stage M020. The gate SEC-L4 (§13) is met, but it did not replace that review. §12 is the status of 2026-12-12 to 2026-12-13; EVIDENCE has the current one.**

**Revision history.** This file is not under version control (`docs/` is not a Git repository), so the history is kept here. Earlier revisions' text is not preserved separately; each entry says what changed.

| Rev | Date | Change | Prototype commits it describes |
|---|---|---|---|
| 1 | 2026-12-12 | First draft | — |
| 2 | 2026-12-12 | Owner rulings D1–D8; final corrections FC-1 (advisory lock) and FC-2 (transaction-control scanner); D-X1 | — (plan only) |
| 3 | 2026-12-12 | R3-1 to R3-4 (§10): owner-transfer bracket; `search_path` and error-output wording; provisional lookup name kept out of the lock; advisory-lock limits | `e867fa9`, plus review fixes `a033621` and `ddf23fa` |
| 3.1 | 2026-12-12 | The persistent-`CREATE` gate **SEC-L4**, mandatory before M060 (§13), with its label kept distinct from advisory-lock limitation L-4 (§3.5.3). Implementation and database-verification status (§12). Plan wording corrected after the security re-review: §3.5.2 ordering rule, §3.5.3 L-3 holder bound, §6 item 9. | none (plan only) |
| 3.4 | 2026-12-16 | L-6 fixed: the approved lookup signature is in the final-spec lock (§4.4). Step 10 closed (§11) | none (working tree) |
| 3.3 | 2026-12-16 | Owner decisions of 2026-12-16 (§10): the bracket's closing assertion is replaced by the SEC-L4 gate for M060 and M070 (§3.5.2); O-1 approved (§4.4); the criterion 11 deviation accepted (§8); Phase 2 privilege-check condition (§13). | none (plan and records only) |
| 3.2 | 2026-12-12 | §5.1: owner-approved stage-specific test selection (three M020-only tests deferred from B0 to GREEN), the 27 expected B0 failures, and the `m020_stage` guard. R2 and G rows updated. | the guard commit (§12) |

Superseded wording is not kept verbatim. Revision 3 replaced the §3.5 "Messages" rule, which used `diag.message_primary`, with the fixed-reason rule (R-L2). It replaced the §4.4 lock value `bbb60288…537a` with `8361359c…5eaf`.

- Revision 1 was drafted on 2026-12-12. Revision 2 applies the project owner's D1–D8 rulings of 2026-12-12 (§10).
- Revision 2 also applies the owner's two final corrections, FC-1 and FC-2 (§10): a transaction-level advisory lock (§3.5) and a stricter pre-execution check for transaction control (§3.5.1). It also documents D-X1 in full (§3.4.1).
- **Revision 3 (2026-12-12, after Steps 1–5):** four owner-requested corrections, R3-1 to R3-4 (§10):
  - the temporary schema-`CREATE` bracket for ownership transfers (§3.5.2), which resolves finding C1;
  - `search_path` and error-output wording brought into line with the implementation (§3.5, §3.5.1);
  - the provisional invitation-lookup name and signature removed from the final-spec lock (§4.4);
  - the advisory-lock coverage limits documented (§3.5.3).

  Steps 6–12 are still not executed.
- The database and container are unchanged.
- **Container recreation (D1) needs a separate, explicit approval at Step 6.** Approval of this plan does not grant it.
- ADR-005 remains **Proposed**.

**Goal:** Deliver the following, and close the items carried from Task 1:

- schema `nexus` and the nine prototype tables;
- a migration ledger with checksums;
- `spec/privileges.yaml`, holding the **complete final** ADR-005 §2.8.8.4 matrix with per-entry stage metadata;
- a two-directional, exhaustive catalog oracle that derives the exact expected state at every migration stage.

**Architecture:**

- The cluster-admin bootstrap (B0) is amended, and creates the `nexus` schema and the `nexus_meta` ledger schema, both owned by `nexus_migrator`.
- `scripts/apply.py migrate` applies each migration and records it in the ledger, both in one transaction.
- M010 sets the schema ACL and default privileges. M020 creates the tables.
- The oracle reads raw ACLs (with `acldefault()` for NULL ACLs) and cross-checks effective privileges with `has_*_privilege`. It compares them with the YAML entries whose stage is at or below the ledger's current stage.

**Tech stack:** unchanged from Task 1 (PostgreSQL 18.7 pinned digest, Python 3.14.10 via uv, psycopg 3.3.10, pytest 9.2.0, PyYAML 6.0.4). No new packages. `hashlib` from the standard library is used for checksums.

**Spec:**

- [ADR-005](../../decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md):
  - §2.8.8.4, the authoritative matrix;
  - §2.8.8.1–§2.8.8.3, the owner column lists;
  - §2.4, the lookup columns;
  - §2.8.5.2, the outbox constraints.
- [DATABASE_DESIGN](../../DATABASE_DESIGN.md): §1, §2, §4.1–§4.9.
- Parent plan [2026-12-12-g2-security-prototype.md](2026-12-12-g2-security-prototype.md): §2, §4, Task 2, §8.
- Task 1 evidence `prototypes/g2-db-security/EVIDENCE.md` §7, at commit `e48e079`.

## Global Constraints

The parent plan's Global Constraints apply unchanged. Those that bind this task:

- **No application-path test connects as a superuser.**
  - Oracle tests run on the `nexus_migrator` connection; the catalogs are world-readable.
  - `privileged_harness` is used only where a test must mutate privileges or `SET ROLE` to a non-login role. Each such test is listed in §4.5.
- Object names exactly as in ADR-005 §2.8.8. Ledger names: schema `nexus_meta`, table `nexus_meta.schema_migrations`.
- Application-supplied UUIDs only. **No sequences or identity columns** (this includes the ledger).
- Enumerations use `text` + `CHECK` (DATABASE_DESIGN §1).
- Migrations are plain ordered SQL files, one transaction per file, recorded atomically in the ledger. No Alembic.
- `OQ-30` placeholder: maximum attempts **8**. It is defined once in `migrations/000_constants.md` and inlined in the `mail_send_generations` `CHECK`.
- **No grant options** anywhere: every expected ACL entry has `is_grantable = false`.
- Local commits only, on the new branch `g2-task2` from `e48e079`, with the neutral identity `G2 prototype <g2-prototype@localhost>` (ruling R4). Never pushed or merged.
- `.env` is not regenerated (ruling R11). Every docker command is run by the user with sudo.

### Task 1 interfaces preserved (not modified)

| Interface | File | Status in Task 2 |
|---|---|---|
| `runtime_conn(role, autocommit=False)`: allow-list, `current_user`, `NOT rolsuper` checks | `tests/g2db.py` | Unchanged |
| `migrator_conn(autocommit=False)` | `tests/g2db.py` | Unchanged |
| `harness_conn(request)`, which needs `privileged_harness` | `tests/g2db.py` | Unchanged |
| `admin_conn(...)` and the superuser gate (`set_gate`, conftest hooks) | `tests/g2db.py`, `tests/conftest.py` | Unchanged |
| `wait_until_blocked(harness, pid, timeout=10.0)` | `tests/g2db.py` | Unchanged |
| Fixtures `runtime`, `harness`, `migrator` | `tests/conftest.py` | Unchanged |
| `apply.py bootstrap`: segments, `check_segments`, `check_passwords`, fresh-cluster refusal, SCRAM verifiers with logging suppressed, recreate hint | `scripts/apply.py` | Unchanged. Only `migrate` is rewritten. |
| `gen_env.py` and the `.env` ACL hardening | `scripts/gen_env.py` | Unchanged |

All Task 1 security-review controls remain in force. `test_roles.py`, `test_server_config.py`, `test_gen_env.py` and the existing `test_apply_unit.py` cases must stay green in every run.

## Review Focus

The failure modes most likely to make the oracle or the ledger lie, each pinned by a test (§4.5):

1. **Table-level grants hiding column-level differences.** `has_column_privilege` is true when a table-level grant exists. *Test:* `test_oracle_distinguishes_table_and_column_grants`.
2. **A tautological oracle** (empty parametrisation, wrong schema filter). *Tests:* `test_oracle_detects_unexpected_grant`, `test_oracle_detects_missing_grant`, `test_oracle_detects_grant_option`, `test_oracle_parametrisation_nonempty`.
3. **Future permissions silently dropped from the spec.** *Tests:* `test_final_spec_lock`, `test_stages_monotonic`, `test_final_stage_is_complete_matrix`.
4. **A default ACL in `IN SCHEMA` form**, which cannot revoke the PUBLIC defaults. *Tests:* `test_default_acl_revokes_public[...]`, `test_new_function_gets_no_public_execute`.
5. **A migration that commits part-way or is edited after being applied.** *Tests:* `test_failed_migration_leaves_no_trace`, `test_changed_checksum_rejected`, `test_transaction_control_in_migration_rejected`, `test_scanner_accepts_quoted_and_commented_keywords`, `test_scanner_fails_closed`.
6. **Two migrate runs interleaving,** including when the ledger does not exist yet. *Tests:* `test_advisory_lock_is_first_in_every_transaction`, `test_missing_ledger_rejected_after_lock`, `test_concurrent_ledger_change_detected`, `test_advisory_lock_serialises_runs`.

---

## 1. Items carried from Task 1

| # | Carried item (EVIDENCE §7) | Treatment | Proving test |
|---|---|---|---|
| C-1 | `CREATE SCHEMA nexus AUTHORIZATION nexus_migrator` in B0 (ruling R1) | B0 `nexus_g2` segment | `test_ownership_matches_spec`; `test_migrator_has_no_database_create` |
| C-2 | `REVOKE CONNECT ON DATABASE template0 FROM PUBLIC` (R14) | B0 `postgres` segment | `test_template0_public_connect_revoked` (ACL-based; a connect test is vacuous because `datallowconn = false`) |
| C-3 | Role settings `IN DATABASE nexus_g2` (R14) | B0. Unscoped forms removed. | `test_role_settings_scoped_to_nexus_g2`; existing `test_runtime_settings` |
| C-4 | Future `GRANT <role> TO nexus_migrator` must say `WITH INHERIT FALSE` | No such grant in Task 2. Added to the spec and security reviewer checklists. | Existing `test_memberships_exact` fails on any new membership |
| C-5 | Default privileges cover the owner roles | M010, global form, for the migrator and the five owners, functions **and** types (D6) | `test_default_acl_revokes_public[<role>-<kind>]` |
| C-6 | Deferred minors (D8) | **Remain outstanding.** Recorded in EVIDENCE §8.6. The security reviewer confirms that each is not security-relevant (§7). | — |
| C-7 | ADR-005 stays Proposed | No step edits ADR-005 or `docs/` | — |

## 2. Files

All paths are relative to `prototypes/g2-db-security/`.

| Action | Path | Responsibility |
|---|---|---|
| Modify | `bootstrap/00_cluster.sql` | C-1, C-2, C-3; `nexus_meta` schema and ledger table (§3.4) |
| Modify | `scripts/apply.py` | `migrate` rewritten around the ledger (§3.5). `bootstrap` unchanged. |
| Create | `.gitattributes` | `migrations/*.sql text eol=lf`, so checksums are stable across checkouts |
| Create | `migrations/000_constants.md` | `OQ-30` placeholders, marked *not decisions*, and the `MIGRATE_LOCK_KEY` and `MIGRATE_LOCK_TIMEOUT` values (never applied: `.md`) |
| Create | `migrations/010_schema.sql` | Schema ACL and default privileges |
| Create | `migrations/020_tables.sql` | The nine tables |
| Create | `spec/privileges.yaml` | Complete final matrix plus stage metadata |
| Create | `spec/privileges.final.sha256` | Lock over the canonical final expected state (§4.4) |
| Create | `tests/privspec.py` | Loader, stage derivation, catalog snapshot, diff, effective cross-check (no pytest imports) |
| Create | `tests/owner_transfer.py` | The canonical owner-transfer bracket and the probe objects that the tests share (§3.5.2; no pytest imports) |
| Create | `tests/test_privileges.py` | Oracle and spec-integrity tests |
| Create | `tests/test_migrations.py` | Ledger integration tests (real DB, migrator connection) |
| Modify | `tests/test_server_config.py` | C-2 and C-3 tests |
| Modify | `tests/test_apply_unit.py` | Ledger unit tests (no DB) |
| Modify | `EVIDENCE.md` | §8 Task 2 records |

Not touched: `compose.yaml`, `scripts/gen_env.py`, `.env`, `tests/g2db.py`, `tests/conftest.py`, `docs/`.

## 3. SQL and tooling changes

### 3.1 B0 amendments (`bootstrap/00_cluster.sql`)

- **`postgres` segment:**
  - add `REVOKE CONNECT, TEMPORARY ON DATABASE template0 FROM PUBLIC;`
  - change every `ALTER ROLE <r> SET …` to `ALTER ROLE <r> IN DATABASE nexus_g2 SET …`, with the same values as Task 1.
- **`nexus_g2` segment,** after the existing `REVOKE ALL ON SCHEMA public FROM PUBLIC`:
  ```
  CREATE SCHEMA nexus      AUTHORIZATION nexus_migrator;
  CREATE SCHEMA nexus_meta AUTHORIZATION nexus_migrator;
  -- Ledger created AS the migrator, so it is owned by it from birth (no ALTER OWNER step).
  SET ROLE nexus_migrator;
  CREATE TABLE nexus_meta.schema_migrations ( … §3.4 … );
  RESET ROLE;
  ```
- **Unchanged:**
  - database owner `postgres`;
  - `REVOKE ALL ON DATABASE nexus_g2 FROM PUBLIC`;
  - `CONNECT` to the four login roles;
  - the memberships, `WITH INHERIT FALSE, SET TRUE, ADMIN FALSE`;
  - `idle_in_transaction_session_timeout`;
  - no database `CREATE` for anyone.

### 3.2 M010 (`migrations/010_schema.sql`, as `nexus_migrator`)

```
REVOKE ALL ON SCHEMA nexus FROM PUBLIC;
REVOKE ALL ON SCHEMA nexus_meta FROM PUBLIC;
GRANT USAGE ON SCHEMA nexus TO nexus_app, nexus_outbox_relay, nexus_mailer,
  nexus_invitation_lookup, nexus_mail_prepare_owner, nexus_mail_token_owner,
  nexus_mail_complete_owner, nexus_token_consume_owner;
-- nexus_meta: no USAGE for anyone but its owner.
-- Global form only: IN SCHEMA can add privileges but cannot revoke built-in PUBLIC defaults.
ALTER DEFAULT PRIVILEGES FOR ROLE nexus_migrator REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
ALTER DEFAULT PRIVILEGES FOR ROLE nexus_migrator REVOKE USAGE   ON TYPES     FROM PUBLIC;
-- the same two statements FOR ROLE each of the five owner roles (C-5)
```

**Name resolution.** `migrate` runs every file with `search_path = pg_catalog, pg_temp` (§3.5). M010 and every later migration must therefore schema-qualify every object they create or reference. In M020 that means `nexus.<table>` in `CREATE TABLE`, and `REFERENCES nexus.users` and `REFERENCES nexus.tenants` in foreign keys. Built-in types and functions (`uuid`, `text`, `now()`) resolve through `pg_catalog`.

**Fallback for the owner-role statements.** If PostgreSQL 18 refuses `FOR ROLE <owner>` for a membership that is `SET TRUE, INHERIT FALSE`, the same file uses `SET ROLE <owner>; ALTER DEFAULT PRIVILEGES REVOKE …; RESET ROLE;`. The implementer records which form was needed. Neither form changes a membership.

### 3.3 M020 (`migrations/020_tables.sql`, as `nexus_migrator`)

Every table:

- `id uuid PRIMARY KEY`, with no default;
- owned by `nexus_migrator`;
- created schema-qualified, as `nexus.<table>` (§3.2, name resolution);
- **no grants** (those arrive in M050–M070);
- no RLS, triggers or functions.

Tenant-owned tables also have `UNIQUE (tenant_id, id)`. `NN` = `NOT NULL`.

| Table | Columns | Constraints and indexes |
|---|---|---|
| `tenants` (global) | `slug text NN`, `name text NN`, `status text NN`, `plan text NULL`, `settings jsonb NN DEFAULT '{}'`, `created_at timestamptz NN DEFAULT now()`, `updated_at timestamptz NN` | `UNIQUE (slug)`; `CHECK (slug ~ '^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$')`; `CHECK (status IN ('active','suspended','pending_deletion'))` |
| `users` (global) | `email text NN`, `display_name text NN`, `avatar_url text NULL`, `status text NN`, `email_verified_at timestamptz NULL`, `last_login_at timestamptz NULL`, **`created_at timestamptz NOT NULL DEFAULT now()`** (D7, §3.3.1) | `UNIQUE (email)`; `CHECK (email = lower(email))`; `CHECK (status IN ('active','disabled'))` |
| `user_credentials` (global) | `user_id uuid NN → users`, `kind text NN`, `secret_hash text NULL`, `identity_provider_id uuid NULL`, `subject text NULL`, `created_at timestamptz NN DEFAULT now()`, `last_used_at timestamptz NULL` | `CHECK (kind IN ('password','totp','webauthn','oidc','saml'))`; `UNIQUE (identity_provider_id, subject)`; partial unique `(user_id) WHERE kind = 'password'` |
| `sessions` (global) | `user_id uuid NN → users`, `token_hash bytea NN`, `created_at timestamptz NN DEFAULT now()`, `last_seen_at timestamptz NN`, `idle_expires_at timestamptz NN`, `absolute_expires_at timestamptz NN`, `auth_methods text[] NN`, `auth_tenant_id uuid NULL`, `user_agent text NULL`, `ip inet NULL`, `revoked_at timestamptz NULL` | `UNIQUE (token_hash)`; index `(user_id)` |
| `auth_tokens` (global) | `user_id uuid NN → users`, `purpose text NN`, `outbox_event_id uuid NN`, `token_hash bytea NULL`, `key_id text NN`, `created_at timestamptz NN DEFAULT now()`, `expires_at timestamptz NN`, `sent_at`, `consumed_at`, `superseded_at` (all `timestamptz NULL`) | `CHECK (purpose IN ('email_verification','password_reset'))`; `UNIQUE (outbox_event_id)` with no FK (I-2); `UNIQUE (token_hash)`; `CHECK (octet_length(token_hash) = 32)` |
| `outbox_events` (global) | `tenant_id uuid NULL` (not an FK), `event_type text NN`, `payload jsonb NN`, `created_at timestamptz NN DEFAULT now()`, `dispatched_at timestamptz NULL`, `attempts integer NN DEFAULT 0`, `last_error text NULL`, `dispatch_generation bigint NN DEFAULT 0`, `mail_lease_generation bigint NN DEFAULT 0`, `mail_lease_until timestamptz NULL`, `mail_lease_holder text NULL`, `mail_send_generations bigint[] NN DEFAULT '{}'`, `mail_completed_at timestamptz NULL`, `mail_outcome text NULL`, `mail_provider_message_id text NULL`, `mail_completed_generation bigint NULL` | `CHECK (attempts >= 0)`; `CHECK (mail_outcome IN ('sent','skipped','cancelled'))`; `CHECK (cardinality(mail_send_generations) <= 8)`; `CHECK (mail_provider_message_id ~ '^[\x21-\x7E]{1,255}$')` (I-4); partial index `(created_at) WHERE dispatched_at IS NULL` |
| `tenant_memberships` (tenant) | `tenant_id uuid NN → tenants`, `user_id uuid NN → users`, `role text NN`, `status text NN`, `joined_at timestamptz NN` | `CHECK (role IN ('owner','admin','member','guest'))`; `CHECK (status IN ('active','deactivated'))`; `UNIQUE (tenant_id, user_id)`; `UNIQUE (tenant_id, id)` |
| `invitations` (tenant) | `tenant_id uuid NN → tenants`, `email text NN`, `role text NN`, `token_hash bytea NULL`, `current_send_event_id uuid NULL`, `token_key_id text NULL`, `token_expires_at timestamptz NULL`, `invited_by_user_id uuid NN → users`, `expires_at timestamptz NN`, `accepted_at timestamptz NULL`, `revoked_at timestamptz NULL` | `CHECK (role IN ('owner','admin','member','guest'))` (I-5); `UNIQUE (token_hash)`; `CHECK (octet_length(token_hash) = 32)` (I-6); partial unique `(tenant_id, lower(email)) WHERE accepted_at IS NULL AND revoked_at IS NULL`; `UNIQUE (tenant_id, id)` |
| `tasks` (tenant) | `tenant_id uuid NN → tenants`, `title text NN`, `created_at timestamptz NN DEFAULT now()` | `UNIQUE (tenant_id, id)` |

#### 3.3.1 `users.created_at` (D7)

| Property | Value | Consistency with DATABASE_DESIGN |
|---|---|---|
| Type | `timestamptz` | §1 Timestamps convention |
| Nullability | `NOT NULL` | §1 convention |
| Default | `now()`, the transaction start time | §1 convention. The same expression as `tenants.created_at`, `user_credentials.created_at`, `sessions.created_at` and `auth_tokens.created_at`. |
| Insertion | `nexus_app` holds `INSERT (…, created_at)` (matrix, from M050), so the application may supply a value or omit the column to get the default. No role holds `UPDATE (created_at)`, so it is effectively immutable after insert. The Task 3 `users` guard may additionally forbid changes. | Matrix §2.8.8.4 `users` row |
| `updated_at` | **Not added.** The matrix grants no role `UPDATE (updated_at)` on `users`, so the column could not be maintained. | A deviation from the §1 `updated_at` convention, recorded in EVIDENCE §8.5 with a proposed DATABASE_DESIGN §4.2 amendment (add `created_at`; state that there is no `updated_at`). No `docs/` file is edited in this task. |

### 3.4 Migration ledger: design, ownership and permissions (D3)

**Placement.** The ledger lives in a separate schema `nexus_meta`, owned by `nexus_migrator` and created by B0. The migrator has no database `CREATE`, so it cannot create schemas itself.

- **Why not in `nexus`:** runtime and owner roles hold `USAGE` on `nexus`. In `nexus_meta` they cannot even resolve the name.
- **Classification:** the "every application table is global or tenant-owned" rule (DATABASE_DESIGN §2) stays exact for `nexus`. The ledger is tooling, not application data.
- **Deviation:** recorded as D-X1 (§3.4.1, and EVIDENCE §8.5), because ADR-005 lists only "the application schema" for the migrator. Where Alembic places `alembic_version` in Phase 2 is a separate, open question for that phase.

**Table** (created in B0 under `SET ROLE nexus_migrator`):

```
CREATE TABLE nexus_meta.schema_migrations (
  migration_id text        PRIMARY KEY CHECK (migration_id ~ '^[0-9]{3}_[a-z0-9_]+$'),
  checksum     bytea       NOT NULL    CHECK (octet_length(checksum) = 32),
  applied_at   timestamptz NOT NULL    DEFAULT clock_timestamp(),
  applied_by   text        NOT NULL    DEFAULT current_user
);
```

| Property | Rule |
|---|---|
| `migration_id` | The file stem, such as `010_schema`. The stage is `M` + the three-digit prefix. |
| `checksum` | SHA-256 of the file's bytes after decoding UTF-8 (strict) and normalising CRLF/CR to LF. `.gitattributes` also pins LF. |
| `applied_at` | `clock_timestamp()`, the moment of recording inside the file's transaction |
| `applied_by` | `current_user` at insert. `apply.py` never supplies it. Before applying, `migrate` asserts that `current_user = 'nexus_migrator'` and that the role is not a superuser, mirroring `runtime_conn`. |
| Owner | `nexus_migrator` (schema and table) |
| Grants | **None.** No role other than the owner holds any privilege on `nexus_meta` or the table. PUBLIC has none. This is encoded in the YAML (`since: B0` for objects, M010 for the explicit schema revoke) and checked by the oracle. |
| Integrity limit | The owner can `UPDATE` or `DELETE` ledger rows. The ledger detects accidental drift; it is **not** a defence against a malicious migrator, which already owns every object. Recorded as a residual risk. |

#### 3.4.1 D-X1: runtime-access restrictions and ADR-005 deviation

**Runtime-access restrictions.** Each restriction holds at every stage from B0 on, and each is proven by a test:

| # | Restriction | Proving test |
|---|---|---|
| X1-a | No role except `nexus_migrator` holds `USAGE` or `CREATE` on schema `nexus_meta`. This covers the three runtime roles, the five owner roles and PUBLIC. A runtime role therefore cannot resolve any name in the schema. | `test_schema_acl_matches_spec[nexus_meta]` (ACL entries and effective privileges) |
| X1-b | No role except the owner holds any table-level or column-level privilege on `nexus_meta.schema_migrations`, and none holds a grant option. | `test_ledger_acl_matches_spec` |
| X1-c | No membership gives a runtime or owner role an effective privilege on the schema or the table. The only memberships are the Task 1 `INHERIT FALSE` grants, and `test_memberships_exact` fails on any new one. | `test_ledger_acl_matches_spec` (effective check); `test_memberships_exact` |
| X1-d | A query from each runtime login role fails with SQLSTATE `42501`. | `test_runtime_roles_cannot_reach_ledger[<runtime role>]` |
| X1-e | `nexus_meta` appears in no role's `search_path` setting, so no runtime session is pointed at it. | `test_role_settings_scoped_to_nexus_g2` (extra assertion: no `nexus_*` `setconfig` entry mentions `nexus_meta`) |
| X1-f | No migration grants anything on `nexus_meta`. M010 only revokes. Grants in later tasks would show up as `unexpected` in the oracle, and the final-spec lock records `grants: {}` for the schema and the table. | `test_final_spec_lock`; `test_ledger_acl_matches_spec` at every stage |
| X1-g | The ledger stores only migration IDs, checksums, timestamps and the applying role name. It holds no tenant data, secrets or SQL text. | Code-quality and security review of the DDL (§7) |

The advisory lock key (§3.5) is **not** protected by these restrictions. Advisory locks need no privilege, so any session that can connect could take the same key and block migrations. It cannot read or change the ledger. This is an availability residual, not an integrity one. §3.5.3 gives the full coverage limits, and §6 records the residual.

**ADR-005 deviation.**

| Item | Detail |
|---|---|
| ADR-005 text | §2.8.8 gives `nexus_migrator` ownership of "the application schema" only. |
| Deviation | The prototype adds a second migrator-owned schema, `nexus_meta`, created by the cluster admin in B0. It holds one tooling table. |
| Why | The ledger must not be reachable from roles that hold `USAGE` on `nexus` (§3.4). The migrator has no database `CREATE`, so B0 must create the schema. |
| What does not change | The migrator still has no database `CREATE` and no memberships beyond Task 1. No runtime or owner role gains anything. The ADR-005 matrix for `nexus` is unchanged. |
| ADR status | ADR-005 is **not edited** (C-7) and stays Proposed. D-X1 is a prototype deviation, not a decision. |
| Proposed amendment | Recorded verbatim in EVIDENCE §8.5 for the project owner: "The migrator also owns a tooling schema (`nexus_meta`) that holds the migration ledger. No other role holds any privilege on it." |
| Open | Whether Phase 2 keeps `nexus_meta` or places Alembic's `alembic_version` elsewhere. That is decided in Phase 2, not here. |
| Reviewer | The spec-compliance and security reviewers each confirm X1-a to X1-g and the deviation record (§7). |

### 3.5 `apply.py migrate` (algorithm)

Interfaces, all in `scripts/apply.py`:

- `class MigrationError(Exception)`;
- `MIGRATE_LOCK_KEY: tuple[int, int] = (0x4E58, 0x0001)`, the advisory lock key, defined once (class `0x4E58`, "NX"; object 1, "migrate"). It is also listed in `migrations/000_constants.md`.
- `MIGRATE_LOCK_TIMEOUT: str = "5s"`, the lock wait bound, defined once and also listed in `migrations/000_constants.md`;
- `file_checksum(path: Path) -> bytes`;
- `discover(dir: Path) -> list[Path]`, which returns `NNN_*.sql` in name order and rejects duplicate prefixes;
- `scan_statements(sql_text: str) -> list[str]` (§3.5.1);
- `check_no_transaction_control(sql_text: str) -> None`, built on `scan_statements`;
- `check_owner_transfers(sql_text: str) -> None`, built on the same scanner (§3.5.2);
- `plan_pending(files: list[Path], applied: dict[str, bytes]) -> list[Path]`;
- `migrate(dir: Path = ROOT / "migrations") -> None`.

Every catalog function, relation, cast and operator that `migrate` itself uses is schema-qualified: `pg_catalog.set_config`, `pg_catalog.pg_advisory_xact_lock`, `pg_catalog.to_regclass`, `pg_catalog.pg_current_xact_id()::pg_catalog.text`, `pg_catalog.pg_roles`, `OPERATOR(pg_catalog.=)`. This applies to the identity query too. Session state such as a `search_path` left by an earlier file therefore cannot shadow any of them. The plain SQL forms used in the steps below are shorthand for these.

**Database-access order.** The only database access before the static scan is the identity check, which reads `current_user` and `rolsuper` and nothing else. It is the one explicit exception. Then the static scan (§3.5.1, §3.5.2) runs with no database access. Only after every file passes does any migration processing or ledger access start: the lock timeout, the advisory lock, the session pin, the existence check, the table lock, the read and the inserts.

**Lock timeout.** `migrate()` sets its own lock timeout on the connection it actually uses, the one returned by `g2db.migrator_conn()` inside `migrate()`. It does not rely on the caller, the role settings, `PGOPTIONS` or the server default, which is `0` (wait forever). At the start of every transaction it opens, immediately before the advisory lock, it runs `SELECT pg_catalog.set_config('lock_timeout', %s, true)` with `MIGRATE_LOCK_TIMEOUT`. The setting is transaction-local (`true`), so it is set again in each transaction, and a rollback can't silently drop it for the next one. It bounds the advisory-lock wait and the table-lock wait. A timeout raises `MigrationError("lock timeout (SQLSTATE 55P03)")`, and nothing is executed. `g2db.migrator_conn()` is unchanged (a Task 1 interface).

**Lock rule (FC-1).** Every transaction that `migrate` opens takes `SELECT pg_advisory_xact_lock(%s, %s)` with `MIGRATE_LOCK_KEY`, and takes it **before it touches the ledger in any way**: before the existence check, the table lock, the read or the insert. In the first transaction, only the identity check and the `lock_timeout` setting come before it. In every later transaction, only the `lock_timeout` setting does. The identity check comes first so that a wrong identity never holds the key. Because the lock does not depend on any table, it also serialises runs when the ledger does not exist yet. The lock is transaction-level, so `COMMIT` or `ROLLBACK` releases it. Nothing unlocks it explicitly, and no session-level advisory lock is used. What the lock does and does not cover is in §3.5.3.

**Session pin (security finding M1).** Directly after the advisory lock, every transaction runs:

1. `SET LOCAL standard_conforming_strings = on`;
2. `SET LOCAL search_path = pg_catalog, pg_temp`;
3. one check query, which must return true: `current_user` is `nexus_migrator`, `standard_conforming_strings` is `on`, and `search_path` is `pg_catalog, pg_temp`.

`SET LOCAL` lasts for the current transaction only. So a plain `SET` committed by an earlier file, `PGOPTIONS`, or a role or database setting (B0 sets the migrator's `search_path` to `nexus`) cannot carry over. Two consequences follow:

- The server lexes the file with the same `standard_conforming_strings` that the static scanner assumes.
- **Every migration runs with `search_path = pg_catalog, pg_temp`.** Unqualified names resolve only to built-ins. A file must schema-qualify every object it creates or references (`nexus.<table>`, `nexus.<type>`, `nexus.<function>(…)`). An unqualified `CREATE TABLE t` would target `pg_catalog`, and the migrator's lack of privilege there makes it fail.

If the check fails, `MigrationError("session state check failed (identity, standard_conforming_strings or search_path)")` is raised, and nothing executes. A file may still `SET` within its own transaction, and the next transaction pins again.

1. **Connect and check identity** with `g2db.migrator_conn()` (autocommit off). Assert `current_user = 'nexus_migrator'` and `NOT rolsuper`. This is the explicit database-access exception. It reads no ledger, schema or migration state.
2. **Static scan**, before any migration processing and before any ledger access: every file passes `check_no_transaction_control` (§3.5.1) and `check_owner_transfers` (§3.5.2). This step makes no database call. A failure raises `MigrationError("<migration ID>: line <n>: <fixed reason>")`, and nothing is locked, read or executed.
3. **Pre-flight transaction.** Each check raises `MigrationError` (see "Messages" below).
   1. `set_config('lock_timeout', MIGRATE_LOCK_TIMEOUT, true)`, then `pg_advisory_xact_lock(MIGRATE_LOCK_KEY)`, then the session pin and its check.
   2. `SELECT to_regclass('nexus_meta.schema_migrations')`. If it is NULL, reject with "ledger missing (run bootstrap)". The lock is already held, so two runs against a cluster without a ledger are still serialised, and neither creates anything.
   3. `LOCK TABLE nexus_meta.schema_migrations IN ACCESS EXCLUSIVE MODE`. This is kept as a second guard, and it also blocks readers during the run. Then read all rows.
   4. For every ledger row, the file must exist, and its current checksum must equal the stored checksum. Otherwise **reject the whole run** with "changed checksum" or "applied migration missing".
   5. Pending files are those not in the ledger. If any pending ID is lower than the highest applied ID, reject (out of order).
   6. `COMMIT`, which releases the lock.
4. **Per pending file, in one transaction:**
   1. `set_config('lock_timeout', MIGRATE_LOCK_TIMEOUT, true)`, then `pg_advisory_xact_lock(MIGRATE_LOCK_KEY)`. These are the first two statements. Then the session pin and its check.
   2. Re-check that the ledger exists. Re-take the table lock and re-read the ledger. Run checks 3.4 and 3.5 again on the fresh read. If the file is no longer pending, or the pending list differs from the pre-flight plan, reject with "ledger changed concurrently" and stop. This closes the gap between transactions, when the lock is not held.
   3. Record `pg_current_xact_id()`. The call assigns a transaction ID if the transaction does not have one yet.
   4. Execute the file: its whole normalised text, sent as one statement string (simple-query protocol).
   5. Assert that `pg_current_xact_id()` is unchanged. This is the **runtime backstop only**. The static check in step 2 is the primary control, and the backstop does not replace it.
   6. `INSERT INTO nexus_meta.schema_migrations (migration_id, checksum) VALUES (%s, %s)`.
   7. `COMMIT`.

   Any error means `ROLLBACK`, which removes the file's effects and the ledger row, and releases the lock. Migrate then stops; later files are not attempted.
5. **Re-run:** with no pending files and all checksums matching, migrate prints `nothing to apply` and executes nothing beyond the locks and the read.
6. **Messages** (ruling R-L2). `diag.message_primary` is **not** used, because it can echo SQL fragments or values. Every `MigrationError` carries an optional migration ID and a fixed reason. The CLI prints it as `migrate failed: <message>`. The forms are:

   | Source | Message |
   |---|---|
   | Database error while a file executes | `<ID>: migration failed, database error (SQLSTATE <code>)`, for example `030_x: migration failed, database error (SQLSTATE 22012)` |
   | Database error elsewhere in a migrate transaction (lock, pin, ledger) | `lock timeout (SQLSTATE 55P03)`, or `database error (SQLSTATE <code>)` |
   | Static scan (§3.5.1, §3.5.2) | `<ID>: line <n>: <fixed reason>`, for example `020_b: line 2: transaction control statement is not allowed` |
   | Ledger checks | `<ID>: changed checksum`, `<ID>: applied migration missing`, `<ID>: out of order (highest applied is <ID>)`, `ledger changed concurrently`, `ledger missing (run bootstrap)` |
   | Other `migrate` checks | `identity check failed: …`, `session state check failed (…)`, `<ID>: transaction ended inside migration`, `<ID>: not valid UTF-8`, file-name and duplicate-prefix errors (which name files only) |

   No message contains SQL text, values or `message_primary`.

   **Exception:** an error that is not a `MigrationError` falls through to the CLI's generic handler. It prints `migrate failed: <message_primary, or the exception type>` plus the container-recreate hint. This happens with a connection failure in `g2db.migrator_conn()` or a database error in the step 1 identity query. At that point no migration text has been sent to the server, so the message cannot echo migration SQL. The recreate hint there is misleading for `migrate` (deferred minor M-6).

#### 3.5.1 Pre-execution transaction-control check (FC-2)

`check_no_transaction_control` runs on every file, pending **and** already applied, in step 2. That is before any migration processing and before any ledger access. It makes no database call itself. The only earlier database access is the identity check in step 1, which is the explicit exception. It is the primary control. The post-execution transaction-ID check (step 4.5) is only a backstop.

**Scanner.** `scan_statements` is a single left-to-right pass over the decoded text. It follows PostgreSQL's lexical rules, with `standard_conforming_strings = on`. That is the server default, which Task 1 asserts. It is also pinned with `SET LOCAL` and checked in every migrate transaction before any file runs (§3.5, session pin), so the server lexes each file under the same rule. Outside every quoted or comment state, it recognises these constructs:

| Construct | Recognised as | Ends at |
|---|---|---|
| `--` | line comment | the next LF, or the end of the text |
| `/*` | block comment. **Nesting is counted:** every `/*` inside adds a level, and every `*/` removes one. | the `*/` that brings the level to zero |
| `'` | standard string. `''` is an escaped quote, and a backslash is an ordinary character. | the next unpaired `'` |
| `E'` or `e'`, when not preceded by an identifier character | escape string. `\` escapes the next character, including `\'` and `\\`, and `''` is also an escaped quote. | the next unpaired, unescaped `'` |
| `U&'`, `B'`, `X'` (any case), when not preceded by an identifier character | standard-string rules | as for `'` |
| `"`, and `U&"` | quoted identifier. `""` is an escaped quote. | the next unpaired `"` |
| `$tag$`, where the tag is empty or matches `[A-Za-z_\x80-￿][A-Za-z0-9_\x80-￿]*`, and the `$` is **not** preceded by an identifier character or digit | dollar-quoted body. Everything inside is opaque, including `'`, `"`, `--`, `/*`, `;` and other dollar tags with different names. | the next occurrence of the exact same `$tag$`, compared case-sensitively |
| `$` followed by a digit (`$1`) | positional parameter, not a quote | — |
| `$` after an identifier character (`a$b`) | part of the identifier, not a quote | — |
| `;` | statement separator, **only** in this top-level state | — |

Comments are replaced by a single space. Quoted strings, quoted identifiers and dollar-quoted bodies are replaced by a placeholder token. The result is a list of top-level statements, with blank statements dropped.

**Fail-closed rules.** Each of these raises `MigrationError` with the line where the construct began:

- an unterminated string, quoted identifier, dollar-quoted body or block comment;
- a `BEGIN ATOMIC` body (an SQL-standard function or procedure body). Its unquoted inner `;` cannot be split safely without a full parser, so migrations must use dollar-quoted bodies instead;
- a NUL character anywhere in the text;
- a backslash at the start of a line outside any quoted state (a `psql` meta-command such as `\c` or `\i`). The file is not run through `psql`, and such a line would hide intent.

**Rejected statements.** The first one or two keywords of each top-level statement are compared case-insensitively, after leading whitespace and comments are removed:

| First keyword(s) | Rejected because |
|---|---|
| `BEGIN`, `START` | opens a transaction block |
| `COMMIT`, `END`, `ROLLBACK`, `ABORT` | ends the transaction. This includes `COMMIT PREPARED`, `ROLLBACK PREPARED`, `ROLLBACK TO SAVEPOINT` and `END TRANSACTION`. |
| `SAVEPOINT`, `RELEASE` | savepoint control |
| `PREPARE TRANSACTION` | two-phase commit. `PREPARE <name> AS …` is allowed. |

**Not rejected statically:** `DO` blocks and `CALL` that contain `COMMIT` or `ROLLBACK` inside a body. They are legitimate statements, and their bodies are opaque by design. Inside the explicit transaction that `migrate` opens, PostgreSQL rejects them with "invalid transaction termination", SQLSTATE `2D000`. The file fails and rolls back, and `migrate` reports `<ID>: migration failed, database error (SQLSTATE 2D000)`; the server's message text is not printed (§3.5, Messages). `test_failed_migration_leaves_no_trace` covers this with a `DO` variant and asserts the SQLSTATE.

**Tests** (in `tests/test_apply_unit.py`, no DB):

| Test | Cases |
|---|---|
| `test_transaction_control_in_migration_rejected` | Each rejected form, alone and after a valid statement: `BEGIN;`, `begin work;`, `START TRANSACTION;`, `COMMIT;`, `commit prepared 'x';`, `END;`, `ROLLBACK;`, `rollback to savepoint s;`, `ABORT;`, `SAVEPOINT s;`, `RELEASE s;`, `PREPARE TRANSACTION 'x';`. Also each with a leading comment (`/* x */ COMMIT;`, `-- x` then a newline and `COMMIT;`) and with no trailing `;` at the end of the file. |
| `test_scanner_accepts_quoted_and_commented_keywords` | All accepted: `COMMIT` inside `'…'`, inside `'it''s; COMMIT'`, inside `E'\'; COMMIT; '`, inside `"COMMIT"` as an identifier, inside `$$ BEGIN … END; $$`, inside `$fn$ … COMMIT; … $fn$` that also contains `$$`, inside `-- COMMIT`, inside `/* COMMIT */` and inside nested `/* /* COMMIT */ */`. `PREPARE q AS SELECT 1;` is accepted. A `DO $$ … $$;` block is accepted. |
| `test_scanner_splits_correctly` | `SELECT ';'; COMMIT;` gives two statements and is rejected on the second. `SELECT $1` and `a$b` do not open a dollar quote. `$a$ … $A$ … $a$` ends only at the matching case. `E'\\'; COMMIT;` is rejected (the escaped backslash closes the string). `'\'; COMMIT;` under standard strings is rejected (the backslash is ordinary, so the string closes at the second quote). |
| `test_scanner_fails_closed` | Each raises with a line number and no SQL text: an unterminated `'`, `E'`, `"`, `$$`, `$tag$`, `/*`, and `/* /* */` (unbalanced nesting); a `BEGIN ATOMIC` function body; a NUL; a line starting with `\c`. |
| `test_static_check_runs_before_any_db_access` | A fake connection records calls. A file containing `COMMIT;` raises after the identity check (the only recorded statement) and before any `lock_timeout` setting, advisory lock, `to_regclass`, table lock or ledger read. |

#### 3.5.2 Ownership transfer: the temporary schema-`CREATE` bracket (R3-1, finding C1)

**Problem.** In PostgreSQL 18, a non-superuser's `ALTER FUNCTION … OWNER TO r` or `ALTER TYPE … OWNER TO r` needs three things:

- the caller owns the object;
- the caller can `SET ROLE r`;
- **`r` holds `CREATE` on the object's schema.**

The migrator meets the first two. Its owner memberships are `SET TRUE, INHERIT FALSE`. The five owner roles, however, hold only `USAGE` on `nexus` (§3.2, matrix). As planned, the M060/M070 ownership transfers and the D6 test's transfer step would therefore fail with SQLSTATE `42501`.

**Pattern.** Every migration that hands a function or type to an owner role does this, inside the one transaction that `migrate` opens for the file:

```
GRANT  CREATE ON SCHEMA nexus TO   <owner role>;
ALTER  FUNCTION nexus.<fn>(<args>) OWNER TO <owner role>;   -- and/or ALTER TYPE nexus.<type> OWNER TO <owner role>
REVOKE CREATE ON SCHEMA nexus FROM <owner role>;
DO $assert$ … RAISE EXCEPTION if any role other than the schema owner (or PUBLIC) holds CREATE on nexus … $assert$;
```

**Amendment (project owner, 2026-12-16).** M060 and M070 were applied without the closing `DO` assertion. For migrations that `scripts/apply.py migrate` applies, the **SEC-L4 gate (§13) replaces that assertion**: it runs before every commit and refuses any `CREATE` on `nexus` or `nexus_meta` held by a role other than the schema owner, PUBLIC included. The static check still requires the closing `REVOKE` (rule 5). M060 and M070 therefore stay as they are, and the database is not rebuilt. Another tool, such as `psql` or Alembic in Phase 2, has neither check, so it needs an equivalent pre-commit gate before it runs an ownership transfer. Where the text below relies on the assertion, read the gate for M060 and M070.

The exact text is `owner_transfer.bracket()` in `tests/owner_transfer.py`. Its assertion block is fully schema-qualified, because of the pinned `search_path`.

Why this leaves no persistent privilege, and no window:

- **One transaction.** The grant, the transfer, the revoke and the assertion are all in one file, so they run in one transaction (§3.5 step 4). If any statement fails, `ROLLBACK` removes the grant together with the file's other effects and the ledger row. If the revoke were missing, the assertion would fail and roll everything back.
- **No window.** Catalog changes are MVCC rows. Until `COMMIT`, no other session can see the temporary grant, and after `COMMIT` it no longer exists.
- **No user.** The owner roles are `NOLOGIN`, and only the migrator can `SET ROLE` to them. Within the bracket the static check allows only the transfers themselves, so no statement can use the temporary `CREATE`.
- **Revoke matches grant.** The migrator, as schema owner, is the grantor of the temporary grant, so the migrator's `REVOKE` removes exactly that entry.
- **Ownership persists.** Ownership does not depend on `CREATE`, and a function or type needs no `CREATE` to be executed or used. After the transfer, PostgreSQL rewrites the object's ACL with the new owner as grantor, which matches the matrix (grantor = function owner, §4.2).

**Static enforcement (`check_owner_transfers`, step 2, no database access).** On the scanner's top-level statements (comments removed, quoted constructs replaced by a placeholder), a file is rejected with `line <n>: <fixed reason>` if any of these hold:

1. A `GRANT … ON` privilege list, including one in `ALTER DEFAULT PRIVILEGES … GRANT`, contains anything outside the allow-list `SELECT`, `INSERT`, `UPDATE`, `DELETE`, `REFERENCES`, `TRIGGER`, `TRUNCATE`, `USAGE`, `EXECUTE`. Column lists are ignored. The one exception is exactly `GRANT CREATE ON SCHEMA nexus TO <r>`, with `<r>` one of the five owner roles. Using an allow-list, not a deny-list, matters here: PostgreSQL accepts a privilege spelled as a quoted identifier (`GRANT "create" ON …`), which the scanner sees only as a placeholder. Any quoted privilege, schema or role name fails closed.
2. A second bracket opens while one is open.
3. Inside a bracket, any statement other than `ALTER FUNCTION nexus.… OWNER TO <r>` or `ALTER TYPE nexus.… OWNER TO <r>` for the bracketed role. That excludes tables, other schemas, other owners, `SET ROLE` and DDL.
4. A `REVOKE CREATE ON SCHEMA nexus FROM <r>` that does not close the open bracket for the same role.
5. A bracket still open at the end of the file.
6. Any `ALTER … OWNER TO` outside a bracket whose target is not `nexus_migrator`.
7. Any `REASSIGN OWNED`.
8. Any statement containing the keyword `GRANT` with no readable `GRANT … ON` privilege list. This includes role-membership grants, which migrations never make (C-4), and it fails closed.

**Limits of the static check.** `DO` and `CALL` bodies are opaque, so dynamic SQL inside them is not checked. The run-time gate that closes this gap is SEC-L4 (§13), which is mandatory before M060. A persistent `CREATE` from any source is still caught after the fact, by the oracle's schema comparison (`test_schema_acl_matches_spec`, including effective `CREATE`) and by `test_no_persistent_create_on_schemas`, at every stage. The bracket's own assertion covers its file at run time.

**Ordering rule.** Every `GRANT`/`REVOKE` on a transferred object must come **before** its bracket. Once ownership has moved, the migrator (membership `INHERIT FALSE`) can no longer change that object's ACL. The probe follows this order.

**Scope.** Task 2 delivers the pattern, the static check and the tests only. No migration in Task 2 transfers ownership. M060 (Task 6) and M070 (Task 7) use the bracket. ADR-005 is not edited: the pattern adds no lasting privilege and stays within the §2.8.8.4 matrix. EVIDENCE §8.5 records it for the reviewers.

**Tests.**

| Test | Where | DB | Proves |
|---|---|---|---|
| `test_owner_transfer_bracket_accepted` (7 cases) | `test_apply_unit.py` | no | The canonical bracket, two consecutive brackets, case and whitespace variants, `OWNER TO nexus_migrator`, a `created_at` column grant, and commented or quoted look-alikes all pass both static checks |
| `test_owner_transfer_bracket_rejected` (29 cases) | `test_apply_unit.py` | no | Each rule 1–8 above rejects with the right line and a fixed reason that contains no SQL text or object names |
| `test_owner_transfer_check_runs_before_any_db_access` | `test_apply_unit.py` | no | An unclosed bracket fails after the identity check only. Nothing is locked, read or executed. |
| `test_owner_transfer_bracket_runs_as_one_file_transaction` | `test_apply_unit.py` | no | The whole bracket is sent once, between the ledger re-read and the ledger insert, in the file's transaction |
| `test_owner_transfer_failure_rolls_back_whole_file` | `test_apply_unit.py` | no | A failure inside the bracket ends in `rollback`, with no ledger row |
| `test_owner_transfer_requires_temporary_create` | `test_privileges.py` | yes, migrator | Negative control: without the bracket, the transfer raises SQLSTATE `42501`. Nothing remains afterwards. |
| `test_owner_transfer_bracket_transfers_ownership` | `test_privileges.py` | yes, migrator | Run the way `migrate` runs a file (static checks, lock, pin, one string). In the same transaction: the function and type are owned by `nexus_mail_prepare_owner`; no role and not PUBLIC holds `CREATE` on `nexus` or `nexus_meta`, by ACL or effectively; the schema ACLs equal their values before the test; the function ACL is exactly `nexus_mailer` `EXECUTE` with the new owner as grantor. Rolled back, with `actual_acl` unchanged. |
| `test_owner_transfer_grant_invisible_to_other_sessions` | `test_privileges.py` | yes, migrator ×2 | While the grant is open, it is visible in its own transaction and invisible to a second migrator session. After the rollback, it is gone. |
| `test_no_persistent_create_on_schemas` | `test_privileges.py` | yes, migrator | At the applied stage, no role except the schema owner, and not PUBLIC, holds `CREATE` on either schema |
| `test_failed_owner_transfer_leaves_no_trace` (2 cases) | `test_migrations.py` | yes, real `migrate()` | A bracket that fails at the transfer (`42883`), and one that fails after the revoke (`22012`), each leave no probe objects, no ledger row, no `CREATE` for the owner, and an unchanged `actual_acl` |
| `test_definer_composite_return_callable_without_type_usage` ✱ (D6) | `test_privileges.py` | yes, harness | Now transfers through the bracket. It also asserts the new owners and that no `CREATE` remains. |

#### 3.5.3 Advisory-lock coverage and limitations (R3-4)

*Labels.* L-1 to L-8 in this section are **advisory-lock limitations**. They are not the security-review findings. Review finding 4 of the revision 3 re-review (a persistent `CREATE` grant) is labelled **SEC-L4** (§13), and has nothing to do with limitation L-4 below (exact-key match).

`MIGRATE_LOCK_KEY` is a **cooperative** lock. It serialises `apply.py migrate` runs against each other. It is not a mutual-exclusion mechanism for DDL in general.

**Covered.**

- Every transaction `migrate()` opens (pre-flight and per file), from before its first ledger access to its `COMMIT` or `ROLLBACK`. This holds even when the ledger does not exist.
- The test helpers that imitate a migration file (`_run_like_migrate` and the other §3.5.2 probe tests in `test_privileges.py`), which take the key through the same `_take_lock`.

**Not covered.**

| # | Limitation | Consequence and mitigation |
|---|---|---|
| L-1 | **Other writers do not take the key.** `apply.py bootstrap` (cluster admin, B0), `privileged_harness` mutation tests (including D6), manual `psql` sessions, and any future tool such as Alembic in Phase 2 take no advisory lock. | They are not serialised against `migrate`. Concurrent DDL from them can make a migration fail, and its transaction then rolls back whole. B0 runs only on a fresh cluster, before any migration, and the harness tests always roll back. Phase 2 must adopt the same key, or its own lock, if it keeps two tools. |
| L-2 | **Released at every `COMMIT`.** The key is transaction-level. It is not held between the pre-flight transaction and the first file, or between files. | Another `migrate` can run in a gap. That is detected by the per-file ledger re-read ("ledger changed concurrently"), not by the lock. Files are applied at most once, and in order, but two concurrent runs may each apply some of the files. |
| L-3 | **No privilege is needed to take it.** Any role that can connect to `nexus_g2` (the four login roles) can take or hold `pg_advisory_xact_lock(20056, 1)` or the session-level `pg_advisory_lock(20056, 1)`, which conflicts with it. | Availability only. The holder cannot read or change the ledger or any migrated object. `migrate` stops after `MIGRATE_LOCK_TIMEOUT` with `lock timeout (SQLSTATE 55P03)`. The **waiting** `migrate` is always bounded, by `MIGRATE_LOCK_TIMEOUT`. The **holder** is not bounded. The B0 defaults (30 s `idle_in_transaction_session_timeout` for the database; a 10 s `statement_timeout` for `nexus_outbox_relay` and `nexus_mailer`; none for `nexus_app` and `nexus_migrator`) are user-settable, and any session can `SET` them to 0. A session-level lock held by a session that is idle outside a transaction has no timeout at all. An operator must find it in `pg_locks` (`locktype = 'advisory'`, `classid = 20056`, `objid = 1`, `objsubid = 2`) and end that session. |
| L-4 | **Exact-key match only.** Only the two-`int4` form with the same values conflicts. The single-`bigint` form uses a separate key space. | Unrelated advisory-lock users cannot collide by accident unless they pick `(20056, 1)`. The value is recorded once, in `migrations/000_constants.md`. |
| L-5 | **Per database.** Advisory locks are scoped to the current database. | `migrate` connects only to `nexus_g2`, so this does not matter in the prototype. |
| L-6 | **Readers are not excluded.** The oracle, the tests and runtime sessions take no key. | They see only committed state, one file at a time. Ledger readers are blocked during a file transaction by the `ACCESS EXCLUSIVE` table lock, not by the advisory key. |
| L-7 | **The file system is not covered.** `migrate` reads and checksums every file before it takes the key. | The executed text and the recorded checksum come from the same in-memory read, so an edit during a run cannot split them. The edit is caught as "changed checksum" on the next run. |
| L-8 | **Ending the holder.** A superuser `pg_terminate_backend`, or a server restart, ends the holder's transaction. | That transaction rolls back whole, and nothing is half-applied. |

## 4. The privilege oracle

### 4.1 `spec/privileges.yaml`: complete final matrix plus stage metadata (D4)

The YAML always holds the **entire final** ADR-005 §2.8.8.4 matrix (plus §2.8.8.1–§2.8.8.3 and §2.4 column lists), for every task, including grants that later tasks introduce. Stages only *filter* it. They never remove, override or add entries.

```yaml
version: 2
source: "ADR-005 rev 2.7, s2.8.8.4 (+ s2.8.8.1-3, s2.4)"
stages: [B0, M010, M020, M030, M040, M050, M060, M070, M080]   # total order; M080 = final
roles: [<the nine roles>]                                      # PUBLIC implicit, always checked
databases:
  nexus_g2:  {owner: postgres, since: B0, grants: {CONNECT: [<4 login roles>]}}
  template0: {public: [], since: B0}            # PUBLIC CONNECT/TEMPORARY must be absent
  template1: {public: [], since: B0}
  postgres:  {public: [], since: B0}
schemas:
  nexus:      {owner: nexus_migrator, since: B0,
               grants: {USAGE: {roles: [<3 runtime + 5 owners>], since: M010}}}
  nexus_meta: {owner: nexus_migrator, since: B0, grants: {}}
default_acl:                                     # global form (defaclnamespace = 0)
  - {role: nexus_migrator, kind: function, public: none, since: M010}
  - {role: nexus_migrator, kind: type,     public: none, since: M010}
  # ... the same pair for each owner role
tables:
  nexus_meta.schema_migrations: {scope: tooling, since: B0, grants: {}}
  nexus.tenants:
    scope: global
    since: M020
    grants:
      nexus_app:
        since: M050
        SELECT: {columns: [id, slug, name, status, plan, settings]}
        INSERT: {columns: [id, slug, name, status, settings, created_at, updated_at]}
        UPDATE: {columns: [name, settings, updated_at]}
      nexus_mail_prepare_owner: {since: M060, SELECT: {columns: [id, name]}}
  # ... every table, every role cell of the matrix
types:                                           # standalone composite types (mail return types)
  nexus.mail_prepare_result: {owner: nexus_mail_prepare_owner, since: M060, grants: {}}
functions:
  nexus.mail_prepare: {args: "uuid, bigint, text", owner: nexus_mail_prepare_owner,
                       security_definer: true, since: M060, grants: {EXECUTE: [nexus_mailer]}}
  # ... the invitation lookup, mail_record_token, mail_mark_sent, auth_consume_token
```

**Loader validation** (`load_privilege_spec` raises `ValueError` naming the key):

- A stage not in `stages`.
- A grant whose `since` is earlier than its object's `since`.
- Any of these keys: `until`, `revoke`, `remove`, `override`. Stages can only add.
- An unknown role or privilege.
- `TRUNCATE`, `REFERENCES`, `TRIGGER` or `MAINTAIN` granted to any role. `MAINTAIN` is the PostgreSQL 17+ table privilege.
- Any grant option.
- A column that is not listed in the table's `columns:` declaration. Each table declares its full column list, which is checked against M020 by `test_spec_columns_match_catalog`.

**Transcription choices,** each confirmed by the spec reviewer against the ADR:

| # | Matrix text | YAML |
|---|---|---|
| T-1 | `sessions` "S (all columns)" | column-level, every column listed (D5) |
| T-2 | `sessions` "I (all columns except `revoked_at`)" | column-level list |
| T-3 | Bare "S I U" or "S I U D" (`tenant_memberships`, `invitations`, `tasks`; `auth_tokens` D) | table-level |
| T-4 | `outbox_events` `nexus_app` "I, RLS, G" | table-level `INSERT` |
| T-5 | `outbox_events` relay "S (all except `payload`)", "D" | column-level `SELECT`; table-level `DELETE` |
| T-6 | `invitations` `nexus_invitation_lookup` "S (minimal columns)" | `id, tenant_id, email, role, token_hash, expires_at, accepted_at, revoked_at`. These are the §2.4 result columns, plus `token_hash` for the exact-match `WHERE` and `accepted_at` / `revoked_at` to derive the status. |
| T-7 | Owner rows "§2.8.8.1" | the exact §2.8.8.1 column lists |
| T-8 | `tasks` (provisional business row) | `nexus_app` S I U D table-level, `since: M050` |
| T-9 | Stage of each grant | runtime grants M050 (Task 4); mail functions and their owners' grants M060 (Task 6); lookup and `auth_consume_token` M070 (Task 7); schema `USAGE` M010 |

### 4.2 How the expected state is derived (exact procedure)

`privspec.applied_stage(conn) -> str`:

1. Read `migration_id` from `nexus_meta.schema_migrations`.
2. Map each to `M` + its prefix. An ID whose stage is not in `stages` raises.
3. Return the highest stage in `stages` order, or `B0` if there are no rows.

The oracle compares against the **database's actual** stage, not an assumed one.

`privspec.expected_acl(spec, stage) -> frozenset[AclEntry]`. `AclEntry` is a named tuple with these fields:

| Field | Values |
|---|---|
| `kind` | `database`, `schema`, `table`, `column`, `function`, `type`, `default_acl` |
| `object` | the object name |
| `column` | the column name, or `None` |
| `grantee` | a role name or `PUBLIC` |
| `privilege` | the privilege |
| `grantable` | `bool` |
| `grantor` | the grantor's role name |

1. Take every object whose `since ≤ stage`.
2. For each such object, take every grant entry whose `since ≤ stage`:
   - a table-level privilege becomes one `table` entry;
   - `{columns: [...]}` becomes one `column` entry per listed column.
3. Every entry has `grantable = False`. `grantor` is the object's owner: `nexus_migrator` for schemas and tables, and the function's or type's owner role for functions and types.
4. Database entries:
   - the `nexus_g2` grants;
   - for `template0`, `template1` and `postgres`, the *absence* of PUBLIC `CONNECT` and `TEMPORARY` is expressed by emitting no PUBLIC entry, and checked in the unexpected direction.
5. Each `default_acl` entry with `since ≤ stage` becomes the expected `pg_default_acl` content: an ACL that holds **only the owner's self-entry**, which is **kept explicitly**. It is one `AclEntry` with these fields:
   - `kind = default_acl`;
   - `object = "<role>/<function|type>/global"`;
   - `column = None`;
   - `grantee = <role>` and `grantor = <role>`;
   - `privilege = EXECUTE` for functions, or `USAGE` for types;
   - `grantable = False`.

   This is what PostgreSQL stores after `ALTER DEFAULT PRIVILEGES FOR ROLE <role> REVOKE … FROM PUBLIC` in the global form. For example, `{nexus_migrator=X/nexus_migrator}` for functions.

The result is a pure function of the YAML and the stage, with no database access, so it is unit-testable.

`privspec.actual_acl(conn) -> frozenset[AclEntry]` reads, on the migrator connection:

- `aclexplode(coalesce(datacl, acldefault('d', datdba)))` for `nexus_g2`, `template0`, `template1` and `postgres`;
- `aclexplode(coalesce(nspacl, acldefault('n', nspowner)))` for `nexus` and `nexus_meta`;
- `aclexplode(coalesce(relacl, acldefault('r', relowner)))` for every relation in both schemas (`relkind` in `r`, `p`, `v`, `m`, `f`, `S`). Any `S` (sequence) also fails `test_no_sequences_or_identity`.
- `aclexplode(attacl)` for every non-dropped, user column (`attnum > 0`) of those relations. A NULL `attacl` means no column entries.
- `aclexplode(coalesce(proacl, acldefault('f', proowner)))` for every function in both schemas. **A NULL `proacl` therefore appears as PUBLIC `EXECUTE`**, which is the real default.
- `aclexplode(coalesce(typacl, acldefault('T', typowner)))` for standalone types in both schemas: composite types with `relkind = 'c'`, domains, enums and ranges. Table row types and array types are excluded by a rule in §4.3.
- `aclexplode(defaclacl)` for every `pg_default_acl` row, with `defaclnamespace` recorded. Each entry becomes `kind = default_acl` with `object = "<defaclrole>/<function|type|…>/<global|schema name>"`. A non-zero namespace is therefore a different `object` and is reported as `unexpected`, because the global form is required.
- **Owner self-entry handling differs by kind:**
  - **Ordinary object ACLs** (`database`, `schema`, `table`, `column`, `function`, `type`): the owner's self-entry (grantee = grantor = owner) is **dropped**. It is implicit, and ownership is checked separately by `test_ownership_matches_spec`.
  - **`default_acl`:** the self-entry (grantee = grantor = `defaclrole`) is **retained**. It is the only content the expected default ACL holds (step 5 above), so dropping it would make the expected and actual representations disagree. A missing self-entry, such as a revoked owner default or a reset row, must also show up as `missing`.
  - The drop rule is applied by kind, never by matching grantee to grantor alone.

`privspec.diff(expected, actual) -> (missing, unexpected)` uses plain set differences on whole entries. So a wrong `grantable` flag or a wrong `grantor` shows up as one missing entry plus one unexpected entry.

**Effective cross-check.** `privspec.effective_mismatches(conn, spec, stage)`:

- **What it evaluates:** for every role in `roles` plus `public`, every table, every column, and each privilege applicable to that object kind (table: `SELECT`, `INSERT`, `UPDATE`, `DELETE`, `TRUNCATE`, `REFERENCES`, `TRIGGER`, `MAINTAIN`; column: `SELECT`, `INSERT`, `UPDATE`, `REFERENCES`), it evaluates `has_table_privilege` and `has_column_privilege`.
- **What it compares against:** the privileges implied by the direct entries for that grantee or PUBLIC. A column privilege is also implied by a table-level entry.
- **What a mismatch means:** something is reachable through a membership or another unmodelled path, and it fails the test.
- **Schemas, functions and types:** the same check applies, using `has_schema_privilege` (`USAGE`, `CREATE`), `has_function_privilege` (`EXECUTE`) and `has_type_privilege` (`USAGE`).

**Owner exclusion (all object kinds).** An owner holds every privilege on its object implicitly, whatever the ACL says, so every `has_*_privilege` call returns true for it. The effective check therefore **skips the object's own owner** for that object only:

| Object kind | Owner skipped | Read from |
|---|---|---|
| Schema | the schema owner (`nexus_migrator` for both schemas) | `pg_namespace.nspowner` |
| Table and its columns | the table owner (`nexus_migrator`) | `pg_class.relowner` |
| Function | the function owner (for example `nexus_mail_prepare_owner` from M060) | `pg_proc.proowner` |
| Standalone type | the type owner | `pg_type.typowner` |

Rules:

- The owner is read from the **catalog**, not the YAML, so a wrong owner can't hide a privilege. Whether the catalog owner equals the YAML owner is checked separately by `test_ownership_matches_spec`, which must pass for the effective results to count.
- Only the owner of *that* object is skipped. The same role is still checked on every object it does not own. For example, `nexus_mail_prepare_owner` is checked on every table, and `nexus_migrator` is checked on any function it does not own.
- PUBLIC is never skipped.
- The raw-ACL comparison is unaffected. The owner's self-entry is dropped there (§4.2, `actual_acl`), and any other entry the owner holds is still compared.
- `effective_mismatches` returns the set of `(object, owner)` pairs it skipped, so a test can assert that the exclusion set is exactly the owners.

### 4.3 Scope rules (explicit, each tested)

- Schemas in scope: `nexus` and `nexus_meta`. Any other non-system schema in `nexus_g2`, other than `public`, fails `test_no_unexpected_schemas`.
- Relations: every relation in scope must be in the YAML (`missing object`), and every YAML object at `since ≤ stage` must exist (`missing object`). Indexes are checked for ownership only, since they have no ACL.
- **Types.**
  - Standalone types are fully checked.
  - Table row types and their array types are excluded. Their access is governed by the table's privileges, and their `typacl` is recorded verbatim in EVIDENCE §8 for the security reviewer, not silently ignored.
  - Array types of standalone types are excluded on the same basis.
  - `test_type_exclusions_are_only_row_and_array_types` proves that the exclusion set is exactly those.

### 4.4 Completeness lock and monotonicity (D4 conditions)

- `spec/privileges.final.sha256` holds the SHA-256 of the canonical, sorted rendering of `expected_acl(spec, "M080")` plus the per-(role, table) entry counts.
- `test_final_spec_lock` recomputes it and compares. **Any change that removes, adds or alters a final permission fails until the lock is updated in the same commit,** which makes the change visible to the spec reviewer.
- **Provisional names (R3-3, open item O-1).** ADR-005 §2.4 fixes the invitation-lookup function's owner (`nexus_invitation_lookup`), `SECURITY DEFINER`, and `EXECUTE` for `nexus_app` only. No approved document fixes its name, its argument type, or a standalone result type. The YAML entries `nexus.invitation_lookup(bytea)` and `nexus.invitation_lookup_result` are therefore marked `name_provisional: O-1`.
  - The lock **excludes** every ACL entry on an object marked `name_provisional`.
  - For each such function **or type**, the lock adds one name-free line that keeps everything except the name and signature: `contract|<kind>|<owner>|<security_definer, functions only>|<privilege>=<grantees>, or none|grantable=False`. Today these lines are `contract|function|nexus_invitation_lookup|True|EXECUTE=nexus_app|grantable=False` and `contract|type|nexus_invitation_lookup||none|grantable=False`.
  - So renaming either object, or changing the function's argument type, does not change the lock. Changing an owner, the definer flag or any grantee does, and so does removing either marker. Marking an object provisional therefore cannot hide a permission change, only a rename.
  - The stage oracle (`expected_acl`) still uses the placeholder name at M070. Task 7 replaces it, with the owner's approval of the name.
  - **O-1 approved (project owner, 2026-12-16):** `nexus.invitation_lookup(bytea)`, returning `SETOF nexus.invitation_lookup_result`, as implemented in M070. **L-6 fixed (2026-12-16):** the two markers were removed, so the lock now holds the lookup's name, argument type and result type name like those of any other object. No object is marked today; the mechanism above and its tests stay. Current lock value: `ff563717f4044faf58633c9b23cd6d53e9b28ab079e428107b03f3b30c8123ba`. The values below are older (EVIDENCE §14.2).
  - Lock value: `8361359c07800e3a6267c317172fac2b9a2d3469ba6a1d50fc6f315d52385eaf` (previously `bbb60288…537a`). Tests: `test_final_lock_excludes_provisional_names` (9 cases) and `test_spec_rejects_bad_provisional_marker`.
- `test_stages_monotonic`: for consecutive stages, `expected_acl(stage_k) ⊆ expected_acl(stage_k+1)`. Stages only add.
- `test_final_stage_is_complete_matrix`: `expected_acl(spec, "M080")` equals the set built from *every* entry in the YAML, ignoring `since`. Nothing has a stage beyond the final one, and nothing is unreachable.

### 4.5 Tests

**`tests/test_privileges.py`.** Tests marked ✱ are `privileged_harness`. All others run on the `migrator` fixture, or with no DB.

| Test | Assertions |
|---|---|
| `test_spec_loads_and_validates` | The YAML loads. `roles` equals `g2db.ALL_ROLES`. Every table has `scope` in `global`, `tenant` or `tooling`. |
| `test_spec_rejects_bad_entries` (no DB) | Each loader rule in §4.1 raises `ValueError` naming the key: an unknown stage; a grant `since` before its object's `since`; an `until` key; `MAINTAIN` granted; a grant option; an undeclared column |
| `test_final_spec_lock` (no DB) | §4.4 |
| `test_stages_monotonic` (no DB) | §4.4 |
| `test_final_stage_is_complete_matrix` (no DB) | §4.4 |
| `test_expected_acl_stage_filtering` (no DB) | With a small fixture YAML: at M020, only object and B0/M010 entries; at M050, the runtime grants are added; at M080, everything. The exact sets are asserted. |
| `test_every_table_classified` | The tables in `nexus` equal the YAML `nexus.*` tables. Each scope is `global` or `tenant`. The scopes match DATABASE_DESIGN §2. `nexus_meta.schema_migrations` is the only `tooling` table. |
| `test_spec_columns_match_catalog` | For each table, the YAML column declaration equals the catalog's columns, by name and order |
| `test_tenant_tables_have_tenant_id_and_composite_unique` | `tenant_id uuid NOT NULL` and `UNIQUE (tenant_id, id)` on every `tenant` table |
| `test_no_sequences_or_identity` | No `relkind 'S'`, no `attidentity`, no `nextval` default, in either schema |
| `test_no_unexpected_schemas` | §4.3 |
| `test_grant_matches_spec[<grantee>-<table>]` (**90 cases**: 9 roles + PUBLIC × 9 `nexus` tables) | Over `actual_acl`, restricted to this grantee and table, and `expected_acl(spec, applied_stage(conn))` restricted the same way, it asserts `missing == ∅` and `unexpected == ∅`. This covers:<br>(a) every table-level privilege, including `TRUNCATE`, `REFERENCES`, `TRIGGER` and `MAINTAIN`;<br>(b) every column-level privilege on every column;<br>(c) `grantable` on every entry;<br>(d) the `grantor`.<br>It also asserts `effective_mismatches(…)` for that grantee and table is empty. For the `nexus_migrator` cases, which own every table, the effective part is skipped under the owner rule (§4.2) and the raw-ACL part still runs. The failure message lists every differing entry. **No case reduces to a table-level check** (D5b). |
| `test_ledger_acl_matches_spec` | The same exhaustive comparison for `nexus_meta.schema_migrations` and schema `nexus_meta`: no entry for any role or PUBLIC, and no effective privilege for any role other than the catalog owner |
| `test_schema_acl_matches_spec[nexus\|nexus_meta]` | Schema ACL entries plus effective `USAGE` and `CREATE`, for every role except the schema's catalog owner, and for PUBLIC |
| `test_database_acl_matches_spec` | `nexus_g2`: `CONNECT` for exactly the four login roles. No `TEMPORARY` or `CREATE` for anyone. No PUBLIC entry. `template0`, `template1` and `postgres` have no PUBLIC `CONNECT` or `TEMPORARY`. |
| `test_function_acl_matches_spec` | For every function in scope, plus every YAML function at `since ≤ stage`: owner, `prosecdef` and the exact `proacl` (NULL counts as PUBLIC `EXECUTE`), plus effective `EXECUTE` for every role except the function's catalog owner, and for PUBLIC. In Task 2 the expected and actual sets are both empty. An unexpected function in either schema fails. |
| `test_type_acl_matches_spec` | The same for standalone types, with effective `USAGE` (empty in Task 2) |
| `test_effective_check_excludes_only_owners` | After the full effective run at the current stage, the skipped `(object, role)` pairs returned by `effective_mismatches` equal exactly `{(o, catalog_owner(o))}` for every schema, table, function and standalone type in scope. No other role is skipped on any object, and PUBLIC never is. |
| `test_owner_exclusion_rules` (no DB) | With a fake catalog and fake `has_*_privilege` results: (a) an owner reported as holding every privilege on its own schema, table, function and type gives no mismatch; (b) the same role holding an ungranted privilege on an object it does **not** own gives a mismatch; (c) a non-owner holding an ungranted privilege gives a mismatch; (d) PUBLIC holding one gives a mismatch; (e) when the fake catalog owner differs from the YAML owner, the role skipped is the catalog owner. |
| `test_owner_exclusion_does_not_hide_wrong_owner` ✱ | In a rolled-back transaction: `ALTER TABLE nexus.tasks OWNER TO nexus_mail_prepare_owner`. `test_ownership_matches_spec`'s check reports the mismatch. The effective check skips `nexus_mail_prepare_owner` on `tasks` only, and checks `nexus_migrator` there as a non-owner. Afterwards, ownership and `actual_acl` equal their values before the test. |
| `test_type_exclusions_are_only_row_and_array_types` | §4.3 |
| `test_no_public_acl` | No PUBLIC grantee on `nexus_g2`, either schema, any table, column, function or standalone type (using the `acldefault` coalescing) |
| `test_default_acl_revokes_public[<role>-<function\|type>]` (12 cases) | A `pg_default_acl` row exists with `defaclrole = <role>`, `defaclnamespace = 0` and `defaclobjtype` `f` or `T`, whose ACL has no PUBLIC entry. No row with a non-zero namespace exists for these roles. |
| `test_default_acl_representation_matches` | At the current stage, the `default_acl`-kind subset of `expected_acl(spec, applied_stage(conn))` equals the same subset of `actual_acl(conn)` exactly: zero `missing`, zero `unexpected`. At stage M020 that is 12 entries, one per (role, `function`\|`type`). Each one has grantee = grantor = the role, privilege `EXECUTE` or `USAGE`, `grantable = False` and object suffix `/global`. Both representations contain the self-entry, which proves `actual_acl` keeps it for `default_acl`. In the same snapshot, no ordinary-kind entry has grantee = grantor = the object's catalog owner, which proves the drop rule still applies to ordinary objects. |
| `test_new_function_gets_no_public_execute` ✱ | Inside a transaction: `SET ROLE nexus_migrator`; `CREATE FUNCTION nexus.zz_probe() RETURNS int …`; assert no PUBLIC `EXECUTE` (`has_function_privilege('public', …)` is false); `ROLLBACK` in `finally`. Afterwards, `actual_acl` equals the value before the test. |
| `test_new_type_gets_no_public_usage` ✱ | The same with `CREATE TYPE nexus.zz_probe_t AS (a int)` and `has_type_privilege('public', …, 'USAGE')` |
| `test_definer_composite_return_callable_without_type_usage` ✱ (D6) | Inside one rolled-back transaction:<br>1. `SET ROLE nexus_migrator`. Run `owner_transfer.probe_migration()`. It creates `nexus.zz_probe_result AS (status text, n bigint)` and a `SECURITY DEFINER` `nexus.zz_probe_fn() RETURNS nexus.zz_probe_result` with `SET search_path = pg_catalog, pg_temp`. It revokes `EXECUTE` from PUBLIC and grants it to `nexus_mailer`. Then it transfers both objects to `nexus_mail_prepare_owner` through the temporary-`CREATE` bracket (§3.5.2), exactly as M060 will.<br>2. `RESET ROLE`.<br>3. Assert both objects are owned by `nexus_mail_prepare_owner`, and no role holds `CREATE` on `nexus`. Assert the type has **no** PUBLIC `USAGE` and `nexus_mailer` has no `USAGE` on it.<br>4. `SET ROLE nexus_mailer`.<br>5. `SELECT * FROM nexus.zz_probe_fn()` returns `('ok', 1)`.<br>6. `SELECT status FROM nexus.zz_probe_fn()` returns `'ok'`.<br>Then `ROLLBACK`. *Failure scenario:* if PostgreSQL requires `USAGE` on the return type, this test fails in Task 2, **before** any mail function exists. The fallback (grant `USAGE` on that type to `nexus_mailer` only, plus a proposed ADR amendment) then goes to the project owner for approval and is not applied silently. |
| `test_no_temp_privilege` | `TEMPORARY` on `nexus_g2` is false for all nine roles and PUBLIC |
| `test_migrator_has_no_database_create` | `CREATE` on `nexus_g2` is false for `nexus_migrator` |
| `test_ownership_matches_spec` | The owner of both schemas and of every relation in them (tables, indexes and the ledger) is `nexus_migrator`. Every function and standalone type in scope has the catalog owner its YAML entry names at the current stage. This is the separate ownership check that the effective owner exclusion (§4.2) depends on. |
| `test_users_created_at_column` | `users.created_at` is `timestamptz`, `attnotnull`, with default expression `now()` |
| `test_users_created_at_defaults_on_insert` | On the migrator connection, inside a rolled-back transaction: insert a `users` row omitting `created_at`; the value equals `now()` within the transaction. Insert a second row supplying a value; it is stored unchanged. No superuser is needed. The application-role insert is re-tested in Task 4 once `nexus_app` holds the grant. |
| `test_oracle_distinguishes_table_and_column_grants` ✱ | In a rolled-back transaction: `GRANT SELECT ON nexus.tenants TO nexus_app` (table level). `diff` against a synthetic expected set holding a column-level `SELECT` for **every** `tenants` column must report the table entry as `unexpected` and every column entry as `missing`. |
| `test_oracle_detects_unexpected_grant` ✱ | In a rolled-back transaction: `GRANT SELECT (email) ON nexus.users TO nexus_outbox_relay`. The live `diff` reports exactly that one `unexpected` entry. |
| `test_oracle_detects_missing_grant` ✱ | In a rolled-back transaction: `REVOKE USAGE ON SCHEMA nexus FROM nexus_mailer`. The live `diff` reports exactly that one `missing` entry. |
| `test_oracle_detects_grant_option` ✱ | In a rolled-back transaction, as the migrator: `GRANT USAGE ON SCHEMA nexus TO nexus_mailer WITH GRANT OPTION`. The `diff` reports a `grantable=True` entry as unexpected. |
| `test_oracle_detects_membership_privilege` ✱ | In a rolled-back transaction: `CREATE ROLE zz_probe_group`; `GRANT SELECT ON nexus.tasks TO zz_probe_group`; `GRANT zz_probe_group TO nexus_app` (default inherit). `effective_mismatches` reports `nexus_app` `SELECT` on `tasks`. |
| `test_oracle_parametrisation_nonempty` | The role × table matrix has exactly 90 cases, and `expected_acl(spec, "M080")` is non-empty |
| `test_final_lock_excludes_provisional_names` (no DB, 9 cases); `test_spec_rejects_bad_provisional_marker` (no DB) | §4.4, provisional names |
| `test_owner_transfer_requires_temporary_create`, `test_owner_transfer_bracket_transfers_ownership`, `test_owner_transfer_grant_invisible_to_other_sessions`, `test_no_persistent_create_on_schemas` | §3.5.2. These run on the migrator connection, not the harness. |

Every ✱ mutation test wraps its statements in `try … finally: ROLLBACK` and re-reads `actual_acl` afterwards, asserting it equals the value read before the test.

**`tests/test_migrations.py`.** These are integration tests on the migrator connection. They use a temporary copy of `migrations/` under pytest's `tmp_path` and never modify the real files.

| Test | Assertions | Failure scenario covered |
|---|---|---|
| `test_ledger_rows_match_files` | The rows are exactly `010_schema` and `020_tables`. Each checksum equals `file_checksum(file)`. `applied_by = 'nexus_migrator'`. `applied_at` is not NULL and is ordered by ID. | Ledger out of step with the files |
| `test_migrate_rerun_is_noop` | `migrate()` prints `nothing to apply`. The ledger rows (including `applied_at`) and `actual_acl` are unchanged. | Double application |
| `test_changed_checksum_rejected` | Copy the files and append a comment to the copy of `010_schema.sql`. `migrate(tmp)` raises `MigrationError` naming `010_schema` and "checksum". The ledger and `actual_acl` are unchanged. | An edited applied migration |
| `test_applied_migration_missing_rejected` | A copy without `010_schema.sql` raises "applied migration missing". Nothing changes. | Deleted history |
| `test_out_of_order_rejected` | A copy with an added `015_late.sql` raises "out of order". Nothing changes, and `015` is not executed. | Late insertion |
| `test_failed_migration_leaves_no_trace` | A copy with an added `999_fail.sql` (`CREATE TABLE nexus.zz_fail (id uuid); SELECT 1/0;`) raises `MigrationError`. Then `nexus.zz_fail` does not exist, there is no ledger row `999_fail`, and `actual_acl` is unchanged. A second variant, `999_do_commit.sql` (`CREATE TABLE nexus.zz_fail (id uuid); DO $$ BEGIN COMMIT; END $$;`), passes the static check, fails at runtime with "invalid transaction termination", and leaves no trace either. | Non-atomic apply; transaction control hidden in a body |
| `test_ledger_lock_serialises_runs` | Connection A (migrator) takes `LOCK … ACCESS EXCLUSIVE` on the ledger in an open transaction, without taking the advisory lock. `migrate()` is called with no timeout argument and no session setup. It uses its own connection, gets the advisory lock, and then times out on the table lock within the same bound as below. It raises `MigrationError("lock timeout")` and changes nothing. Then A rolls back. | Concurrent migrators; the table-lock guard |
| `test_advisory_lock_serialises_runs` | **Precondition:** a fresh `g2db.migrator_conn()` reports `SHOW lock_timeout` = `0`, which proves that no role, database or server setting supplies the bound. Connection A (migrator) runs `pg_advisory_xact_lock(MIGRATE_LOCK_KEY)` in an open transaction and touches nothing else. `migrate()` is then called **as-is**: no timeout argument, no `SET` by the test, no `PGOPTIONS`, so the only bound is the one it sets on its own connection. A watcher on A polls `pg_stat_activity`, and it must see the migrate backend (a `nexus_migrator` session other than A) waiting with `wait_event_type = 'Lock'`, `wait_event = 'advisory'`, before any ledger read. `migrate()` raises `MigrationError("lock timeout")` after between `MIGRATE_LOCK_TIMEOUT` and `MIGRATE_LOCK_TIMEOUT` + 3 s. That proves the timeout took effect on the real migration connection, rather than an infinite wait or an early failure. The ledger and `actual_acl` are unchanged. Then A rolls back, and a further `migrate()` prints `nothing to apply`. | Concurrent migrators, independent of the ledger table; the timeout is migrate's own |
| `test_failed_owner_transfer_leaves_no_trace` (2 cases) | §3.5.2. Through the real `migrate()`, a bracket that fails during the transfer, and one that fails after the revoke, leave no objects, no ledger row and no `CREATE`, with `actual_acl` unchanged. | Temporary grant left behind by a failed migration |
| `test_runtime_roles_cannot_reach_ledger[<runtime role>]` | `has_schema_privilege(role, 'nexus_meta', 'USAGE')` is false. `SELECT 1 FROM nexus_meta.schema_migrations` on the role's `runtime` connection raises SQLSTATE `42501`. | Ledger exposure (X1-d) |

**`tests/test_apply_unit.py`** additions (no DB):

| Test | Assertions |
|---|---|
| `test_checksum_normalises_line_endings` | LF, CRLF and CR versions of the same text give the same checksum. A one-byte content change gives a different one. Invalid UTF-8 raises. |
| `test_discover_orders_and_rejects_duplicates` | Name order. `.md` ignored. Two `010_*` files raise. |
| `test_plan_pending_after_applied` | Applied `{010}` with files `010` and `020` gives `[020]`. Applied with all files gives `[]`. |
| `test_plan_rejects_changed_missing_out_of_order` | Each case raises `MigrationError` with the right reason |
| `test_transaction_control_in_migration_rejected`, `test_scanner_accepts_quoted_and_commented_keywords`, `test_scanner_splits_correctly`, `test_scanner_fails_closed`, `test_static_check_runs_before_any_db_access` | §3.5.1 |
| `test_advisory_lock_is_first_in_every_transaction` | A fake connection records statements per transaction. In the pre-flight transaction and in every per-file transaction, `pg_advisory_xact_lock` with `MIGRATE_LOCK_KEY` comes before any `to_regclass`, `LOCK TABLE`, ledger `SELECT`, file execution or ledger `INSERT`. It is immediately preceded by `set_config('lock_timeout', MIGRATE_LOCK_TIMEOUT, true)`, and only the identity check (first transaction only) may come before that. No `pg_advisory_lock` (session-level) or `pg_advisory_unlock` call appears. |
| `test_migrate_sets_own_lock_timeout` | The fake connection is the one `migrate()` obtains from a patched `g2db.migrator_conn`. Every transaction on it contains the transaction-local `set_config('lock_timeout', …, true)` call with `MIGRATE_LOCK_TIMEOUT`. No other connection is opened, and the caller passes no timeout. A fake `55P03` raised by the advisory lock becomes `MigrationError("lock timeout")`, followed by `rollback`, with nothing executed. |
| `test_missing_ledger_rejected_after_lock` | The fake `to_regclass` returns NULL. `MigrationError("ledger missing (run bootstrap)")` is raised. The advisory lock was taken first, no file was executed, nothing was created, and `rollback` was called. |
| `test_concurrent_ledger_change_detected` | The fake ledger read in the per-file transaction includes the file being applied, or a higher ID. `MigrationError("ledger changed concurrently")` is raised before the file executes, and `rollback` is called. |
| `test_failure_rolls_back_file_and_ledger` | A fake connection raises during execution: `rollback` is called, no ledger insert is committed, later files are not attempted, and the printed output contains no SQL text |
| `test_xact_id_change_detected` | A fake connection whose `pg_current_xact_id()` changes across execution causes `MigrationError("transaction ended inside migration")` and a rollback |
| `test_migrate_refuses_wrong_identity` | A fake connection reporting `current_user = 'postgres'` or `rolsuper = true` raises before anything is read or executed |
| The five owner-transfer unit tests | §3.5.2 |

**`tests/test_server_config.py`** additions (✱, like the existing file):

| Test | Assertions |
|---|---|
| `test_template0_public_connect_revoked` | No PUBLIC `CONNECT` or `TEMPORARY` in `template0`'s `datacl` |
| `test_role_settings_scoped_to_nexus_g2` | Every `pg_db_role_setting` row for a `nexus_*` role has `setdatabase` equal to the `nexus_g2` OID. No row has `setdatabase = 0`. The four login roles each have a row with the Task 1 values. No `setconfig` entry mentions `nexus_meta` (X1-e). |

## 5. RED → GREEN sequence

Each run is recorded in `EVIDENCE.md` §8 before the next step's code (parent §8 rule 1).

| Phase | Cluster state | Command | Expected (recorded) |
|---|---|---|---|
| **R1: RED** | Current Task 1 cluster, untouched | `uv run pytest -q -W error -rA` | The Task 1 tests pass (96). The no-DB unit tests fail, with `NotImplementedError` from the signature stubs. The DB-backed new tests fail or error for named reasons only: schema `nexus` or `nexus_meta` missing; `template0` PUBLIC `CONNECT` present; unscoped settings; no tables; no default ACL. Any other reason stops the task. |
| **U: unit GREEN** | Unchanged | `uv run pytest -q -W error tests/test_apply_unit.py` plus the no-DB `test_privileges.py` tests | Pass |
| **B: rebuild** | Only after the **separate D1 approval**. The user recreates the container and the controller runs `apply.py bootstrap`. | `uv run python scripts/apply.py bootstrap` | `bootstrap applied` |
| **R2: intermediate** | B0 only, ledger empty, stage `B0` | `uv run pytest -q -W error -rA` with the three M020-only tests deselected (§5.1) | C-1, C-2 and C-3 tests pass. The ledger ACL tests pass at stage B0. Exactly the 27 failures in §5.1, each for its listed missing prerequisite. The Task 1 tests pass. |
| **M: migrate** | Stage `B0` → `M020` | `uv run python scripts/apply.py migrate`, run twice | `applied 010_schema`, `applied 020_tables`; then `nothing to apply` |
| **G: GREEN** | Stage `M020` | `uv run pytest -q -W error -rA`: the **complete** suite, with nothing deselected, so the three deferred tests run | All pass, including the three deferred tests. The count is recorded (96 + the new tests). |
| **L: log check** | — | The user runs `reconcile-harness.sh` | `neither=0`, `FATAL_during_startup=0` (the rebuilt container's log starts empty) |

### 5.1 Stage-specific test selection (owner decision, 2026-12-12, revision 3.2)

**Decision.** The project owner approved this on 2026-12-12, after Step 7. R2 at B0 ran with the three tests below deselected, recorded in EVIDENCE §8.2. GREEN runs everything.

**Deferred from B0 to GREEN.** These three `tests/test_migrations.py` tests depend on M020:

| Test | Why it cannot run at B0 |
|---|---|
| `test_changed_checksum_rejected` | It appends to the temporary copy of `010_schema.sql`. At B0 that file does not exist, so the copy would hold only a comment-only `010_schema`, and `migrate()` would **commit** it to the ledger. The real M010 would then be rejected as "changed checksum". |
| `test_out_of_order_rejected` | With an empty ledger, `015_late` is not out of order, so `migrate()` would **commit** it, leaving `nexus.zz_late` and a ledger row. |
| `test_carried_over_session_state_cannot_split_a_migration` | `900_scs_off` would be committed to the ledger before the exploit file fails. Its cleanup deletes the row, but that is still an unnecessary write. |

**Guard.** The three tests are protected against persistent changes. Each carries the fixture `m020_stage` in `tests/test_migrations.py`:

- **Before the test body:** the ledger must contain `010_schema` and `020_tables`, and must equal the set of real `migrations/*.sql` files with matching checksums. The temporary copy then holds no pending real file, so `migrate()` rejects before executing anything. Otherwise the test **fails** with "requires stage M020 or later…" before `migrate()` is called. It fails rather than skips, so it can never pass silently at GREEN.
- **After the test body:** the real migration files must be byte-for-byte unchanged.
- **Files:** every test writes only to a copy under pytest's `tmp_path`, never to `migrations/`.
- **Ledger:** each test also asserts that the ledger and `actual_acl` are unchanged (`_state`).

**Expected B0 failures (27).** Each failure is tied to a prerequisite that M010 or M020 provides:

| Test(s) | Count | Missing prerequisite |
|---|---|---|
| `test_default_acl_revokes_public[<role>-<function\|type>]` | 12 | M010 default ACLs |
| `test_new_function_gets_no_public_execute`, `test_new_type_gets_no_public_usage` | 2 | M010 default ACLs |
| `test_definer_composite_return_callable_without_type_usage` (D6) | 1 | M010 default ACLs. Until then, PUBLIC (and so `nexus_mailer`) holds type `USAGE`. |
| `test_oracle_detects_missing_grant` | 1 | M010 schema `USAGE` for `nexus_mailer` |
| `test_every_table_classified`, `test_spec_columns_match_catalog`, `test_tenant_tables_have_tenant_id_and_composite_unique`, `test_users_created_at_column`, `test_users_created_at_defaults_on_insert` | 5 | M020 tables |
| `test_owner_exclusion_does_not_hide_wrong_owner`, `test_oracle_distinguishes_table_and_column_grants`, `test_oracle_detects_unexpected_grant`, `test_oracle_detects_membership_privilege` | 4 | M020 tables (`UndefinedTable`) |
| `test_ledger_rows_match_files` | 1 | M010 and M020 applied |
| `test_applied_migration_missing_rejected` | 1 | The `010_schema.sql` file. Without it the test errors before `migrate()` is called. |

Any other B0 failure, or any of these failing for a different reason, stops the task.

## 6. Security considerations

1. **The rebuild needs a separate approval.** The procedure is `down` (tmpfs is discarded), `up` with the same `.env`, then `bootstrap`. The pasted output must never include `docker inspect` or `compose config` (accepted risk F5).
2. **Migrator authority.** No database `CREATE`. It owns `nexus` and `nexus_meta` only. M010 and M020 contain no `GRANT <role>` and no grant outside the schema-`USAGE` list. The C-4 checklist applies.
3. **No privilege before guards.** M020 grants nothing. At stage M020 the oracle treats any runtime table grant as `unexpected`. The parent ordering (guards M030 before grants M050–M070) is enforced by the stage metadata.
4. **Default privileges** use the global form for the migrator and all five owners, for functions and types.
5. **Ledger.**
   - Only the migrator can reach it, which is proven both ways.
   - Application and ledger insert are atomic.
   - An edited, missing or out-of-order migration is rejected before anything executes.
   - Transaction control inside a migration is rejected by the pre-execution scanner (§3.5.1), which fails closed. The transaction-ID check at runtime is a backstop only.
   - Every migrate transaction takes the advisory lock before touching the ledger, so runs are serialised even when the ledger does not exist.
   - Runtime and owner roles cannot reach `nexus_meta` (D-X1, X1-a to X1-g).
   - **Residual:** the ledger is not tamper-proof against the migrator itself (§3.4).
   - **Residual (availability only):** advisory locks need no privilege, so any session that can connect could take `MIGRATE_LOCK_KEY` and block migrations. A session-level holder that is idle outside a transaction can block them indefinitely, until an operator ends that session. The holder cannot read or change the ledger or any migrated object. `migrate()` bounds its own wait, setting `MIGRATE_LOCK_TIMEOUT` on its own connection in every transaction (§3.5), and fails with `lock timeout (SQLSTATE 55P03)`.
   - **Coverage:** the key serialises `migrate` runs only. Bootstrap, harness tests, manual sessions and other tools do not take it, and it is released between files. The full list is §3.5.3, L-1 to L-8.
   - **Session state:** every migrate transaction pins `standard_conforming_strings = on` and `search_path = pg_catalog, pg_temp`, and verifies them, before touching the ledger (§3.5).
9. **Ownership transfers** (§3.5.2). An owner role holds `CREATE` on `nexus` only inside the single migration transaction that transfers ownership to it. The grant is never visible outside that transaction. A failure anywhere rolls it back. Two controls prevent a persistent `CREATE`: the static check, which runs before any database access, and the bracket's own in-transaction assertion, which only covers files that include it. The oracle's schema comparison at every stage only **detects** one, after the fact, in the test run. It does not stop the commit, and `DO`/`EXECUTE` bodies are opaque to the static check. A gate inside `migrate`, which runs the same assertion after every file and before the ledger insert, is **mandatory before M060**: security finding SEC-L4, §13. It is not implemented yet.
6. **Harness use** is limited to the ✱ tests. Every mutation is rolled back in `finally`, and the absence of residue is re-verified.
7. **Logging.** No new statement carries a secret. Ledger rows hold checksums and IDs only.
8. **Interpretations and deviations** (I-1 to I-6, T-1 to T-9, D-X1 and the D7 `updated_at` deviation) are recorded in EVIDENCE §8.5 for the spec reviewer and the Task 9 reviewer.

## 7. Independent review requirements

These are unchanged from the parent plan §8, plus D2b.

| Reviewer | Fresh | Given | Checks | Gate |
|---|---|---|---|---|
| Implementer (D2) | yes, not the Task 1 implementer | This plan, the spec sections, the Task 1 interfaces | — | DONE with the R1, U, R2, M and G records |
| Spec-compliance reviewer | yes | ADR-005 §2.8.8.1–§2.8.8.4 and §2.4, DATABASE_DESIGN §1, §2, §4, the YAML, the lock, M020 | Every matrix cell against the YAML, line by line, **including future-stage entries**; T-1 to T-9; I-1 to I-6; D7; C-4 checklist | Must approve the YAML and the lock. After that, the YAML is the oracle. |
| Code-quality reviewer | yes | The diff `e48e079..HEAD` | The oracle derivation (§4.2) and Review Focus 1–5; ledger algorithm; test isolation; no superuser in unmarked tests; Task 1 interfaces unchanged | Approve or fix round |
| Security reviewer (D2b) | yes, Opus, **no implementer reasoning** | The B0 diff, M010, the `apply.py` diff, the ledger DDL, the test results | Rebuild safety; default ACL form; migrator database privileges; settings scoping; ledger ownership, permissions, atomicity and checksum handling; harness mutations rolled back; no secret in output. **Also confirms that each D8 deferred item is not security-relevant.** If one is, it is pulled into Task 2. | No open High or Medium finding |

Each fix round goes back to the implementer, with a scoped re-review and a `-W error` re-run.

## 8. Acceptance criteria for Task 2

1. C-1 to C-5 are each proven by their named test. C-6 is recorded as outstanding with security relevance confirmed absent. C-7 is unchanged.
2. The GREEN run (`-W error`) passes in full. The Task 1 tests (96) are still included, and the count is recorded.
3. The R1 and R2 records list per-test reasons, with no unexpected failure reason.
4. At stage M020, all 90 role/table cases, the ledger, schema, database, function, type and default-ACL comparisons report zero `missing` and zero `unexpected`, including grant options, grantors and effective privileges.
5. The mutation tests prove that the oracle detects:
   - an unexpected grant;
   - a missing grant;
   - a table-level grant where a column-level one is expected;
   - a grant option;
   - a membership-derived privilege.
6. The completeness lock, monotonicity and final-stage completeness tests pass. The spec reviewer has approved the full final matrix in the YAML.
7. Ledger: atomic apply, a no-op re-run, and rejection of changed, missing and out-of-order migrations and of transaction control, all proven. Only the migrator can reach the ledger (X1-a to X1-g). The advisory lock is the first ledger-related statement in every migrate transaction, and it serialises runs with and without a ledger (FC-1). The scanner tests in §3.5.1 pass, including the fail-closed cases (FC-2).
8. `test_definer_composite_return_callable_without_type_usage` passes, or its failure has been escalated to the project owner. The §3.5.2 owner-transfer tests pass. They show that the transfer succeeds through the bracket, fails without it (`42501`), and leaves no `CREATE` for any role, whether the transaction commits or fails.
9. The code-quality, spec and security reviewers approve with no open High or Medium findings.
10. `reconcile-harness.sh` shows `neither=0`.
11. ADR-005 is unchanged and Proposed. No Task 3 file exists. Commits are on `g2-task2` only, with the neutral identity, and nothing is pushed.
    *Deviation accepted by the project owner, 2026-12-16: the 11 commits with a personal Git identity, and the Task 3 to 8 files in the working tree (EVIDENCE §12.6). Commit history and hashes are preserved.*

## 9. Dependencies

- Task 1 approved (`e48e079`).
- **Separate approval of the container recreation (D1)** before Step 6. The user runs the commands with sudo.
- The user runs `reconcile-harness.sh` after GREEN.
- ADR-005 rev 2.7 text, unchanged.
- **Task 6 (M060) is blocked by gate SEC-L4 (§13)** until the gate is implemented, tested and independently reviewed.
- Task 3 consumes:
  - `privspec` (`load_privilege_spec`, `applied_stage`, `expected_acl`, `actual_acl`, `diff`, `effective_mismatches`);
  - `apply.py migrate` and the ledger;
  - the YAML stage list.

## 10. Project-owner rulings applied (2026-12-12)

| # | Ruling | Where applied |
|---|---|---|
| D1 | Fresh-container approach approved; **recreation needs separate approval** | Status; §5 phase B; Step 6; §9 |
| D2 | Fresh implementer | §7 |
| D2b | Independent security reviewer | §7 |
| D3 | **Changed:** a dedicated ledger table (ID, checksum, applied timestamp, applying role), with atomic apply and record, a no-op re-run, and changed checksums rejected | §3.4, §3.5, §4.5 `test_migrations.py`, unit tests |
| D4 | Approved with conditions: the complete final matrix is preserved, stage metadata gives exact per-stage expectations, and future permissions cannot disappear | §4.1, §4.2, §4.4; lock, monotonicity and completeness tests |
| D5 | Column-by-column grants | T-1, T-2 |
| D5b | 90 role/table cases, each exhaustive (column privileges, grant options, grantor, unexpected entries, effective privileges) | §4.5 `test_grant_matches_spec` |
| D6 | PUBLIC `USAGE` revoked on types, with tests proving that definer functions returning composite types remain callable | §3.2; `test_new_type_gets_no_public_usage`; `test_definer_composite_return_callable_without_type_usage`; Task 6 repeats it for the real functions |
| D7 | `users.created_at` specified | §3.3.1; two tests |
| D8 | Minors deferred, recorded, and security relevance confirmed absent | C-6; §7 security reviewer; EVIDENCE §8.6 |

**Interpretations** (recorded, no approval needed):

- **I-1:** email `event_type` values are the purpose names. No `CHECK` on `event_type`.
- **I-2:** no FK on `auth_tokens.outbox_event_id`.
- **I-3:** the slug blocklist is application-level.
- **I-4:** "printable ASCII" means `0x21`–`0x7E`.
- **I-5:** the invitation `role` uses the membership set.
- **I-6:** a 32-byte `CHECK` on `invitations.token_hash`.

**Final corrections (2026-12-12):**

| # | Correction | Where applied |
|---|---|---|
| FC-1 | A PostgreSQL transaction-level advisory lock, taken before any migration processing, including before the ledger exists | §3.5 lock rule and steps 3–4; `test_advisory_lock_is_first_in_every_transaction`, `test_missing_ledger_rejected_after_lock`, `test_concurrent_ledger_change_detected`, `test_advisory_lock_serialises_runs`; §6 residual |
| FC-2 | A stronger pre-execution check for transaction control that handles comments, quoted strings and dollar-quoted bodies, and fails closed. The post-execution check is kept as a backstop only. | §3.5.1; five scanner tests; the `DO` variant of `test_failed_migration_leaves_no_trace` |

**Revision 3 corrections (2026-12-12, requested by the project owner after Steps 1–5):**

| # | Correction | Where applied |
|---|---|---|
| R3-1 | The temporary schema-`CREATE` grant-and-revoke bracket for function and type ownership transfers, within one migration transaction, rolled back on failure, with tests proving the transfer and no persistent `CREATE` (finding C1 / I-1) | §3.5.2; `apply.check_owner_transfers`; `tests/owner_transfer.py`; §4.5 rows; §6 item 9 |
| R3-2 | The `search_path` and error-output wording matches the implementation: the session pin (security finding M1) and the fixed-reason messages (ruling R-L2) | §3.2 and §3.3 name resolution; §3.5 session pin and Messages; §3.5.1 |
| R3-3 | The provisional `nexus.invitation_lookup(bytea)` name and signature are removed from the final-spec lock. Only the ADR-005 §2.4 contract is locked. | §4.4; `spec/privileges.yaml` `name_provisional: O-1`; new lock value |
| R3-4 | The advisory-lock coverage limits are documented | §3.5.3; §3.4.1; §6 item 5 |

ADR-005 was not edited by these corrections and stays Proposed.

**Owner decisions of 2026-12-16** (full record: EVIDENCE §13.1):

| Item | Decision | Where applied |
|---|---|---|
| Criterion 11 | Deviation accepted; history and hashes preserved | §8 |
| SR-3, A-4 | Accepted for this prototype. Phase 2 must check privileges before commit | §13 |
| A-3 | Accepted: the prototype database is disposable | EVIDENCE §13.1 |
| L-6 | Deferred until O-1 is resolved; then approved for fixing on the same day, and fixed | §4.4 |
| M060 and M070 assertion | Replaced by the SEC-L4 gate; no rebuild | §3.5.2 |
| `track_functions` | Deferred to Phase 2, with its monitoring | EVIDENCE §13.1 |
| `mail_prepare` lease order | ADR-005 §2.8.4.3 amended to the implemented order | ADR-005 |
| O-1 | `nexus.invitation_lookup(bytea)` approved as implemented | §4.4 |

**D-X1:** the ledger lives in schema `nexus_meta`. The runtime-access restrictions (X1-a to X1-g) and the ADR-005 deviation record are in §3.4.1.

**Outstanding items carried (D8), not done in Task 2:**

1. Eager migrator fixture.
2. Weak POSIX `--force` test.
3. Wide-scope fixture finalizers under the item gate state.
4. Private `_gate_open` read in conftest.
5. Walrus readability in `apply.py`.

## 11. Task steps

### Task 2: Schema, tables, ledger and privilege oracle

**Files:** see §2. **Interfaces:** consumes the Task 1 table above, unchanged. Produces §9's list.

- [x] **Step 1: Branch.** `git switch -c g2-task2 e48e079`.
- [x] **Step 2: Write the tests, the YAML, the lock and the stubs.**
  - All tests in §4.5.
  - `spec/privileges.yaml` (complete final matrix) and `spec/privileges.final.sha256`.
  - `migrations/000_constants.md` and `.gitattributes`.
  - Stubs that raise `NotImplementedError` for every new `privspec` and `apply.py` function.
- [x] **Step 3: R1 run.** Record EVIDENCE §8.1. Commit `test: Task 2 RED`. *(`3e0cb60`)*
- [x] **Step 4: Implement `tests/privspec.py` and the `apply.py` ledger functions.** Run phase U (no DB) until it passes, and record it. Commit. *(`1d0d268`; fix round 1 `880cbe7`; R3 `e867fa9`, `a033621`, `ddf23fa`)*
- [x] **Step 5: Amend B0** (§3.1). Commit `feat: B0 Task 2 amendments and ledger`. *(`7192d29`; written, not yet applied to any cluster)*
- [x] **Step 6: Stop.** *(Done 2026-12-12: EVIDENCE §8.2.)* The controller asks the project owner for the **separate container-recreation approval (D1)**. Only after that approval does it supply the commands. The user runs them and pastes the output: healthy, digest unchanged, tmpfs, `127.0.0.1:55432`. Then `uv run python scripts/apply.py bootstrap`.
- [x] **Step 7: R2 run.** Record EVIDENCE §8.2. *(Done 2026-12-12; raw output: `evidence/task2-acceptance/03-r2-stage-b0.txt`.)*
- [x] **Step 8: Write M010 and M020.** Run `apply.py migrate` twice and record the output. Commit `feat: M010 M020`. *Done: `4513463`. M010 uses `FOR ROLE nexus_migrator` for the migrator and the §3.2 `SET ROLE` fallback for the five owners (`FOR ROLE <owner>` gave 42501). An independent pre-apply review approved it. Run 1 applied both files; run 2 printed `nothing to apply`. EVIDENCE §8.2.1. Guard commit for §5.1: `a09d98a`.*
- [x] **Step 9: GREEN run.** Record EVIDENCE §8.3 with the count. Commit `test: Task 2 GREEN`. *Done: `3c4332f`, committed as `docs: Step 9 GREEN record (433 passed)`. The complete suite ran with `-W error`: 433 passed, 0 failed, 0 skipped. The migration checksums were unchanged and the oracle diff was empty.*
- [x] **Step 10: Reviews** (§7), with fix rounds as needed. *Round 1 done 2026-12-13, **not approved**: EVIDENCE §8.7, commit `05baaae`. Open Medium: SC-1 (the lock does not bind owner, definer, `since` or object existence), CQ-1 and CQ-2 (the oracle's completeness and grantee filter), CQ-3 (the `m020_stage` guard is too narrow), SR-1 (the database was unreachable, so the live catalog comparison was not run). L-3, L-6 and L-7 are confirmed Low. SEC-L4 is confirmed unimplemented (M060 gate). No fix round has been started.* ***Open as of 2026-12-15:** the text before this describes round 1 only. SC-1, CQ-1, CQ-2 and CQ-3 were fixed afterwards (EVIDENCE §8.8), and SEC-L4 was implemented (§13). SR-1 is not closed: the project owner decided that the live M020 catalog review (EVIDENCE §8.10) is supplemental evidence, not the independent D2b review. This step stays open until a genuinely independent reviewer completes that review (EVIDENCE §11.4).* ***2026-12-16:** that review is completed, with 0 missing and 0 unexpected at stage M020 and no open High or Medium (EVIDENCE §12.2). The box stays unticked until the project owner closes the step and rules on the remaining Lows (EVIDENCE §12.5; decisions so far: §13.1).* ***Closed 2026-12-16** by the project owner's decision, on the condition that every remaining Low has a disposition, a rationale and any Phase 2 condition: EVIDENCE §14.4 and §14.5.*
- [x] **Step 11: The user runs `reconcile-harness.sh`.** Record EVIDENCE §8.4. *Done 2026-12-15 by the controller, read-only and as approved: EVIDENCE §8.14. The script's own count, `neither=0`, is in EVIDENCE §12.3.*
- [x] **Step 12: Final evidence.** *(EVIDENCE §8.13 to §8.15; not committed, the user commits.)* Interpretations, deviations and D-X1 in §8.5; outstanding D8 items in §8.6. Commit `docs: Task 2 evidence`. **Stop at the Task 2 checkpoint.** Task 3 is not started.

## 12. Implementation and verification status (revision 3.1, 2026-12-12)

All commits are local, on branch `g2-task2` in `prototypes/g2-db-security`, with the identity `G2 prototype <g2-prototype@localhost>`. Nothing is pushed.

| Commit | Content | Verified without a database | Verified on a database |
|---|---|---|---|
| `3e0cb60` | Task 2 RED: tests, YAML, placeholder lock, stubs | R1 recorded (EVIDENCE §8.1) | R1 ran against the **Task 1** cluster only |
| `1d0d268` | `privspec`, the ledger and `migrate` (phase U) | 140 passed (EVIDENCE §8.1.1) | — |
| `7192d29` | B0 amendments: `nexus` and `nexus_meta` schemas, ledger, C-2, C-3 | Interim spec, quality and security reviews (no High or Medium) | **Not applied:** it needs the Step 6 rebuild |
| `880cbe7` | Fix round 1: session pin (M1), fixed-reason errors (R-L2) | 145 passed (EVIDENCE §8.1.3) | — |
| `e867fa9` | R3-1 bracket and `check_owner_transfers`; R3-3 provisional lookup; R3 documentation pointers | Unit tests; independent security re-review | — |
| `a033621` | Review fixes: privilege allow-list (High), contract lines for provisional types (Medium); lock `8361359c…5eaf` | 198 passed; covered by the same independent re-review, which saw it before it was committed | — |
| `ddf23fa` | Fail-closed rule for a `GRANT` without a readable privilege list | 200 passed (`test_apply_unit` 167, `test_gen_env` 6, no-DB `test_privileges` 27) | — |
| `a23049a` | EVIDENCE: `ddf23fa` review recorded | — | — |
| `419e779` | Rule 8 coverage tests (test-only) | 202 passed (`test_apply_unit` 169) | — |

**Confirmed implementation details:**

- `migrate` sends each file's whole text as one statement inside one transaction. Before running the file, the transaction runs the lock timeout, the advisory lock, the session pin and its check, and the ledger re-read. After the file, it checks the transaction ID and inserts the ledger row, then commits (§3.5).
- The static checks (§3.5.1, §3.5.2 rules 1–8) run before any database access other than the identity check.
- `tests/owner_transfer.py` holds the canonical bracket. The D6 test and the §3.5.2 database tests use it.
- `spec/privileges.yaml` marks the lookup function and type `name_provisional: O-1`. The final-spec lock (`8361359c…5eaf`) holds name-free contract lines for them.
- **Step 8 done (`4513463`).** `migrations/` holds `010_schema.sql` and `020_tables.sql`, and the database is at stage M020. Neither file contains an ownership transfer or a `DO` block: the static scanners pass, and the pre-apply review confirmed it. The final review happens at Step 10. **GREEN passed** at Step 9 (`3c4332f`): 433 passed, nothing deselected.

**Outstanding database verification.** None of the following has run. They all need the Step 6 rebuild (separate D1 approval), then Steps 7–9:

- B0 as amended (`7192d29`): R2.
- Every DB-backed test added in Task 2 (R2, then GREEN). That covers `test_privileges.py` (oracle, mutation, D6) and `test_migrations.py` (ledger, locks, session-state exploits).
- The R3-1 database tests:
  - `test_owner_transfer_requires_temporary_create`;
  - `test_owner_transfer_bracket_transfers_ownership`;
  - `test_owner_transfer_grant_invisible_to_other_sessions`;
  - `test_no_persistent_create_on_schemas`;
  - `test_failed_owner_transfer_leaves_no_trace` (2 cases);
  - the D6 test in its bracket form.
- The M010 default-ACL statement form (§3.2 fallback). It has not been tested.

Until these pass, rollback-on-failure and the "no persistent `CREATE`" property are shown only with the fake connection and by review.

**Review status:**

- Interim spec, quality and security reviews of Steps 1–5: done.
- Independent security re-review of R3 (`e867fa9`, plus the state committed as `a033621`): done, no open High or Medium.
- Independent focused review of `ddf23fa`: done 2026-12-12, **no open High or Medium**. It left one Low (the `quoted-create-odd-spacing` case does not exercise the new rule; add a commented, multi-line role-grant case) and two Info notes (a misleading reason for `REVOKE GRANT OPTION FOR`; `WITH GRANT OPTION` is caught by the oracle, not statically). Recorded in EVIDENCE §8.1.4.
- Rule 8 coverage, `419e779` (test-only, 202 no-DB tests pass): independent focused review done 2026-12-12, **no open High or Medium**. One optional Low and three Info notes, recorded in EVIDENCE §8.1.4.
- The full §7 reviews (Step 10): round 1 done 2026-12-13, not approved (EVIDENCE §8.7, `05baaae`). The fix round and the live re-review are pending, with the database restored.

**Open Low findings** from the R3 re-review, each recorded with the reason it is safe to defer:

- L-3: `OWNER TO` is only caught at the end of a statement.
- L-6: the provisional contract line has no argument count. *(Fixed 2026-12-16, §4.4.)*
- L-7: Unicode case-folding in role and privilege matching.
- `ddf23fa` review Low (one of its new test cases did not exercise rule 8): **closed** by `419e779`.
- `419e779` review Low (optional): the mutant's second check covers only the unclosed-bracket rule. Add an allow-list case.
- SEC-L4 was finding 4. It is now the §13 gate.

## 13. Gate SEC-L4: run-time persistent-`CREATE` check (mandatory before M060)

**Label.** SEC-L4 is finding 4 of the independent security re-review of revision 3. It is not advisory-lock limitation L-4 in §3.5.3.

**Finding.** No control blocks, before commit, a migration that leaves a persistent `CREATE` on `nexus` or `nexus_meta`:

- the static check cannot see inside `DO` or `EXECUTE` bodies;
- the bracket's own assertion only covers files that include it;
- the oracle only detects the grant after the commit.

A runtime role with `CREATE` on `nexus` (whose `search_path` is `nexus`) could create objects there that shadow other names. That affects privilege boundaries and migration integrity.

**Status (2026-12-15): all four conditions met** (EVIDENCE §8.13), with one Medium risk accepted by the project owner. As built, the gate runs after the ledger `INSERT` and a READ ONLY seal, not before the `INSERT` as condition 1 says, so that ledger triggers and defaults cannot act after it. Files are now sent one statement at a time over the extended protocol, which replaces the simple-query wording in §3.5.

**Gate.** **M060 (Task 6) must not be written into `migrations/`, or applied, until all four conditions hold:**

1. **Implementation.** In `apply.py` `_migrate`, after the file executes and the transaction-ID check, and **before** the ledger `INSERT`, `migrate` runs its own fully schema-qualified check. Any grantee other than the schema owner, PUBLIC included, that holds `CREATE` on `nexus` or `nexus_meta` (by ACL entry) makes it raise `MigrationError("<ID>: schema CREATE held after migration")`. The message has a fixed reason and no values, and the transaction rolls back. The check applies to every file, not only files with a bracket.
2. **Unit tests (no DB, fake connection).** The order of statements is file → transaction-ID check → CREATE check → ledger insert. A positive result causes a rollback, no ledger row and no later file. The message contains no SQL text or identifiers.
3. **Database tests** (run after the Step 6 rebuild), through the real `migrate()` on a temporary copy of `migrations/`:
   - a file that commits a `CREATE` through a `DO` block with `EXECUTE 'GRANT CREATE ON SCHEMA nexus TO nexus_app'` is rejected, and leaves no grant, no ledger row and an unchanged `actual_acl`;
   - the same for `nexus_meta`;
   - a correct bracket still applies cleanly. That case must roll back or be cleaned up so the database ends as it began. If it cannot be rolled back, it runs only inside a rolled-back transaction that imitates `migrate`.
4. **Independent security review** of the gate's diff and tests. A fresh Opus reviewer, given no implementer reasoning, finds no open High or Medium.

**Phase 2 condition (project owner, 2026-12-16; SR-3 and A-4).** This gate checks schema `CREATE` only. Other bad grants, and planted functions, are found by the oracle after the commit. That is accepted for this prototype. In Phase 2, the migration process **must** compare the privileges with the specification inside the migration transaction, before commit, and roll back on any difference.

**Timing.** The gate may be implemented in Task 2 (with Step 10 or later) or at the start of Task 6, but it must be complete before any M060 file exists. Its status is recorded in EVIDENCE and in this section. Until then, Task 6 is blocked (§9).
