import pytest

import g2db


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
