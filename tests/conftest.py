import pytest

import g2db

# Superuser connections are denied by default under pytest; the hook below opens the
# gate only while running an item that carries privileged_harness. The check lives in
# g2db.admin_conn itself, so session/module fixtures and direct imports cannot bypass it.
g2db.set_gate(False)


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
