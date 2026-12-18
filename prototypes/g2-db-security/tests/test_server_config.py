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


# ---------------------------------------------------------------- Task 2: C-2, C-3, X1-e

def test_template0_public_connect_revoked(harness):
    rows = harness.execute(
        "SELECT a.privilege_type FROM pg_database d, aclexplode(coalesce(d.datacl, acldefault('d', d.datdba))) a "
        "WHERE d.datname = 'template0' AND a.grantee = 0 AND a.privilege_type IN ('CONNECT', 'TEMPORARY')"
    ).fetchall()
    assert rows == [], "template0 PUBLIC CONNECT/TEMPORARY present"


TASK1_ROLE_SETTINGS = {
    "nexus_app": {"default_transaction_isolation=read committed", "search_path=nexus"},
    "nexus_outbox_relay": {"default_transaction_isolation=read committed", "search_path=nexus",
                           "lock_timeout=2s", "statement_timeout=10s"},
    "nexus_mailer": {"default_transaction_isolation=read committed", "search_path=nexus",
                     "lock_timeout=2s", "statement_timeout=10s"},
    "nexus_migrator": {"default_transaction_isolation=read committed", "search_path=nexus"},
}


def test_role_settings_scoped_to_nexus_g2(harness):
    rows = harness.execute(
        "SELECT r.rolname, s.setdatabase, d.datname, s.setconfig FROM pg_db_role_setting s "
        "JOIN pg_roles r ON r.oid = s.setrole LEFT JOIN pg_database d ON d.oid = s.setdatabase "
        "WHERE r.rolname LIKE 'nexus\\_%'"
    ).fetchall()
    unscoped = sorted(r[0] for r in rows if r[1] == 0)
    assert unscoped == [], f"unscoped settings for {unscoped}"
    assert all(r[2] == "nexus_g2" for r in rows), sorted((r[0], r[2]) for r in rows)
    got = {r[0]: set(r[3]) for r in rows}
    for role, expected in TASK1_ROLE_SETTINGS.items():
        assert got.get(role) == expected, role
    for role, config in got.items():  # X1-e
        assert not [c for c in config if "nexus_meta" in c], role
