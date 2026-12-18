import pytest

import g2db

# Superuser connections are denied by default under pytest; the hook below opens the
# gate only while running an item that carries privileged_harness. The check lives in
# g2db.admin_conn itself, so direct imports cannot bypass it. Rule: superuser connections
# are opened only in function-scoped fixtures or test bodies. Fixtures of any wider scope
# are set up with the gate forced closed (hook below), so they cannot open one that would
# outlive the marked test.
g2db.set_gate(False)


def pytest_configure(config):
    """R-1, N-1: long tracebacks and locals print psycopg.connect's password, so stop before any test runs."""
    opt = config.option
    if opt.tbstyle in ("auto", "long") or opt.showlocals or opt.fulltrace:
        raise pytest.UsageError("these traceback options would print passwords; keep --tb=short, "
                                "without -l/--showlocals or --full-trace")


@pytest.hookimpl(wrapper=True)
def pytest_fixture_setup(fixturedef, request):
    if fixturedef.scope == "function":
        return (yield)
    prev = g2db._gate_open
    g2db.set_gate(False)
    try:
        return (yield)
    finally:
        g2db.set_gate(prev)


def pytest_collection_modifyitems(session, items):
    for item in items:
        defs = item._fixtureinfo.name2fixturedefs.get("harness")
        if defs and defs[-1].scope != "function":
            raise pytest.UsageError("the harness fixture must be function-scoped")


@pytest.hookimpl(wrapper=True)
def pytest_runtest_protocol(item, nextitem):
    g2db.set_gate(item.get_closest_marker("privileged_harness") is not None)
    try:
        return (yield)
    finally:
        g2db.set_gate(False)


@pytest.fixture
def runtime(request):
    """Factory: runtime(role) -> connection as an allow-listed non-superuser runtime role."""
    opened = []

    def make(role: str, autocommit: bool = False):
        conn = g2db.runtime_conn(role, autocommit=autocommit)
        opened.append(conn)
        return conn

    yield make
    for c in opened:
        c.close()


@pytest.fixture
def harness(request):
    conn = g2db.harness_conn(request)
    yield conn
    conn.close()


@pytest.fixture
def migrator():
    conn = g2db.migrator_conn()
    yield conn
    conn.close()


@pytest.fixture
def clean(migrator):
    """Empty data tables before and after the test (parent plan s5), truncated as the owner, nexus_migrator."""
    def truncate():
        migrator.rollback()
        migrator.execute("SET LOCAL lock_timeout = '10s'")
        migrator.execute("TRUNCATE nexus.outbox_events, nexus.auth_tokens, nexus.invitations, nexus.tasks, "
                         "nexus.tenant_memberships, nexus.sessions, nexus.user_credentials, nexus.tenants, nexus.users")
        migrator.commit()
    truncate()
    yield
    truncate()
