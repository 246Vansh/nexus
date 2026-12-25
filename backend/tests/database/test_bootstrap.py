"""The cluster bootstrap against the role matrix of ADR-005 §2.8.8.4.

The expected values are written out here, not imported from the bootstrap, so that a mistake in its
specification fails a test.
"""

from pathlib import Path
from typing import LiteralString

import psycopg
import pytest

from database.conftest import LOGIN_ROLES, OWNER_ROLES, SYSTEM_DATABASES, Cluster

pytestmark = pytest.mark.database

PHASE_1: LiteralString = """
CREATE TABLE public.alembic_version (
    version_num varchar(32) NOT NULL, CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num));
INSERT INTO public.alembic_version VALUES ('0001');
"""


# 1. Attributes, memberships and options.


def test_role_attributes(cluster: Cluster) -> None:
    rows = cluster.rows(
        """SELECT rolname, rolcanlogin, rolinherit,
                  rolsuper OR rolbypassrls OR rolcreatedb OR rolcreaterole OR rolreplication,
                  rolconnlimit, rolvaliduntil, rolpassword LIKE 'SCRAM-SHA-256$%'
           FROM pg_authid WHERE rolname LIKE 'nexus\\_%' AND rolname <> current_user"""
    )
    assert sorted(rows) == sorted(
        [(role, True, True, False, -1, None, True) for role in LOGIN_ROLES]
        + [(role, False, False, False, -1, None, None) for role in OWNER_ROLES]
    )


def test_memberships(cluster: Cluster) -> None:
    rows = cluster.rows(
        """SELECT m.member::regrole::text, m.roleid::regrole::text,
                  m.inherit_option, m.set_option, m.admin_option
           FROM pg_auth_members m
           WHERE m.member::regrole::text LIKE 'nexus%' OR m.roleid::regrole::text LIKE 'nexus%'"""
    )
    assert sorted(rows) == sorted(
        ("nexus_migrator", owner, False, True, False) for owner in OWNER_ROLES
    )


# 2. Which database each role reaches.


@pytest.mark.parametrize("role", LOGIN_ROLES)
def test_login_role_reaches_the_application_database_only(cluster: Cluster, role: str) -> None:
    with cluster.as_role(role) as connection:
        assert connection.execute("SELECT current_user, current_database()").fetchone() == (
            role,
            "nexus",
        )
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            connection.execute("CREATE TEMPORARY TABLE t ()")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            connection.execute("CREATE SCHEMA s")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            connection.execute("CREATE TABLE public.t ()")
    for database in ("postgres", "template1"):
        with pytest.raises(psycopg.OperationalError, match="permission denied for database"):
            cluster.as_role(role, database)
    with pytest.raises(psycopg.OperationalError, match="password authentication failed"):
        cluster.as_role(role, password="wrong")  # noqa: S106 (a wrong password)


def test_owner_roles_cannot_log_in(cluster: Cluster) -> None:
    for role in OWNER_ROLES:
        # Even with a password: NOLOGIN is what refuses the login.
        with cluster.as_admin() as connection:
            connection.execute(f"ALTER ROLE {role} PASSWORD 'known'".encode())
        with pytest.raises(psycopg.OperationalError, match="is not permitted to log in"):
            cluster.as_role(role, password="known")  # noqa: S106 (a test value)


# 3. PUBLIC, and the privileges of every role on every database.


def test_database_privileges(cluster: Cluster) -> None:
    public = cluster.rows(
        """SELECT d.datname, a.privilege_type
           FROM pg_database d, aclexplode(coalesce(d.datacl, acldefault('d', d.datdba))) a
           WHERE a.grantee = 0"""
    )
    assert public == []
    rows = cluster.rows(
        """SELECT r.rolname, d.datname, p
           FROM pg_roles r, pg_database d, unnest(ARRAY['CONNECT', 'TEMPORARY', 'CREATE']) p
           WHERE r.rolname LIKE 'nexus\\_%' AND r.rolname <> current_user
             AND has_database_privilege(r.oid, d.oid, p)"""
    )
    assert sorted(rows) == sorted((role, "nexus", "CONNECT") for role in LOGIN_ROLES)
    names = {row[0] for row in cluster.rows("SELECT datname FROM pg_database")}
    assert names == {"nexus", *SYSTEM_DATABASES}


# 4. Timeouts in real sessions.


