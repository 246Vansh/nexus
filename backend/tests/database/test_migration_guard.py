"""The migration `lock_timeout`, and the refusal of every migration (ADR-005 §2.6, roadmap §1.1).

Nothing here runs an Alembic upgrade, downgrade or stamp. The tests use the read-only
`alembic current`, the transactions of Alembic's MigrationContext without any migration, and a
command stand-ins, whose work functions contain no migration.
"""

import io
import subprocess
import sys
from collections.abc import Iterator
from contextlib import nullcontext
from typing import Any

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from alembic.runtime.environment import EnvironmentContext
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from alembic.util import CommandError
from sqlalchemy import Connection, Engine, event
from sqlalchemy.exc import InternalError, OperationalError

from database.conftest import BACKEND, Cluster
from nexus.platform.config.settings import Settings, get_settings
from nexus.platform.db.migrations import create_migration_engine

pytestmark = pytest.mark.database

SET_TIMEOUT = "SET LOCAL lock_timeout = '2s'"


@pytest.fixture
def migrator(cluster: Cluster, monkeypatch: pytest.MonkeyPatch) -> Iterator[Settings]:
    """Settings that point migrations/env.py at the disposable cluster, as `nexus_migrator`."""
    for name, value in {
        "DB_HOST": str(cluster.admin["host"]),
        "DB_PORT": str(cluster.admin["port"]),
        "DB_NAME": "nexus",
        "DB_USER": "nexus_migrator",
        "DB_PASSWORD": cluster.passwords["nexus_migrator"],
        "REDIS_URL": "redis://127.0.0.1:1/0",
    }.items():
        monkeypatch.setenv(f"NEXUS_{name}", value)
    get_settings.cache_clear()
    yield get_settings()
    get_settings.cache_clear()


@pytest.fixture
def connection(migrator: Settings) -> Iterator[Connection]:
    engine = create_migration_engine(migrator.database_url)
    with engine.connect() as connection:
        yield connection


@pytest.fixture
def statements() -> Iterator[list[str]]:
    """The statements of SQLAlchemy's transactions, in order.

    Not included: the few read-only queries, such as the server version, that SQLAlchemy sends by
    itself on an engine's first connection. It sends no events for them.
    """
    sent: list[str] = []

    def record(_connection: Any, _cursor: Any, statement: str, *_: Any) -> None:
        sent.append(statement)

    event.listen(Engine, "before_cursor_execute", record)
    yield sent
    event.remove(Engine, "before_cursor_execute", record)


def _config() -> Config:
    # Without alembic.ini, so that env.py does not change the logging of the test process.
    config = Config(stdout=io.StringIO())
    config.set_main_option("script_location", str(BACKEND / "migrations"))
    return config


def _create_version_table(cluster: Cluster) -> None:
    with cluster.as_role("nexus_migrator") as connection:
        connection.execute(
            """CREATE TABLE nexus_meta.alembic_version (
                   version_num varchar(32) NOT NULL,
                   CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num))"""
        )


def _in_transaction(connection: Connection) -> tuple[Any, ...]:
    return tuple(
        connection.exec_driver_sql(
            "SELECT current_setting('lock_timeout'), pg_backend_pid(), pg_current_xact_id()::text"
        ).one()
    )


def _outside_transaction(connection: Connection) -> str:
    """Reads the session's value through the driver, so that SQLAlchemy begins no transaction."""
    driver = connection.connection.driver_connection
    assert isinstance(driver, psycopg.Connection)
    assert driver.info.transaction_status == psycopg.pq.TransactionStatus.IDLE
    row = driver.execute("SHOW lock_timeout").fetchone()
    driver.rollback()
    assert row is not None
    return str(row[0])


# 1. The timeout: two seconds, in every transaction, and only there.


@pytest.mark.parametrize("end", ["commit", "rollback"])
def test_timeout_is_two_seconds_and_ends_with_the_transaction(
    connection: Connection, end: str
) -> None:
    assert _outside_transaction(connection) == "0"
    for _ in range(2):
        transaction = connection.begin()
        assert _in_transaction(connection)[0] == "2s"
        getattr(transaction, end)()
        assert _outside_transaction(connection) == "0"


def test_timeout_returns_after_an_autocommit_block(connection: Connection) -> None:
    """Alembic commits before the block and begins a new transaction after it."""
    context = MigrationContext.configure(connection)
    with context.begin_transaction():
        before = _in_transaction(connection)
        with context.autocommit_block():
            # No transaction block, so the transaction-local timeout does not apply. What applies
            # here is an open design question for Stage 2.
            assert _in_transaction(connection)[0] == "0"
        after = _in_transaction(connection)
    assert (before[0], after[0]) == ("2s", "2s")
    assert before[1] == after[1]  # the same session
    assert before[2] != after[2]  # another transaction
    assert _outside_transaction(connection) == "0"


# 2. env.py: the timeout comes before the version table, and a timeout is not retried.


def test_timeout_is_set_before_the_version_table_is_read(
    cluster: Cluster, migrator: Settings, statements: list[str]
) -> None:
    _create_version_table(cluster)
    command.current(_config())
    assert statements[0] == SET_TIMEOUT
    assert statements.count(SET_TIMEOUT) == 1
    reads = [index for index, sent in enumerate(statements) if "nexus_meta.alembic_version" in sent]
    assert len(reads) == 1
    assert reads[0] > 0


