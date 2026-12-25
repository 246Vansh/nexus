"""Creates the Nexus roles and schemas, or checks that they are as specified.

Run by the cluster administrator (a superuser) before the migrations. The connection comes from the
usual PG* variables; the four role passwords from NEXUS_APP_PASSWORD, NEXUS_OUTBOX_RELAY_PASSWORD,
NEXUS_MAILER_PASSWORD and NEXUS_MIGRATOR_PASSWORD.

- No Nexus role or schema exists: runs cluster.sql, sets the passwords, checks, then commits.
- Otherwise: only checks. Any difference is reported and nothing is changed. That includes a
  password that does not match: it is never reset.
"""

import base64
import hashlib
import hmac
import os
import re
import sys
from collections import Counter
from pathlib import Path
from typing import LiteralString

import psycopg
from psycopg import sql

DATABASE = "nexus"
SCHEMAS = ("nexus", "nexus_meta")
LOGIN_ROLES = ("nexus_app", "nexus_outbox_relay", "nexus_mailer", "nexus_migrator")
OWNER_ROLES = (
    "nexus_invitation_lookup",
    "nexus_mail_prepare_owner",
    "nexus_mail_token_owner",
    "nexus_mail_complete_owner",
    "nexus_token_consume_owner",
    "nexus_outbox_complete_owner",
    "nexus_outbox_fail_owner",
    "nexus_mail_fail_owner",
    "nexus_security_event_owner",
)
ROLES = LOGIN_ROLES + OWNER_ROLES
TIMEOUTS = {
    "nexus_app": ("5s", "3s"),
    "nexus_outbox_relay": ("30s", "5s"),
    "nexus_mailer": ("30s", "5s"),
}

EXPECTED = Counter(
    [
        *(f"role {role}: login, inherit, password" for role in LOGIN_ROLES),
        *(f"role {role}: no special attribute" for role in OWNER_ROLES),
        *(
            f"membership: nexus_migrator in {role}, inherit false, set true, admin false"
            for role in OWNER_ROLES
        ),
        *(f"database {DATABASE}: {role} has CONNECT" for role in LOGIN_ROLES),
        *(
            f"setting for {role} in {DATABASE}: {name}={value}"
            for role, values in TIMEOUTS.items()
            for name, value in zip(("statement_timeout", "lock_timeout"), values, strict=True)
        ),
        *(f"schema {schema}: owner nexus_migrator" for schema in SCHEMAS),
        *(
            f"schema {schema}: nexus_migrator has {privilege}"
            for schema in SCHEMAS
            for privilege in ("USAGE", "CREATE")
        ),
        "server: idle_in_transaction_session_timeout is 60000 ms for the whole cluster",
    ]
)

