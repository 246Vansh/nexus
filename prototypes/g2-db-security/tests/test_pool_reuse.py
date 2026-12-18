"""Context isolation on a reused pooled connection, through SQLAlchemy AsyncSession (parent plan Task 5;
ADR-005 s2.2, s5 risk 2). Pool size 1, so every session gets the same physical connection.

One session at a time: these tests say nothing about concurrent resolvers sharing a session (OQ-22, gate G3).
"""
import pytest
import pytest_asyncio
from sqlalchemy import text

import g2db
from pool_harness import make_engine, session_for
from test_rls import World

pytestmark = pytest.mark.asyncio


@pytest.fixture
def world(clean, runtime):
    return World(runtime("nexus_app", autocommit=True))


@pytest_asyncio.fixture
async def engine(world):
    e = make_engine("nexus_app")
    yield e
    await e.dispose()


async def tasks(s):
    return set((await s.execute(text("SELECT id FROM nexus.tasks"))).scalars())


async def pid(s):
    return (await s.execute(text("SELECT pg_backend_pid()"))).scalar_one()


async def context(s):
    return tuple((await s.execute(text(
        "SELECT current_setting('app.tenant_id', true), current_setting('app.user_id', true)"))).one())


async def test_after_begin_applies_every_transaction(engine, world):
    """The hook fires through the AsyncSession bridge, again after a commit and after a rollback."""
    async with session_for(engine, world.a, world.ua) as s:
        for end in (s.commit, s.rollback, s.commit):
            assert await context(s) == (str(world.a), str(world.ua))
            assert await tasks(s) == {world.task[world.a]}
            await end()


async def test_sequential_sessions_different_tenants(engine, world):
    seen = []
    for t, u in ((world.a, world.ua), (world.b, world.ub), (world.a, world.ua)):
        async with session_for(engine, t, u) as s:
            assert await tasks(s) == {world.task[t]}
            seen.append(await pid(s))
            await s.commit()
    assert len(set(seen)) == 1  # one physical connection throughout


@pytest.mark.parametrize("end", ["commit", "rollback", "close"])
async def test_rollback_clears_context(engine, world, end):
    async with session_for(engine, world.a, world.ua) as s:
        assert await tasks(s) == {world.task[world.a]}
        first = await pid(s)
        await getattr(s, end)()
    async with session_for(engine) as s:
        assert await pid(s) == first
        assert await context(s) == ("", "") and await tasks(s) == set()
    async with engine.connect() as c:  # without the hook: nothing was left on the connection itself
        row = (await c.execute(text("SELECT pg_backend_pid(), current_setting('app.tenant_id', true)"))).one()
        assert tuple(row) == (first, "")


@pytest.mark.privileged_harness
async def test_pre_ping_reconnect(engine, world, harness):
    async with session_for(engine, world.a, world.ua) as s:
        first = await pid(s)
        await s.commit()
    (ended,) = harness.execute("SELECT pg_terminate_backend(%s, 5000)", (first,)).fetchone()
    assert ended is True
    async with session_for(engine, world.b, world.ub) as s:
        assert await pid(s) != first
        assert await tasks(s) == {world.task[world.b]}


async def test_prepared_statement_across_tenants(world):
    """prepare_threshold = 0: one server-side prepared statement serves both tenants; RLS uses the current context."""
    engine = make_engine("nexus_app", prepare_threshold=0)
    try:
        pids = set()
        for t, u in ((world.a, world.ua), (world.b, world.ub), (world.a, world.ua)):
            async with session_for(engine, t, u) as s:
                assert await tasks(s) == {world.task[t]}
                pids.add(await pid(s))
                await s.commit()
        async with session_for(engine) as s:
            assert await tasks(s) == set()
            n, runs = (await s.execute(text(
                "SELECT count(*), sum(generic_plans + custom_plans) FROM pg_prepared_statements "
                "WHERE statement = 'SELECT id FROM nexus.tasks'"))).one()
        assert (len(pids), n, runs) == (1, 1, 4)  # really one shared statement on one connection
    finally:
        await engine.dispose()


async def test_no_context_session(engine, world):
    async with session_for(engine) as s:
        assert await tasks(s) == set()
        for t in ("tenant_memberships", "invitations"):
            assert (await s.execute(text(f"SELECT count(*) FROM nexus.{t}"))).scalar_one() == 0


async def test_failed_transaction_does_not_leak_context(engine, world):
    """An error aborts tenant A's transaction; the next borrower sees nothing of A."""
    with pytest.raises(Exception, match="division by zero"):
        async with session_for(engine, world.a, world.ua) as s:
            first = await pid(s)
            await s.execute(text("SELECT 1 / 0"))
    async with session_for(engine, world.b, world.ub) as s:
        assert await pid(s) == first and await tasks(s) == {world.task[world.b]}


async def test_engine_uses_runtime_role_only(engine):
    with pytest.raises(ValueError):
        make_engine("postgres")
    async with engine.connect() as c:
        row = (await c.execute(text("SELECT current_user::text, rolsuper FROM pg_roles WHERE rolname = current_user"))).one()
        assert tuple(row) == ("nexus_app", False) and g2db.DBNAME == "nexus_g2"