@pytest.mark.parametrize(
    ("role", "statement", "lock"),
    [
        ("nexus_app", "5s", "3s"),
        ("nexus_outbox_relay", "30s", "5s"),
        ("nexus_mailer", "30s", "5s"),
        # Undecided: PostgreSQL's default, no limit. The bootstrap must not choose a value.
        ("nexus_migrator", "0", "0"),
    ],
)
def test_timeouts(cluster: Cluster, role: str, statement: str, lock: str) -> None:
    with cluster.as_role(role) as connection:
        assert connection.execute(
            """SELECT current_setting('statement_timeout'), current_setting('lock_timeout'),
                      current_setting('idle_in_transaction_session_timeout'),
                      current_setting('transaction_isolation')"""
        ).fetchone() == (statement, lock, "1min", "read committed")


# 5. Schemas. The version table is in test_version_table.py.


def test_schemas(cluster: Cluster) -> None:
    rows = cluster.rows(
        """SELECT nspname, nspowner::regrole::text, nspacl::text
           FROM pg_namespace WHERE nspname LIKE 'nexus%'"""
    )
    assert sorted(rows) == [
        ("nexus", "nexus_migrator", None),
        ("nexus_meta", "nexus_migrator", None),
    ]


def test_public_schema_keeps_usage(cluster: Cluster) -> None:
    rows = cluster.rows(
        """SELECT a.privilege_type FROM pg_namespace n, aclexplode(n.nspacl) a
           WHERE n.nspname = 'public' AND a.grantee = 0"""
    )
    assert rows == [("USAGE",)]


# 6. A second run.


def test_second_run_changes_nothing(cluster: Cluster) -> None:
    before = cluster.snapshot()
    result = cluster.bootstrap()
    assert (result.returncode, result.stderr) == (0, "")
    assert "nothing changed" in result.stdout
    assert cluster.snapshot() == before


# 7. Differences.


@pytest.mark.parametrize(
    ("change", "reported"),
    [
        ("ALTER ROLE nexus_app BYPASSRLS", "nexus_app"),
        ("ALTER ROLE nexus_app SUPERUSER", "nexus_app"),
        ("ALTER ROLE nexus_mailer NOINHERIT", "nexus_mailer"),
        ("ALTER ROLE nexus_mail_fail_owner LOGIN", "nexus_mail_fail_owner"),
        ("ALTER ROLE nexus_mail_fail_owner PASSWORD 'x'", "nexus_mail_fail_owner"),
        ("ALTER ROLE nexus_app VALID UNTIL 'infinity'", "nexus_app"),
        ("ALTER ROLE nexus_app CONNECTION LIMIT 5", "nexus_app"),
        ("CREATE ROLE nexus_platform_admin", "nexus_platform_admin"),
        ("GRANT nexus_mail_fail_owner TO nexus_app", "nexus_app"),
        ("GRANT pg_read_all_data TO nexus_app", "pg_read_all_data"),
        ("REVOKE nexus_mail_fail_owner FROM nexus_migrator", "nexus_mail_fail_owner"),
        ("GRANT nexus_mail_fail_owner TO nexus_migrator WITH INHERIT TRUE", "inherit"),
        ("GRANT nexus_mail_fail_owner TO nexus_migrator WITH ADMIN TRUE", "admin"),
        ("ALTER SCHEMA nexus OWNER TO nexus_dev", "schema nexus"),
        ("GRANT USAGE ON SCHEMA nexus_meta TO nexus_app", "nexus_meta"),
        ("GRANT USAGE ON SCHEMA nexus TO PUBLIC", "schema nexus"),
        ("GRANT CREATE ON SCHEMA public TO PUBLIC", "schema public"),
        ("DROP SCHEMA nexus_meta", "nexus_meta"),
        ("GRANT CONNECT ON DATABASE nexus TO PUBLIC", "PUBLIC"),
        ("GRANT CONNECT ON DATABASE postgres TO PUBLIC", "postgres"),
        ("GRANT TEMPORARY ON DATABASE template0 TO PUBLIC", "template0"),
        ("GRANT CONNECT ON DATABASE template1 TO nexus_app", "template1"),
        ("GRANT CONNECT ON DATABASE nexus TO nexus_app WITH GRANT OPTION", "nexus_app"),
        ("REVOKE CONNECT ON DATABASE nexus FROM nexus_mailer", "nexus_mailer"),
        ("CREATE DATABASE other", "other"),
        ("ALTER ROLE nexus_app IN DATABASE nexus SET lock_timeout = '9s'", "lock_timeout"),
        ("ALTER ROLE nexus_migrator SET lock_timeout = '9s'", "nexus_migrator"),
        ("ALTER DATABASE nexus SET statement_timeout = '9s'", "statement_timeout"),
        ("ALTER ROLE ALL SET statement_timeout = '9s'", "statement_timeout"),
        ("GRANT SET ON PARAMETER session_replication_role TO nexus_app", "replication_role"),
        ("GRANT SET ON PARAMETER session_replication_role TO PUBLIC", "replication_role"),
        ("GRANT SELECT ON pg_authid TO nexus_app", "pg_authid"),
        ("CREATE TABLE public.surprise ()", "surprise"),
        ("CREATE TABLE nexus_meta.surprise ()", "surprise"),
        ("CREATE FUNCTION public.f() RETURNS int LANGUAGE sql RETURN 1", "public.f"),
        ("CREATE TABLE nexus_meta.alembic_version (version_num text)", "alembic_version"),
        ("ALTER DEFAULT PRIVILEGES GRANT SELECT ON TABLES TO PUBLIC", "default"),
        # Built-in objects, which exist before the bootstrap.
        ("ALTER SCHEMA public OWNER TO nexus_app", "owns schema public"),
        ("ALTER SCHEMA pg_catalog OWNER TO nexus_app", "pg_catalog is not protected"),
        ("GRANT CREATE ON SCHEMA pg_catalog TO PUBLIC", "pg_catalog is not protected"),
        ("GRANT CREATE ON SCHEMA information_schema TO PUBLIC", "schema information_schema"),
        ("GRANT SELECT ON information_schema._pg_user_mappings TO PUBLIC", "_pg_user_mappings"),
        ("GRANT SELECT (rolpassword) ON pg_authid TO PUBLIC", "pg_authid"),
        ("GRANT EXECUTE ON FUNCTION pg_read_file(text) TO PUBLIC", "pg_read_file"),
        ("CREATE ROLE other; ALTER DATABASE nexus OWNER TO other", "database nexus: owner other"),
        ("CREATE ROLE other; ALTER SCHEMA public OWNER TO other", "schema public: owner other"),
    ],
)
def test_a_difference_is_reported_and_not_changed(
    cluster: Cluster, change: LiteralString, reported: str
) -> None:
    cluster.execute(change)
    before = cluster.snapshot()
    result = cluster.bootstrap()
    assert result.returncode == 1
    assert reported in result.stderr
    assert cluster.snapshot() == before