# One line of text for each fact that EXPECTED covers, and for everything that must not exist.
# OIDs from 16384 belong to objects created after initdb.
OBSERVED: LiteralString = r"""
WITH nexus_role AS (
    SELECT * FROM pg_authid
    WHERE rolname = ANY (%(roles)s) OR (rolname LIKE 'nexus\_%%' AND rolname <> current_user)
), grantee AS (
    SELECT oid, rolname AS name FROM pg_authid UNION ALL SELECT 0, 'PUBLIC'
), version_table AS (
    -- The Phase 1 table in `public` is left alone; the one in `nexus_meta` is checked below.
    SELECT c.*, n.nspname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE c.relname = 'alembic_version' AND c.relkind = 'r'
      AND n.nspname IN ('public', 'nexus_meta')
), object (classid, objid) AS (
    SELECT 'pg_class'::regclass, oid FROM pg_class
        WHERE relkind NOT IN ('i', 'I', 't') AND relpersistence <> 't'
          AND oid NOT IN (SELECT oid FROM version_table)
    UNION ALL SELECT 'pg_type'::regclass, t.oid FROM pg_type t
        WHERE t.typrelid = 0
          AND NOT EXISTS (SELECT FROM pg_type e WHERE e.typarray = t.oid AND e.typrelid <> 0)
    UNION ALL SELECT 'pg_trigger'::regclass, oid FROM pg_trigger WHERE NOT tgisinternal
    UNION ALL SELECT 'pg_am'::regclass, oid FROM pg_am
    UNION ALL SELECT 'pg_amop'::regclass, oid FROM pg_amop
    UNION ALL SELECT 'pg_amproc'::regclass, oid FROM pg_amproc
    UNION ALL SELECT 'pg_cast'::regclass, oid FROM pg_cast
    UNION ALL SELECT 'pg_collation'::regclass, oid FROM pg_collation
    UNION ALL SELECT 'pg_conversion'::regclass, oid FROM pg_conversion
    UNION ALL SELECT 'pg_default_acl'::regclass, oid FROM pg_default_acl
    UNION ALL SELECT 'pg_event_trigger'::regclass, oid FROM pg_event_trigger
    UNION ALL SELECT 'pg_extension'::regclass, oid FROM pg_extension
    UNION ALL SELECT 'pg_foreign_data_wrapper'::regclass, oid FROM pg_foreign_data_wrapper
    UNION ALL SELECT 'pg_foreign_server'::regclass, oid FROM pg_foreign_server
    UNION ALL SELECT 'pg_language'::regclass, oid FROM pg_language
    UNION ALL SELECT 'pg_largeobject'::regclass, oid FROM pg_largeobject_metadata
    UNION ALL SELECT 'pg_opclass'::regclass, oid FROM pg_opclass
    UNION ALL SELECT 'pg_operator'::regclass, oid FROM pg_operator
    UNION ALL SELECT 'pg_opfamily'::regclass, oid FROM pg_opfamily
    UNION ALL SELECT 'pg_policy'::regclass, oid FROM pg_policy
    UNION ALL SELECT 'pg_proc'::regclass, oid FROM pg_proc
    UNION ALL SELECT 'pg_publication'::regclass, oid FROM pg_publication
    UNION ALL SELECT 'pg_rewrite'::regclass, oid FROM pg_rewrite
    UNION ALL SELECT 'pg_statistic_ext'::regclass, oid FROM pg_statistic_ext
    UNION ALL SELECT 'pg_transform'::regclass, oid FROM pg_transform
    UNION ALL SELECT 'pg_ts_config'::regclass, oid FROM pg_ts_config
    UNION ALL SELECT 'pg_ts_dict'::regclass, oid FROM pg_ts_dict
    UNION ALL SELECT 'pg_ts_parser'::regclass, oid FROM pg_ts_parser
    UNION ALL SELECT 'pg_ts_template'::regclass, oid FROM pg_ts_template
    UNION ALL SELECT 'pg_subscription'::regclass, oid FROM pg_subscription
        WHERE subdbid = (SELECT oid FROM pg_database WHERE datname = current_database())
), built_in (kind, classid, objid, objsubid, acl) AS (
    SELECT 'r'::"char", 'pg_class'::regclass, oid, 0, relacl FROM pg_class
    UNION ALL SELECT 'c', 'pg_class'::regclass, attrelid, attnum, attacl FROM pg_attribute
    UNION ALL SELECT 'f', 'pg_proc'::regclass, oid, 0, proacl FROM pg_proc
    UNION ALL SELECT 'n', 'pg_namespace'::regclass, oid, 0, nspacl FROM pg_namespace
    UNION ALL SELECT 'T', 'pg_type'::regclass, oid, 0, typacl FROM pg_type
    UNION ALL SELECT 'l', 'pg_language'::regclass, oid, 0, lanacl FROM pg_language
    UNION ALL SELECT 't', 'pg_tablespace'::regclass, oid, 0, spcacl FROM pg_tablespace
)
SELECT format('role %%s: %%s', rolname, coalesce(nullif(concat_ws(', ',
           CASE WHEN rolcanlogin THEN 'login' END,
           CASE WHEN rolinherit THEN 'inherit' END,
           CASE WHEN rolpassword IS NOT NULL THEN 'password' END,
           CASE WHEN rolsuper THEN 'SUPERUSER' END,
           CASE WHEN rolbypassrls THEN 'BYPASSRLS' END,
           CASE WHEN rolcreatedb THEN 'CREATEDB' END,
           CASE WHEN rolcreaterole THEN 'CREATEROLE' END,
           CASE WHEN rolreplication THEN 'REPLICATION' END,
           CASE WHEN rolconnlimit <> -1 THEN 'connection limit ' || rolconnlimit END,
           'valid until ' || rolvaliduntil), ''), 'no special attribute'))
FROM nexus_role
UNION ALL
SELECT format('membership: %%s in %%s, inherit %%s, set %%s, admin %%s',
              member.rolname, role.rolname,
              m.inherit_option::text, m.set_option::text, m.admin_option::text)
FROM pg_auth_members m
JOIN pg_authid role ON role.oid = m.roleid
JOIN pg_authid member ON member.oid = m.member
WHERE m.roleid IN (SELECT oid FROM nexus_role) OR m.member IN (SELECT oid FROM nexus_role)
UNION ALL
SELECT format('setting for %%s in %%s: %%s', coalesce(r.rolname, 'every role'),
              coalesce(d.datname, 'every database'), setting)
FROM pg_db_role_setting s
LEFT JOIN pg_authid r ON r.oid = s.setrole
LEFT JOIN pg_database d ON d.oid = s.setdatabase
CROSS JOIN unnest(s.setconfig) setting
WHERE s.setrole IN (SELECT oid FROM nexus_role)
   OR (s.setrole = 0 AND (s.setdatabase = 0 OR d.datname = current_database()))
   -- The administrator's own values would hide the server-wide ones that are checked below.
   OR (r.rolname = current_user AND split_part(setting, '=', 1) IN (
       'statement_timeout', 'lock_timeout', 'default_transaction_isolation',
       'session_replication_role', 'row_security', 'idle_in_transaction_session_timeout'))
UNION ALL
SELECT format('database %%s: %%s has %%s%%s', d.datname, g.name, a.privilege_type,
              CASE WHEN a.is_grantable THEN ' with grant option' END)
FROM pg_database d
CROSS JOIN aclexplode(coalesce(d.datacl, acldefault('d', d.datdba))) a
JOIN grantee g ON g.oid = a.grantee
WHERE a.grantee = 0 OR a.grantee IN (SELECT oid FROM nexus_role)
   OR (d.datname = current_database() AND a.grantee <> d.datdba)
UNION ALL
-- An owner holds every privilege. Superusers do so anyway; pg_database_owner owns `public`.
SELECT format('database %%s: owner %%s', d.datname, r.rolname)
FROM pg_database d JOIN pg_authid r ON r.oid = d.datdba WHERE NOT r.rolsuper
UNION ALL
SELECT format('schema %%s: owner %%s', n.nspname, r.rolname)
FROM pg_namespace n JOIN pg_authid r ON r.oid = n.nspowner
WHERE (n.oid >= 16384 AND n.nspname !~ '^pg_(toast_)?temp_')
   OR (n.oid < 16384 AND NOT r.rolsuper AND r.rolname <> 'pg_database_owner')
UNION ALL
SELECT format('schema %%s: %%s has %%s%%s', n.nspname, g.name, a.privilege_type,
              CASE WHEN a.is_grantable AND a.grantee <> n.nspowner THEN ' with grant option' END)
FROM pg_namespace n
CROSS JOIN aclexplode(coalesce(n.nspacl, acldefault('n', n.nspowner))) a
JOIN grantee g ON g.oid = a.grantee
WHERE n.oid >= 16384 AND n.nspname !~ '^pg_(toast_)?temp_'
UNION ALL
-- What PUBLIC holds on built-in objects beyond what initdb gave it. initdb does not record its own
-- grants on information_schema: USAGE, and SELECT except on the internal relations.
SELECT format('%%s: PUBLIC has %%s', pg_describe_object(b.classid, b.objid, b.objsubid),
              a.privilege_type)
FROM built_in b CROSS JOIN aclexplode(b.acl) a
WHERE b.objid < 16384 AND a.grantee = 0
  AND NOT EXISTS (
      SELECT FROM aclexplode(coalesce(
          (SELECT i.initprivs FROM pg_init_privs i
           WHERE i.classoid = b.classid AND i.objoid = b.objid AND i.objsubid = b.objsubid),
          acldefault(b.kind, 10::oid))) initial
      WHERE initial.grantee = 0 AND initial.privilege_type = a.privilege_type)
  AND NOT (b.kind = 'n' AND b.objid = 'information_schema'::regnamespace
           AND a.privilege_type = 'USAGE')
  AND NOT (b.kind = 'r' AND a.privilege_type = 'SELECT' AND EXISTS (
      SELECT FROM pg_class c
      WHERE c.oid = b.objid AND c.relnamespace = 'information_schema'::regnamespace
        AND c.relname NOT IN ('sql_parts', 'transforms') AND c.relname NOT LIKE '\_pg\_%%'))
UNION ALL
SELECT format('object in database %%s: %%s', current_database(),
              pg_describe_object(classid, objid, 0))
FROM object WHERE objid >= 16384
UNION ALL
SELECT format('table nexus_meta.alembic_version: owner %%s', r.rolname)
FROM version_table t JOIN pg_authid r ON r.oid = t.relowner
WHERE t.nspname = 'nexus_meta' AND r.rolname <> 'nexus_migrator'
UNION ALL
-- The definition that Alembic creates. With row-level security, for example, the table would look
-- empty to the migrator.
SELECT 'table nexus_meta.alembic_version: not as Alembic defines it'
FROM version_table t
WHERE t.nspname = 'nexus_meta' AND (
    t.relrowsecurity OR t.relforcerowsecurity OR t.relpersistence <> 'p'
    OR (SELECT count(*) FROM pg_index WHERE indrelid = t.oid) <> 1
    OR (SELECT array_agg(concat_ws(' ', attname, format_type(atttypid, atttypmod), attnotnull::text,
                                   atthasdef::text))
        FROM pg_attribute WHERE attrelid = t.oid AND attnum > 0 AND NOT attisdropped)
       IS DISTINCT FROM ARRAY['version_num character varying(32) true false']
    OR (SELECT array_agg(pg_get_constraintdef(oid))
        FROM pg_constraint WHERE conrelid = t.oid AND contype <> 'n')
       IS DISTINCT FROM ARRAY['PRIMARY KEY (version_num)'])
UNION ALL
SELECT format('table nexus_meta.alembic_version: %%s has %%s', g.name, a.privilege_type)
FROM version_table t
CROSS JOIN LATERAL (
    SELECT t.relacl AS acl UNION ALL SELECT attacl FROM pg_attribute WHERE attrelid = t.oid
) acls
CROSS JOIN aclexplode(acls.acl) a
JOIN grantee g ON g.oid = a.grantee
WHERE t.nspname = 'nexus_meta' AND a.grantee <> t.relowner
UNION ALL
SELECT format('parameter %%s: PUBLIC has %%s', p.parname, a.privilege_type)
FROM pg_parameter_acl p CROSS JOIN aclexplode(p.paracl) a WHERE a.grantee = 0
UNION ALL
-- Whatever else a Nexus role owns or was granted, in any database.
SELECT format('role %%s: %%s %%s', r.rolname,
              CASE s.deptype WHEN 'o' THEN 'owns' ELSE 'has a privilege or policy on' END,
              CASE WHEN s.dbid IN (0, here.oid)
                   THEN pg_describe_object(s.classid, s.objid, s.objsubid)
                   ELSE 'an object in database ' || d.datname END)
FROM pg_shdepend s
JOIN nexus_role r ON s.refclassid = 'pg_authid'::regclass AND s.refobjid = r.oid
JOIN pg_database here ON here.datname = current_database()
LEFT JOIN pg_database d ON d.oid = s.dbid
WHERE s.classid <> 'pg_auth_members'::regclass
  AND NOT (s.classid = 'pg_database'::regclass AND s.deptype = 'a')
  AND NOT (s.classid = 'pg_namespace'::regclass AND s.dbid = here.oid AND s.deptype = 'o'
           AND s.objid >= 16384)
  AND NOT (s.classid = 'pg_class'::regclass AND s.dbid = here.oid AND s.deptype = 'o'
           AND s.objid IN (SELECT oid FROM version_table WHERE nspname = 'nexus_meta'))
UNION ALL
SELECT format('server: idle_in_transaction_session_timeout is %%s ms %%s', setting,
              CASE WHEN source IN ('command line', 'configuration file')
                   THEN 'for the whole cluster' ELSE 'from: ' || source END)
FROM pg_settings WHERE name = 'idle_in_transaction_session_timeout'
UNION ALL
-- Server-wide values that would reach every role, nexus_migrator with its undecided timeouts too.
SELECT format('server: %%s is %%s', name, reset_val)
FROM pg_settings
WHERE name IN ('statement_timeout', 'lock_timeout', 'default_transaction_isolation',
               'session_replication_role', 'row_security')
  AND reset_val <> boot_val
"""


