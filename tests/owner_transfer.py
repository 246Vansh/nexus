"""Canonical owner-transfer bracket (Task 2 plan s3.5.2, finding C1). No pytest imports.

A non-superuser `ALTER FUNCTION|TYPE ... OWNER TO <r>` requires <r> to hold CREATE on the
object's schema. The owner roles hold only USAGE on `nexus`, so a migration that transfers
ownership (M060, M070) grants CREATE to the new owner, transfers, revokes CREATE, and asserts
that no role other than the schema owner holds CREATE on `nexus`, all in the one transaction
`apply.py migrate` opens for the file. Any failure rolls the grant back with everything else.
`apply.check_owner_transfers` enforces the bracket statically.
"""

# Fails the migration (and so rolls back the whole file) if any role other than the schema
# owner, or PUBLIC, holds CREATE on schema nexus after the bracket. Fully qualified, because
# migrate pins search_path to pg_catalog, pg_temp.
ASSERT_NO_SCHEMA_CREATE = """DO $assert$
BEGIN
  IF EXISTS (
    SELECT 1
    FROM pg_catalog.pg_namespace n, pg_catalog.aclexplode(n.nspacl) a
    WHERE n.nspname OPERATOR(pg_catalog.=) 'nexus'
      AND a.privilege_type OPERATOR(pg_catalog.=) 'CREATE'
      AND a.grantee OPERATOR(pg_catalog.<>) n.nspowner
  ) THEN
    RAISE EXCEPTION 'temporary CREATE on schema nexus was not revoked';
  END IF;
END
$assert$;
"""


PROBE_OWNER = "nexus_mail_prepare_owner"
PROBE_TYPE = "nexus.zz_probe_result"
PROBE_FN = "nexus.zz_probe_fn()"

# Created as nexus_migrator, mirroring an M060 mail function: a SECURITY DEFINER function that
# returns a standalone composite type, EXECUTE revoked from PUBLIC and granted to nexus_mailer.
PROBE_OBJECTS = f"""CREATE TYPE {PROBE_TYPE} AS (status pg_catalog.text, n pg_catalog.int8);
CREATE FUNCTION {PROBE_FN} RETURNS {PROBE_TYPE} LANGUAGE sql SECURITY DEFINER
  SET search_path = pg_catalog, pg_temp
  AS $fn$ SELECT 'ok'::pg_catalog.text, 1::pg_catalog.int8 $fn$;
REVOKE EXECUTE ON FUNCTION {PROBE_FN} FROM PUBLIC;
GRANT EXECUTE ON FUNCTION {PROBE_FN} TO nexus_mailer;
"""


def probe_migration() -> str:
    """Probe objects plus the canonical bracket that hands both to PROBE_OWNER."""
    return PROBE_OBJECTS + bracket(PROBE_OWNER, [f"TYPE {PROBE_TYPE}", f"FUNCTION {PROBE_FN}"])


def bracket(owner: str, alters: list[str]) -> str:
    """The SQL text of one owner-transfer bracket for `owner`.

    `alters` are the object clauses, for example `FUNCTION nexus.f(uuid)` or `TYPE nexus.t`.
    """
    lines = [f"GRANT CREATE ON SCHEMA nexus TO {owner};"]
    lines += [f"ALTER {a} OWNER TO {owner};" for a in alters]
    lines.append(f"REVOKE CREATE ON SCHEMA nexus FROM {owner};")
    return "\n".join(lines) + "\n" + ASSERT_NO_SCHEMA_CREATE
