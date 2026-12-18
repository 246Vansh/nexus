"""pytest plugin for database-free runs: `PYTHONPATH=tools uv run pytest -p nodb_guard ...`.

1. Every psycopg.connect call raises before any socket is opened, so no test (or fixture, or
   imported helper) can reach a database during the run, whatever it does.
2. Items that request a database fixture are deselected and reported as such, so the result
   counts only tests that never need a database.
"""
import psycopg
import pytest

DB_FIXTURES = frozenset({"migrator", "oracle", "harness", "runtime", "m020_stage", "_require_ledger"})


class DatabaseBlocked(RuntimeError):
    pass


def _blocked(*args, **kwargs):
    raise DatabaseBlocked("database-free run: psycopg.connect is blocked by nodb_guard")


def pytest_configure(config):
    psycopg.connect = _blocked
    psycopg.Connection.connect = classmethod(lambda cls, *a, **k: _blocked())


def pytest_collection_modifyitems(session, config, items):
    keep, drop = [], []
    for item in items:
        (drop if DB_FIXTURES & set(getattr(item, "fixturenames", ())) else keep).append(item)
    if drop:
        config.hook.pytest_deselected(items=drop)
        items[:] = keep