class BootstrapError(Exception):
    """Lines to show. They never contain a password or a verifier."""

    def __init__(self, *lines: str) -> None:
        super().__init__("\n".join(lines))


def read_passwords() -> dict[str, str]:
    passwords = {role: os.environ.get(f"{role.upper()}_PASSWORD", "") for role in LOGIN_ROLES}
    # PostgreSQL normalizes other characters before hashing, which matches_verifier does not do.
    unusable = [
        f"{role.upper()}_PASSWORD must be set, in printable ASCII"
        for role, password in passwords.items()
        if not (password and password.isascii() and password.isprintable())
    ]
    if unusable:
        raise BootstrapError(*unusable)
    if len({*passwords.values(), os.environ.get("PGPASSWORD")}) != len(passwords) + 1:
        raise BootstrapError("the administrator and the four roles need five different passwords")
    return passwords


def matches_verifier(password: str, verifier: str | None) -> bool:
    """Checks a password against PostgreSQL's stored SCRAM verifier (RFC 5802).

    A login would prove less: pg_hba.conf can accept any password, and the Docker image does so for
    local connections. A verifier with fewer iterations than PostgreSQL's default is refused.
    """
    parts = re.fullmatch(r"SCRAM-SHA-256\$(\d+):([^$:]+)\$([^$:]+):([^$:]+)", verifier or "")
    if parts is None or int(parts[1]) < 4096:
        return False
    salted = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), base64.b64decode(parts[2]), int(parts[1])
    )
    stored_key = hashlib.sha256(hmac.digest(salted, b"Client Key", "sha256")).digest()
    server_key = hmac.digest(salted, b"Server Key", "sha256")
    return hmac.compare_digest(
        stored_key + server_key, base64.b64decode(parts[3]) + base64.b64decode(parts[4])
    )


