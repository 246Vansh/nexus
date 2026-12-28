"""What migrations/env.py needs to run safely: the migration `lock_timeout`, and the safeguard.

Alembic connects through this engine only (ADR-005 §2.6; docs/DEVELOPMENT_ROADMAP.md §1.1).
"""

from alembic.runtime.migration import MigrationContext
from alembic.util import CommandError
from sqlalchemy import URL, Connection, Engine, create_engine, event, pool


def create_migration_engine(url: URL) -> Engine:
    """An engine whose transactions start with the migration `lock_timeout`.

    Its sessions are read-only by default, because no migration is authorized yet. This protects
    against accidental writes only, for example by a command wrongly marked as read-only. It is not
    a security barrier: code on this connection can switch the setting off and then write. It is a
    connection option, so that it is also the default in an `autocommit_block()`.

    The timeout is set by an event, not by one statement in env.py: Alembic's `autocommit_block()`
    commits and begins a new transaction, which would run without the timeout. Inside such a block
    there is no transaction block, so the timeout does not apply to its statements. What applies
    there is an open design question for Stage 2.
    """
    engine = create_engine(
        url,
        poolclass=pool.NullPool,
        connect_args={"options": "-c default_transaction_read_only=on"},
    )
    event.listen(engine, "begin", _set_lock_timeout)
    return engine


def _set_lock_timeout(connection: Connection) -> None:
    connection.exec_driver_sql("SET LOCAL lock_timeout = '2s'")


def refuse_migration_execution(context: MigrationContext) -> None:
    """Lets only a command marked read-only go on. No migration is authorized yet, anywhere.

    Alembic sets the mark, `dont_mutate`, for `alembic current` alone. Every other command that runs
    env.py is refused, also those that would only create the version table. The mark is not proof;
    the read-only default of create_migration_engine only guards against accidental writes.
    """
    if context.opts.get("dont_mutate") is not True:
        raise CommandError(
            "migration execution is not authorized in any environment"
            " (docs/DEVELOPMENT_ROADMAP.md §1.1)"
        )
