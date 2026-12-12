import pytest

import g2db


@pytest.fixture(autouse=True)
def _gate_admin_conn(request, monkeypatch):
    """Superuser connections are only possible in tests marked privileged_harness."""
    real = g2db.admin_conn

    def gated(*args, **kwargs):
        if request.node.get_closest_marker("privileged_harness") is None:
            raise RuntimeError("admin_conn requires @pytest.mark.privileged_harness")
        return real(*args, **kwargs)

    monkeypatch.setattr(g2db, "admin_conn", gated)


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