def check_system_schema(connection: psycopg.Connection) -> None:
    """Refuses to go on if others can add to pg_catalog, or if something was added to it.

    A planted function, operator or cast can match a call better than the built-in one, and would
    then run as the administrator. The right to create one is refused as well, because it could be
    used after this check. This query is safe itself: every operator and function in it has an exact
    match, which cannot be overloaded.
    """
    row = connection.execute(
        """SELECT EXISTS (SELECT FROM pg_catalog.pg_authid r
                          WHERE NOT r.rolsuper AND pg_catalog.has_schema_privilege(
                              r.oid, '11'::pg_catalog.oid, 'CREATE'::pg_catalog.text))
               OR EXISTS (SELECT FROM pg_catalog.pg_proc
                          WHERE pronamespace OPERATOR(pg_catalog.=) '11'::pg_catalog.oid
                            AND oid OPERATOR(pg_catalog.>=) '16384'::pg_catalog.oid)
               OR EXISTS (SELECT FROM pg_catalog.pg_operator
                          WHERE oprnamespace OPERATOR(pg_catalog.=) '11'::pg_catalog.oid
                            AND oid OPERATOR(pg_catalog.>=) '16384'::pg_catalog.oid)
               OR EXISTS (SELECT FROM pg_catalog.pg_cast
                          WHERE oid OPERATOR(pg_catalog.>=) '16384'::pg_catalog.oid)"""
    ).fetchone()
    if row != (False,):
        raise BootstrapError(
            "pg_catalog is not protected: a role that is not a superuser can create objects in it,",
            "or it has functions, operators or casts that were added after initdb",
        )