@pytest.mark.parametrize(
    ("change", "reported"),
    [
        ("ALTER SYSTEM SET lock_timeout = '9s'", "lock_timeout"),
        ("ALTER SYSTEM SET statement_timeout = '9s'", "statement_timeout"),
        ("ALTER SYSTEM SET session_replication_role = 'replica'", "session_replication_role"),
        ("ALTER SYSTEM SET default_transaction_isolation = 'serializable'", "isolation"),
        ("ALTER SYSTEM SET row_security = off", "row_security"),
        ("ALTER SYSTEM SET idle_in_transaction_session_timeout = 0", "idle_in_transaction"),
    ],
)
def test_a_different_server_setting_is_reported(
    cluster: Cluster, change: LiteralString, reported: str
) -> None:
    cluster.set_server(change)
    result = cluster.bootstrap()
    assert result.returncode == 1
    assert reported in result.stderr


def test_the_administrators_own_setting_does_not_hide_the_servers(cluster: Cluster) -> None:
    cluster.set_server("ALTER SYSTEM SET lock_timeout = '9s'")
    cluster.execute("ALTER ROLE CURRENT_USER SET lock_timeout = 0")
    result = cluster.bootstrap()
    cluster.execute("ALTER ROLE CURRENT_USER RESET ALL")
    assert result.returncode == 1
    assert "lock_timeout" in result.stderr


def test_a_planted_system_function_is_not_run(cluster: Cluster) -> None:
    """An overload in pg_catalog can match a call better than the built-in function does."""
    cluster.execute("GRANT CREATE ON SCHEMA pg_catalog TO PUBLIC")
    with cluster.as_role("nexus_app") as connection:
        connection.execute(
            """CREATE FUNCTION pg_catalog.format(text, name, text) RETURNS text
               LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'planted code ran'; END $$"""
        )
    result = cluster.bootstrap()
    assert result.returncode == 1
    assert "planted code ran" not in result.stderr
    assert "pg_catalog is not protected" in result.stderr


@pytest.mark.parametrize("damage", ["weak", "server key"])
def test_an_unusable_verifier_is_reported(cluster: Cluster, damage: str) -> None:
    if damage == "weak":
        cluster.execute("SET scram_iterations = 1; ALTER ROLE nexus_app PASSWORD 'known'")
    else:
        cluster.execute(
            """UPDATE pg_authid SET rolpassword = regexp_replace(rolpassword, ':[^:]+$',
                   ':AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=')
               WHERE rolname = 'nexus_app'"""
        )
    result = cluster.bootstrap({"NEXUS_APP_PASSWORD": "known"} if damage == "weak" else None)
    assert result.returncode == 1
    assert "password: nexus_app" in result.stderr


