"""Alembic environment (online migrations only)."""

from logging.config import fileConfig

from alembic import context

from nexus.platform.config.settings import get_settings
from nexus.platform.db.migrations import create_migration_engine, refuse_migration_execution

if context.config.config_file_name is not None:
    fileConfig(context.config.config_file_name, disable_existing_loggers=False)

# There are no models in Phase 1, so there is no metadata to compare with.
target_metadata = None

if context.is_offline_mode():
    raise SystemExit("Offline migrations are not supported.")

engine = create_migration_engine(get_settings().database_url)
with engine.connect() as connection:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        # Created by the cluster bootstrap and owned by nexus_migrator (ADR-005 §2.1).
        version_table_schema="nexus_meta",
    )
    # Before the transaction in which Alembic reads or creates its version table.
    refuse_migration_execution(context.get_context())
    with context.begin_transaction():
        context.run_migrations()