def check_administrator(connection: psycopg.Connection) -> None:
    row = connection.execute(
        """SELECT current_database(), current_setting('server_version_num')::int,
                  (SELECT rolsuper FROM pg_roles WHERE rolname = current_user)"""
    ).fetchone()
    assert row is not None  # noqa: S101 (a SELECT without FROM returns one row)
    database, version, superuser = row
    if database != DATABASE:
        raise BootstrapError(f"connect to the database {DATABASE!r}, not {database!r}")
    if not 180007 <= version < 190000:
        raise BootstrapError("PostgreSQL 18.7 or a later 18.x is required")
    if not superuser:
        raise BootstrapError("the cluster administrator must be a superuser")


def is_new(connection: psycopg.Connection) -> bool:
    row = connection.execute(
        """SELECT NOT EXISTS (SELECT FROM pg_roles WHERE rolname = ANY (%s))
              AND NOT EXISTS (SELECT FROM pg_namespace WHERE nspname = ANY (%s))""",
        (list(ROLES), list(SCHEMAS)),
    ).fetchone()
    return row == (True,)


def create(connection: psycopg.Connection, passwords: dict[str, str]) -> None:
    # Keep the verifiers out of the server log as well. The passwords themselves are never sent.
    # bootstrap() turns off transaction sampling, which PostgreSQL decides before this runs.
    connection.execute(
        """SET LOCAL log_statement = 'none';
           SET LOCAL log_min_duration_statement = -1;
           SET LOCAL log_min_duration_sample = -1;
           SET LOCAL debug_print_parse = off;
           SET LOCAL debug_print_rewritten = off;
           SET LOCAL debug_print_plan = off;
           SET LOCAL log_min_error_statement = 'panic'"""
    )
    connection.execute(Path(__file__).with_name("cluster.sql").read_bytes())
    for role, password in passwords.items():
        verifier = connection.pgconn.encrypt_password(
            password.encode(), role.encode(), b"scram-sha-256"
        )
        connection.execute(
            sql.SQL("ALTER ROLE {} PASSWORD {}").format(sql.Identifier(role), verifier.decode())
        )


