"""Alembic's version table is in `nexus_meta`, and only `nexus_migrator` reaches it.

Nothing here runs an Alembic upgrade, downgrade or stamp. Those may run only on CI disposable test
clusters, under the conditions in docs/DEVELOPMENT_ROADMAP.md §1.1. The tests create the table by
hand, as `nexus_migrator`, and let the read-only `alembic current` find it. That Alembic itself can
create the table is not proven here.
"""

import os
import subprocess
import sys
from typing import LiteralString

import psycopg
import pytest

from database.conftest import BACKEND, LOGIN_ROLES, OWNER_ROLES, Cluster

pytestmark = pytest.mark.database


@pytest.fixture
def version_table(cluster: Cluster) -> Cluster:
    with cluster.as_role("nexus_migrator") as connection:
        connection.execute(
            """CREATE TABLE nexus_meta.alembic_version (
                   version_num varchar(32) NOT NULL,
                   CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num))"""
        )
        connection.execute("INSERT INTO nexus_meta.alembic_version VALUES ('0001')")
    return cluster


def _alembic_current(cluster: Cluster) -> str:
    environment = {
        "PATH": os.environ["PATH"],
        "NEXUS_DB_HOST": str(cluster.admin["host"]),
        "NEXUS_DB_PORT": str(cluster.admin.get("port", 5432)),
        "NEXUS_DB_NAME": "nexus",
        "NEXUS_DB_USER": "nexus_migrator",
        "NEXUS_DB_PASSWORD": cluster.passwords["nexus_migrator"],
        "NEXUS_REDIS_URL": "redis://127.0.0.1:1/0",
    }
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "current"],
        cwd=BACKEND,
        env=environment,
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    return result.stdout.strip()


def test_alembic_reads_the_version_from_nexus_meta(version_table: Cluster) -> None:
    assert _alembic_current(version_table) == "0001 (head)"


def test_alembic_ignores_the_phase_1_version_table(cluster: Cluster) -> None:
    cluster.execute(
        """CREATE TABLE public.alembic_version (version_num varchar(32) PRIMARY KEY);
           INSERT INTO public.alembic_version VALUES ('0001');
           GRANT SELECT ON public.alembic_version TO nexus_migrator"""
    )
    before = cluster.snapshot()
    assert _alembic_current(cluster) == ""
    assert cluster.snapshot() == before


def test_only_the_migrator_has_access(version_table: Cluster) -> None:
    assert version_table.rows(
        """SELECT relowner::regrole::text, relacl FROM pg_class
           WHERE oid = 'nexus_meta.alembic_version'::regclass"""
    ) == [("nexus_migrator", None)]
    rows = version_table.rows(
        """SELECT r.rolname FROM pg_roles r
           WHERE r.rolname LIKE 'nexus\\_%' AND NOT r.rolsuper
             AND (has_schema_privilege(r.oid, 'nexus_meta', 'USAGE, CREATE')
                  OR has_table_privilege(r.oid, 'nexus_meta.alembic_version',
                       'SELECT, INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER, MAINTAIN')
                  OR has_any_column_privilege(r.oid, 'nexus_meta.alembic_version',
                       'SELECT, INSERT, UPDATE, REFERENCES'))"""
    )
    assert rows == [("nexus_migrator",)]
    for role in LOGIN_ROLES:
        if role != "nexus_migrator":
            with (
                version_table.as_role(role) as connection,
                pytest.raises(psycopg.errors.InsufficientPrivilege),
            ):
                connection.execute("SELECT * FROM nexus_meta.alembic_version")
    with version_table.as_role("nexus_migrator") as connection:
        for owner in OWNER_ROLES:
            connection.execute(f"SET ROLE {owner}".encode())
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                connection.execute("SELECT * FROM nexus_meta.alembic_version")


def test_bootstrap_accepts_the_version_table(version_table: Cluster) -> None:
    before = version_table.snapshot()
    result = version_table.bootstrap()
    assert (result.returncode, result.stderr) == (0, "")
    assert version_table.snapshot() == before


@pytest.mark.parametrize(
    "change",
    [
        "GRANT SELECT (version_num) ON nexus_meta.alembic_version TO PUBLIC",
        "ALTER TABLE nexus_meta.alembic_version FORCE ROW LEVEL SECURITY",
        "ALTER TABLE nexus_meta.alembic_version ENABLE ROW LEVEL SECURITY",
        "ALTER TABLE nexus_meta.alembic_version ADD extra text",
        "ALTER TABLE nexus_meta.alembic_version DROP CONSTRAINT alembic_version_pkc",
        "ALTER TABLE nexus_meta.alembic_version SET UNLOGGED",
        "CREATE INDEX ON nexus_meta.alembic_version (version_num)",
    ],
)
def test_bootstrap_reports_a_changed_version_table(
    version_table: Cluster, change: LiteralString
) -> None:
    version_table.execute(change)
    result = version_table.bootstrap()
    assert result.returncode == 1
    assert "nexus_meta.alembic_version" in result.stderr
