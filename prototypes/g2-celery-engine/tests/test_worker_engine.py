"""C1: engine lifecycle in a prefork worker (G2 parent plan, Task C1)."""
import time

import pytest

import seed
from seed import with_tenant


@pytest.fixture
def tasks(clean, runtime):
    """{tenant: its one task id}"""
    app = runtime("nexus_app", autocommit=True)
    out = {}
    for _ in range(2):
        t, u = seed.tenant(app), seed.user(app)
        with with_tenant(app, t, u):
            out[t] = seed.task(app, t)
    return out


def test_no_engine_inherited_from_parent(tasks, worker, probes):
    for r in probes([None] * 6):
        assert r["engine_created_in_pid"] == r["os_pid"] != worker.parent["os_pid"]
        assert r["parent_pid"] == worker.parent["os_pid"]  # really a fork of the process that held an engine
        assert r["backend_pid"] != worker.parent["backend_pid"]


def test_each_child_has_own_engine_and_connections(tasks, worker, probes):
    got = {(r["os_pid"], r["engine_id"], r["backend_pid"]) for r in probes([None] * 8, hold=0.5)}
    assert len(got) == 2, got  # two children, each with one engine and one connection throughout
    assert all(len({g[i] for g in got}) == 2 for i in range(3)), got


@pytest.mark.privileged_harness
def test_shutdown_disposes_engine(tasks, worker, probes, harness, tmp_path):
    def children():
        return {r[0] for r in harness.execute(
            "SELECT pid FROM pg_stat_activity WHERE application_name = 'g2-celery-child'").fetchall()}
    def closed():  # {child PID: backend PID}, written when the pool itself closes a connection
        return {int(p.name.removeprefix("closed-")): int(p.read_text()) for p in tmp_path.glob("closed-*")}
    used = {r["os_pid"]: r["backend_pid"] for r in probes([None] * 8, hold=0.5)}
    assert children() == set(used.values()) and len(used) == 2
    assert closed() == {}
    assert worker.stop() == 0
    assert closed() == used  # disposed by the child; a backend also ends when its client merely exits
    end = time.monotonic() + 10
    while children() and time.monotonic() < end:
        time.sleep(0.1)
    assert children() == set()


def test_tenant_context_per_task(tasks, worker, probes):
    a, b = tasks
    order = [a, b, None, b, a, None] * 4
    per_connection = {}
    for tenant, r in zip(order, probes(order, hold=0.05)):
        assert r["visible_task_ids"] == ([str(tasks[tenant])] if tenant else []), (tenant, r)
        assert r["app_tenant_setting"] == (str(tenant) if tenant else "")
        assert not r["setting_before"], (tenant, r)  # NULL or '': nothing carried over from the last task
        per_connection.setdefault(r["backend_pid"], set()).add(tenant)
    assert {a, b, None} in per_connection.values()  # one connection served all three contexts


def test_runtime_role_only(tasks, worker, probes):
    for r in probes([None] * 4):
        assert (r["current_user"], r["superuser"]) == ("nexus_app", False)