def differences(connection: psycopg.Connection, passwords: dict[str, str]) -> list[str]:
    observed = Counter(
        fact for (fact,) in connection.execute(OBSERVED, {"roles": list(ROLES)}).fetchall()
    )
    verifiers: dict[str, str | None] = dict(
        connection.execute(
            "SELECT rolname, rolpassword FROM pg_authid WHERE rolname = ANY (%s)",
            (list(LOGIN_ROLES),),
        ).fetchall()
    )
    return [
        *(f"missing: {fact}" for fact in sorted((EXPECTED - observed).elements())),
        *(f"unexpected: {fact}" for fact in sorted((observed - EXPECTED).elements())),
        *(
            f"password: {role} does not have the password in {role.upper()}_PASSWORD"
            for role, verifier in verifiers.items()
            if not matches_verifier(passwords[role], verifier)
        ),
    ]


def bootstrap() -> str:
    passwords = read_passwords()
    # Leaving the block commits; any exception rolls everything back.
    # Without JIT, which takes over a second to compile a check that runs in milliseconds.
    with psycopg.connect(
        connect_timeout=10, options="-c log_transaction_sample_rate=0 -c jit=off"
    ) as connection:
        connection.execute("SET LOCAL search_path = pg_catalog, pg_temp")
        check_system_schema(connection)
        check_administrator(connection)
        if connection.execute(
            "SELECT pg_try_advisory_xact_lock(hashtext('nexus cluster bootstrap'))"
        ).fetchone() != (True,):
            raise BootstrapError("another bootstrap is running")
        new = is_new(connection)
        if new:
            create(connection, passwords)
        found = differences(connection, passwords)
        if found:
            raise BootstrapError("the cluster differs from the specification:", *found)
    return "created and checked" if new else "already as specified, nothing changed"


def main() -> int:
    try:
        print(f"cluster bootstrap: {bootstrap()}")
    except BootstrapError as error:
        print(f"cluster bootstrap failed, nothing was changed: {error}", file=sys.stderr)
    except psycopg.Error as error:
        # Only the server's message: the full text can quote the statement.
        reason = error.diag.message_primary or str(error)
        # Without an SQLSTATE the connection failed, possibly while the commit was on its way.
        outcome = "nothing was changed" if error.sqlstate else "run it again to check the result"
        print(f"cluster bootstrap failed, {outcome}: {reason}", file=sys.stderr)
    else:
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