def test_a_locked_version_table_fails_once(
    cluster: Cluster, migrator: Settings, statements: list[str]
) -> None:
    _create_version_table(cluster)
    with cluster.as_role("nexus_migrator") as other, other.transaction():
        other.execute("LOCK TABLE nexus_meta.alembic_version IN ACCESS EXCLUSIVE MODE")
        # Ends the test if the timeout does not work.
        cluster.execute("ALTER ROLE nexus_migrator SET statement_timeout = '10s'")
        with pytest.raises(OperationalError) as error:
            command.current(_config())
    assert isinstance(error.value.orig, psycopg.errors.LockNotAvailable)
    assert sum("nexus_meta.alembic_version" in sent for sent in statements) == 1


# 3. Every command that is not marked read-only is refused.


def _reached(*_: Any) -> list[Any]:
    # Raising also rolls back, if both the safeguard and the read-only mode are broken.
    raise AssertionError("the safeguard let a command through")


@pytest.mark.parametrize(
    "options", [{}, {"dont_mutate": False}, {"dont_mutate": "yes"}, {"purge": True}]
)
@pytest.mark.parametrize("in_ci", [False, True])
def test_every_other_command_is_refused_before_the_migration_transaction(
    cluster: Cluster,
    migrator: Settings,
    statements: list[str],
    monkeypatch: pytest.MonkeyPatch,
    options: dict[str, Any],
    in_ci: bool,
) -> None:
    """The cluster is disposable, and even CI variables change nothing: nothing is enabled yet."""
    for name, value in {
        "CI": "true",
        "GITHUB_ACTIONS": "true",
        "GITHUB_REPOSITORY": "246Vansh/nexus",
        "GITHUB_JOB": "database-tests",
    }.items():
        if in_ci:
            monkeypatch.setenv(name, value)
        else:
            monkeypatch.delenv(name, raising=False)
    config = _config()
    script = ScriptDirectory.from_config(config)
    before = cluster.snapshot()
    with (
        EnvironmentContext(config, script, fn=_reached, **options),
        pytest.raises(CommandError, match="not authorized"),
    ):
        script.run_env()
    assert statements == []
    assert cluster.snapshot() == before


def test_the_command_line_reports_the_refusal(cluster: Cluster, migrator: Settings) -> None:
    """With `alembic check`, which has no migration to run even if it were let through."""
    before = cluster.snapshot()
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "check"],
        cwd=BACKEND,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode != 0
    assert "migration execution is not authorized" in result.stdout + result.stderr
    assert cluster.snapshot() == before


# 4. The read-only default stops accidental writes by a command that is marked read-only. It does
#    not stop code that switches the setting off.


def test_the_read_only_command_is_allowed_and_writes_nothing(
    cluster: Cluster, migrator: Settings
) -> None:
    before = cluster.snapshot()
    command.current(_config())
    assert cluster.snapshot() == before


def test_transactions_are_read_only_by_default(connection: Connection) -> None:
    mode = "SELECT current_setting('transaction_read_only')"
    context = MigrationContext.configure(connection)
    with context.begin_transaction():
        assert connection.exec_driver_sql(mode).scalar_one() == "on"
        with context.autocommit_block():
            assert connection.exec_driver_sql(mode).scalar_one() == "on"
        assert connection.exec_driver_sql(mode).scalar_one() == "on"


@pytest.mark.parametrize("table_exists", [True, False])
def test_purge_marked_read_only_does_not_change_the_version_table(
    cluster: Cluster, migrator: Settings, table_exists: bool
) -> None:
    """Alembic itself does not check the mark before it purges."""
    if table_exists:
        _create_version_table(cluster)
        cluster.execute("INSERT INTO nexus_meta.alembic_version VALUES ('0001')")
    config = _config()
    script = ScriptDirectory.from_config(config)
    before = cluster.snapshot()
    with (
        EnvironmentContext(config, script, fn=_reached, dont_mutate=True, purge=True),
        pytest.raises(InternalError) as error,
    ):
        script.run_env()
    assert isinstance(error.value.orig, psycopg.errors.ReadOnlySqlTransaction)
    assert cluster.snapshot() == before
    if table_exists:
        assert cluster.rows("SELECT version_num FROM nexus_meta.alembic_version") == [("0001",)]


@pytest.mark.parametrize("autocommit", [False, True])
def test_an_accidental_write_by_a_work_function_marked_read_only_is_refused(
    cluster: Cluster, migrator: Settings, autocommit: bool
) -> None:
    def write(_heads: Any, context: MigrationContext) -> list[Any]:
        assert context.connection is not None
        with context.autocommit_block() if autocommit else nullcontext():
            context.connection.exec_driver_sql("CREATE TABLE nexus.planted ()")
        return []

    config = _config()
    script = ScriptDirectory.from_config(config)
    before = cluster.snapshot()
    with (
        EnvironmentContext(config, script, fn=write, dont_mutate=True),
        pytest.raises(InternalError) as error,
    ):
        script.run_env()
    assert isinstance(error.value.orig, psycopg.errors.ReadOnlySqlTransaction)
    assert cluster.snapshot() == before