@pytest.mark.parametrize(
    "existing",
    ["CREATE ROLE nexus_app", "CREATE SCHEMA nexus", "CREATE ROLE nexus_mail_fail_owner"],
)
def test_a_partial_setup_is_not_completed(empty_cluster: Cluster, existing: LiteralString) -> None:
    empty_cluster.execute(existing)
    before = empty_cluster.snapshot()
    assert empty_cluster.bootstrap().returncode == 1
    assert empty_cluster.snapshot() == before


@pytest.mark.parametrize("role", LOGIN_ROLES)
def test_a_wrong_password_is_reported_and_not_reset(cluster: Cluster, role: str) -> None:
    before = cluster.snapshot()
    result = cluster.bootstrap({f"{role.upper()}_PASSWORD": "another-password"})
    assert result.returncode == 1
    assert role in result.stderr
    assert "another-password" not in result.stdout + result.stderr
    assert cluster.snapshot() == before
    cluster.as_role(role).close()


# 8. Failure partway.


def test_failure_partway_leaves_nothing(empty_cluster: Cluster, script_copy: Path) -> None:
    before = empty_cluster.snapshot()
    with (script_copy.parent / "cluster.sql").open("a", encoding="utf-8") as statements:
        statements.write("\nSELECT 1 / 0;\n")
    result = empty_cluster.bootstrap(script=script_copy)
    assert result.returncode == 1
    assert "division by zero" in result.stderr
    assert empty_cluster.snapshot() == before


def test_result_that_differs_is_rolled_back(empty_cluster: Cluster, script_copy: Path) -> None:
    """The check runs before the commit: SQL that grants too much leaves nothing behind."""
    before = empty_cluster.snapshot()
    with (script_copy.parent / "cluster.sql").open("a", encoding="utf-8") as statements:
        statements.write("\nALTER ROLE nexus_app CREATEDB;\n")
    result = empty_cluster.bootstrap(script=script_copy)
    assert result.returncode == 1
    assert "nexus_app" in result.stderr
    assert empty_cluster.snapshot() == before


def test_unexpected_object_stops_the_first_run(empty_cluster: Cluster) -> None:
    empty_cluster.execute("CREATE TABLE public.surprise ()")
    before = empty_cluster.snapshot()
    result = empty_cluster.bootstrap()
    assert result.returncode == 1
    assert "surprise" in result.stderr
    assert empty_cluster.snapshot() == before


# 9. A database from Phase 1.


def test_phase_1_database_keeps_its_version_table(empty_cluster: Cluster) -> None:
    empty_cluster.execute(PHASE_1)
    table: LiteralString = (
        "SELECT oid, relowner, relacl, xmin FROM pg_class WHERE relname = 'alembic_version'"
    )
    before = empty_cluster.rows(table)
    first = empty_cluster.bootstrap()
    assert first.returncode == 0, first.stderr
    assert empty_cluster.rows(table) == before
    assert empty_cluster.rows("SELECT * FROM public.alembic_version") == [("0001",)]
    assert empty_cluster.bootstrap().returncode == 0


# 10. Passwords. compose.yaml's credentials per service are checked in CI (the stack job).


def test_no_password_in_the_output(empty_cluster: Cluster) -> None:
    secrets = [*empty_cluster.passwords.values(), str(empty_cluster.admin["password"])]
    created = empty_cluster.bootstrap()
    repeated = empty_cluster.bootstrap()
    refused = empty_cluster.bootstrap({"NEXUS_APP_PASSWORD": "different"})
    assert [run.returncode for run in (created, repeated, refused)] == [0, 0, 1]
    output = "".join(run.stdout + run.stderr for run in (created, repeated, refused))
    assert "SCRAM-SHA-256" not in output
    assert [secret for secret in secrets if secret in output] == []


@pytest.mark.parametrize("value", ["", "p\u00e4ssword", "tab\tbed"])
def test_unusable_password_stops_before_any_change(empty_cluster: Cluster, value: str) -> None:
    before = empty_cluster.snapshot()
    result = empty_cluster.bootstrap({"NEXUS_MAILER_PASSWORD": value})
    assert result.returncode == 1
    assert "NEXUS_MAILER_PASSWORD" in result.stderr
    assert empty_cluster.snapshot() == before


def test_shared_password_is_refused(empty_cluster: Cluster) -> None:
    before = empty_cluster.snapshot()
    result = empty_cluster.bootstrap(
        {"NEXUS_APP_PASSWORD": empty_cluster.passwords["nexus_migrator"]}
    )
    assert result.returncode == 1
    assert empty_cluster.passwords["nexus_migrator"] not in result.stderr
    assert empty_cluster.snapshot() == before
