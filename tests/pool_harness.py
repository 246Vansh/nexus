"""Test-only engine factory with the ADR-005 s2.2 context hook (parent plan Task 5). Not application code."""
from sqlalchemy import URL, event, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine
from sqlalchemy.orm import Session

import g2db


class ContextSession(Session):
    """The sync session behind every AsyncSession made here; the hook is registered on this class only."""


@event.listens_for(ContextSession, "after_begin")
def _apply_context(session, transaction, connection):
    """Transaction-local settings on every new transaction; an absent value becomes ''."""
    connection.execute(
        text("SELECT set_config('app.tenant_id', :tid, true), set_config('app.user_id', :uid, true)"),
        {"tid": str(session.info.get("tenant_id") or ""), "uid": str(session.info.get("user_id") or "")})


def make_engine(role: str, pool_size: int = 1, pre_ping: bool = True, **connect_args) -> AsyncEngine:
    if role not in g2db.RUNTIME_ROLES:
        raise ValueError(f"make_engine refuses {role!r}")
    url = URL.create("postgresql+psycopg", username=role, password=g2db.password_for(role),
                     host=g2db.HOST, port=g2db.PORT, database=g2db.DBNAME)
    return create_async_engine(url, pool_size=pool_size, max_overflow=0, pool_pre_ping=pre_ping,
                               hide_parameters=True, connect_args={"application_name": "g2-pool", **connect_args})


def session_for(engine: AsyncEngine, tenant_id=None, user_id=None) -> AsyncSession:
    return AsyncSession(engine, sync_session_class=ContextSession, expire_on_commit=False,
                        info={"tenant_id": tenant_id, "user_id": user_id})
