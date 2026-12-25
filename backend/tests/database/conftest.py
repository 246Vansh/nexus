"""Fixtures for the database tests.

These tests drop and create roles and databases. They run only on a PostgreSQL cluster that says
itself that it is disposable: its `cluster_name` must be `nexus-disposable-test`.

`NEXUS_TEST_ADMIN_URL` is the superuser URL of that cluster (docs/ONBOARDING.md §3).
"""

import os
import secrets
import shutil
import subprocess
import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, LiteralString

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict

BACKEND = Path(__file__).resolve().parents[2]
DISPOSABLE = "nexus-disposable-test"
SYSTEM_DATABASES = ("postgres", "template1", "template0")

LOGIN_ROLES = ("nexus_app", "nexus_outbox_relay", "nexus_mailer", "nexus_migrator")
OWNER_ROLES = (
    "nexus_invitation_lookup",
    "nexus_mail_prepare_owner",
    "nexus_mail_token_owner",
    "nexus_mail_complete_owner",
    "nexus_token_consume_owner",
    "nexus_outbox_complete_owner",
    "nexus_outbox_fail_owner",
    "nexus_mail_fail_owner",
    "nexus_security_event_owner",
)

# Everything the bootstrap may touch. `xmin` changes whenever a row is written, so an equal
# snapshot means that nothing was written, not only that the values are the same.
SNAPSHOT: LiteralString = """
SELECT 'role', a.xmin::text, a::text FROM pg_authid a
UNION ALL SELECT 'membership', m.xmin::text, m::text FROM pg_auth_members m
UNION ALL SELECT 'setting', s.xmin::text, s::text FROM pg_db_role_setting s
UNION ALL SELECT 'database', d.xmin::text, concat_ws(' ', d.datname, d.datdba, d.datacl)
          FROM pg_database d
UNION ALL SELECT 'schema', n.xmin::text, n::text FROM pg_namespace n
UNION ALL SELECT 'relation', c.xmin::text, concat_ws(' ', c.oid, c.relname, c.relowner, c.relacl)
          FROM pg_class c WHERE c.oid >= 16384
ORDER BY 1, 3
"""


@dataclass(frozen=True)
class Cluster:
    """A disposable cluster with an empty `nexus` database and no Nexus role."""

    admin: dict[str, Any]
    passwords: dict[str, str] = field(
        default_factory=lambda: {role: secrets.token_hex(24) for role in LOGIN_ROLES}
    )

    def as_admin(self, database: str = "nexus") -> psycopg.Connection:
        return psycopg.connect(**{**self.admin, "dbname": database}, autocommit=True)

    def as_role(
        self, role: str, database: str = "nexus", password: str | None = None
    ) -> psycopg.Connection:
        login = {
            "user": role,
            "password": password or self.passwords[role],
            "dbname": database,
            "connect_timeout": 5,
        }
        return psycopg.connect(**{**self.admin, **login}, autocommit=True)

    def execute(self, statement: LiteralString) -> None:
        with self.as_admin() as connection:
            connection.execute(statement)

    def set_server(self, statement: LiteralString) -> None:
        """Changes a server setting for new sessions. `_reset` undoes it."""
        with self.as_admin() as connection:
            loaded = connection.execute("SELECT pg_conf_load_time()").fetchone()
            connection.execute(statement)
            connection.execute("SELECT pg_reload_conf()")
            # The reload is asynchronous: wait until this session has seen it.
            for _ in range(100):
                if connection.execute("SELECT pg_conf_load_time()").fetchone() != loaded:
                    return
                time.sleep(0.05)
        pytest.fail("the server did not reload its configuration")

    def rows(self, query: LiteralString) -> list[tuple[Any, ...]]:
        with self.as_admin() as connection:
            return connection.execute(query).fetchall()

    def snapshot(self) -> list[tuple[Any, ...]]:
        return self.rows(SNAPSHOT)

    def bootstrap(
        self,
        overrides: dict[str, str] | None = None,
        script: Path = BACKEND / "bootstrap" / "cluster.py",
    ) -> subprocess.CompletedProcess[str]:
        """Runs the bootstrap as a deployment does: a process configured by its environment."""
        environment = {
            "PATH": os.environ["PATH"],
            "PGHOST": str(self.admin["host"]),
            "PGPORT": str(self.admin.get("port", 5432)),
            "PGDATABASE": "nexus",
            "PGUSER": str(self.admin["user"]),
            "PGPASSWORD": str(self.admin["password"]),
            **{f"{role.upper()}_PASSWORD": value for role, value in self.passwords.items()},
            **(overrides or {}),
        }
        return subprocess.run(  # noqa: S603 (fixed command)
            [sys.executable, str(script)],
            env=environment,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )


def _reset(cluster: Cluster) -> None:
    with cluster.as_admin("postgres") as connection:
        name = connection.execute("SELECT current_setting('cluster_name')").fetchone()
        if name != (DISPOSABLE,):
            pytest.exit(f"refusing to run: cluster_name is not {DISPOSABLE!r}", returncode=3)
        connection.execute("ALTER SYSTEM RESET ALL")
        connection.execute("SELECT pg_reload_conf()")
        connection.execute("DROP DATABASE IF EXISTS nexus WITH (FORCE)")
        connection.execute("DROP DATABASE IF EXISTS other WITH (FORCE)")
        roles = connection.execute(
            """SELECT rolname FROM pg_roles
               WHERE (rolname LIKE 'nexus\\_%' AND rolname <> current_user) OR rolname = 'other'"""
        ).fetchall()
        connection.execute("ALTER ROLE ALL RESET ALL")
        connection.execute("REVOKE SET ON PARAMETER session_replication_role FROM PUBLIC")
        for (role,) in roles:
            connection.execute(sql.SQL("DROP OWNED BY {}").format(sql.Identifier(role)))
        for (role,) in roles:
            connection.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(role)))
        for database in SYSTEM_DATABASES:
            connection.execute(
                sql.SQL("GRANT CONNECT, TEMPORARY ON DATABASE {} TO PUBLIC").format(
                    sql.Identifier(database)
                )
            )
        connection.execute("CREATE DATABASE nexus")


@pytest.fixture
def empty_cluster() -> Iterator[Cluster]:
    url = os.environ.get("NEXUS_TEST_ADMIN_URL")
    if not url:
        pytest.fail("set NEXUS_TEST_ADMIN_URL to a disposable cluster (docs/ONBOARDING.md §3)")
    cluster = Cluster(conninfo_to_dict(url))
    # Name the server explicitly, so that every later connection reaches the one checked here.
    with cluster.as_admin("postgres") as connection:
        cluster.admin.update(host=connection.info.host, port=connection.info.port)
    _reset(cluster)
    yield cluster
    _reset(cluster)


@pytest.fixture
def cluster(empty_cluster: Cluster) -> Cluster:
    """A cluster that the bootstrap has set up."""
    result = empty_cluster.bootstrap()
    assert result.returncode == 0, result.stderr
    return empty_cluster


@pytest.fixture
def script_copy(tmp_path: Path) -> Path:
    """A copy of the bootstrap whose SQL a test can change."""
    for name in ("cluster.py", "cluster.sql"):
        shutil.copy(BACKEND / "bootstrap" / name, tmp_path / name)
    return tmp_path / "cluster.py"
