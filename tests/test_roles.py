import pytest

import g2db
from g2db import ALL_ROLES, LOGIN_ROLES, OWNER_ROLES, RUNTIME_ROLES

PRIV = ("rolsuper", "rolbypassrls", "rolcreatedb", "rolcreaterole", "rolreplication")
PRIV_SQL = ", ".join(PRIV)


@pytest.fixture
def admin():
    # Catalog inspection only; carries no application statements.
    conn = g2db.admin_conn()
    yield conn
    conn.close()


def test_server_version(admin):
    (v,) = admin.execute("SHOW server_version_num").fetchone()
    assert int(v) >= 180007


def test_login_roles_not_privileged(admin):
    rows = admin.execute(
        f"SELECT rolname, rolcanlogin, {PRIV_SQL} FROM pg_roles WHERE rolname = ANY(%s)",
        (list(LOGIN_ROLES),),
    ).fetchall()
    assert {r[0] for r in rows} == set(LOGIN_ROLES)
    for name, canlogin, *privs in rows:
        assert canlogin, name
        assert not any(privs), f"{name} has privileged attribute: {privs}"


def test_owner_roles_nologin_noinherit(admin):
    rows = admin.execute(
        f"SELECT rolname, rolcanlogin, rolinherit, {PRIV_SQL} FROM pg_roles WHERE rolname = ANY(%s)",
        (list(OWNER_ROLES),),
    ).fetchall()
    assert {r[0] for r in rows} == set(OWNER_ROLES)
    for name, canlogin, inherit, *privs in rows:
        assert canlogin is False, name
        assert inherit is False, name
        assert not any(privs), f"{name} has privileged attribute: {privs}"


def test_memberships_exact(admin):
    rows = admin.execute(
        "SELECT g.rolname, m.rolname, am.inherit_option, am.set_option, am.admin_option "
        "FROM pg_auth_members am "
        "JOIN pg_roles g ON g.oid = am.roleid JOIN pg_roles m ON m.oid = am.member "
        "WHERE g.rolname = ANY(%s) OR m.rolname = ANY(%s)",
        (list(ALL_ROLES), list(ALL_ROLES)),
    ).fetchall()
    assert len(rows) == 5, rows
    assert {(g, m) for g, m, *_ in rows} == {(o, "nexus_migrator") for o in OWNER_ROLES}
    for g, m, inh, setopt, adm in rows:
        assert (inh, setopt, adm) == (False, True, False), (g, m)


@pytest.mark.parametrize("runtime_role", RUNTIME_ROLES)
@pytest.mark.parametrize("owner", OWNER_ROLES)
def test_no_runtime_role_reaches_owner(admin, runtime_role, owner):
    (reach,) = admin.execute(
        "SELECT pg_has_role(%s, %s, 'MEMBER')", (runtime_role, owner)
    ).fetchone()
    assert reach is False


@pytest.mark.parametrize("role", LOGIN_ROLES)
def test_runtime_settings(runtime, migrator, role):
    conn = migrator if role == "nexus_migrator" else runtime(role)
    assert conn.execute("SHOW transaction_isolation").fetchone()[0] == "read committed"
    assert conn.execute("SHOW search_path").fetchone()[0] == "nexus"
    if role in ("nexus_outbox_relay", "nexus_mailer"):
        assert conn.execute("SHOW lock_timeout").fetchone()[0] == "2s"
        assert conn.execute("SHOW statement_timeout").fetchone()[0] == "10s"


def test_runtime_fixture_refuses_superuser():
    with pytest.raises(ValueError):
        g2db.runtime_conn("postgres")


def test_harness_conn_requires_marker(request):
    with pytest.raises(RuntimeError):
        g2db.harness_conn(request)


@pytest.mark.privileged_harness
def test_harness_conn_with_marker_is_allowed(request):
    # Marker check only; connecting needs a live server (Phase B).
    assert request.node.get_closest_marker("privileged_harness") is not None


@pytest.mark.parametrize("role", RUNTIME_ROLES)
def test_no_predefined_role_membership(admin, role):
    rows = admin.execute(
        "SELECT g.rolname FROM pg_auth_members am "
        "JOIN pg_roles g ON g.oid = am.roleid JOIN pg_roles m ON m.oid = am.member "
        "WHERE m.rolname = %s AND g.rolname LIKE 'pg\\_%%'",
        (role,),
    ).fetchall()
    assert rows == []
