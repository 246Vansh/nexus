import pytest

from g2db import ALL_ROLES, LOGIN_ROLES, RUNTIME_ROLES

pytestmark = pytest.mark.privileged_harness


@pytest.mark.parametrize("name, expected", [
    ("password_encryption", "scram-sha-256"),
    ("log_connections", "receipt,authentication,authorization"),
    ("log_disconnections", "on"),
    ("log_line_prefix", "%m [%p] %q%u@%d/%a "),
])
def test_server_settings(harness, name, expected):
    assert harness.execute("SELECT current_setting(%s)", (name,)).fetchone()[0] == expected


def test_hba_only_scram(harness):
    rows = harness.execute("SELECT line_number, auth_method, error FROM pg_hba_file_rules").fetchall()
    assert rows
    for line, method, error in rows:
        assert error is None, line
        assert method == "scram-sha-256", (line, method)


@pytest.mark.parametrize("role", LOGIN_ROLES)
def test_login_role_password_is_scram(harness, role):
    (ok,) = harness.execute(
        "SELECT rolpassword LIKE 'SCRAM-SHA-256$%%' FROM pg_authid WHERE rolname = %s", (role,)
    ).fetchone()
    assert ok is True


@pytest.mark.parametrize("role", ALL_ROLES)
@pytest.mark.parametrize("db", ["postgres", "template1"])
def test_no_role_connects_to_other_databases(harness, role, db):
    (ok,) = harness.execute("SELECT has_database_privilege(%s, %s, 'CONNECT')", (role, db)).fetchone()
    assert ok is False


@pytest.mark.parametrize("role", ALL_ROLES)
def test_nexus_g2_database_privileges(harness, role):
    temp, create, connect = harness.execute(
        "SELECT has_database_privilege(%(r)s, 'nexus_g2', 'TEMPORARY'), "
        "has_database_privilege(%(r)s, 'nexus_g2', 'CREATE'), "
        "has_database_privilege(%(r)s, 'nexus_g2', 'CONNECT')",
        {"r": role},
    ).fetchone()
    assert temp is False and create is False
    assert connect is (role in LOGIN_ROLES)


def test_public_has_nothing_on_database_or_public_schema(harness):
    (acl,) = harness.execute("SELECT datacl IS NOT NULL FROM pg_database WHERE datname = 'nexus_g2'").fetchone()
    assert acl is True  # explicit ACL, not the default that grants PUBLIC CONNECT/TEMPORARY
    n = harness.execute(
        "SELECT count(*) FROM pg_database d, aclexplode(d.datacl) a "
        "WHERE d.datname = 'nexus_g2' AND a.grantee = 0"
    ).fetchone()[0]
    assert n == 0
    n = harness.execute(
        "SELECT count(*) FROM pg_namespace s, aclexplode(s.nspacl) a "
        "WHERE s.nspname = 'public' AND a.grantee = 0 AND a.privilege_type IN ('CREATE', 'USAGE')"
    ).fetchone()[0]
    assert n == 0


@pytest.mark.parametrize("role", ALL_ROLES)
def test_no_role_has_create_or_usage_on_public_schema(harness, role):
    c, u = harness.execute(
        "SELECT has_schema_privilege(%(r)s, 'public', 'CREATE'), has_schema_privilege(%(r)s, 'public', 'USAGE')",
        {"r": role},
    ).fetchone()
    assert c is False and u is False


def test_application_names(harness, runtime):
    assert harness.execute("SHOW application_name").fetchone()[0] == "g2-harness"
    for role in RUNTIME_ROLES:
        assert runtime(role).execute("SHOW application_name").fetchone()[0] == "g2-runtime"
