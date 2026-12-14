"""Ledger integration tests (Task 2 plan s4.5): real database, migrator connection.

They use a temporary copy of migrations/ under tmp_path and never modify the real files.
Every test that runs migrate() (on the real directory or a copy) requests m020_stage (CQ-3,
enforced by test_migration_guard_unit.test_every_migrate_test_is_guarded).
Every test first requires the ledger (B0 amendments), so before the rebuild they fail for
the named reason "schema nexus_meta missing" without touching anything.
"""
import shutil
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeout
from pathlib import Path

import psycopg
import pytest

import g2db
import migration_guard as MG
import owner_transfer as OT
import privspec

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import apply  # noqa: E402

MIGRATIONS = g2db.ROOT / "migrations"
TIMEOUT_S = float(apply.MIGRATE_LOCK_TIMEOUT.removesuffix("s"))


@pytest.fixture(autouse=True)
def _require_ledger(migrator):
    """The ledger must exist. Then remove only the residue of an interrupted probe test
    (migration_guard.stale_probe_ids: registered probe ID, no real file, exact probe checksum)."""
    (ok,) = migrator.execute("SELECT to_regnamespace('nexus_meta') IS NOT NULL").fetchone()
    assert ok, "schema nexus_meta missing"
    (ok,) = migrator.execute("SELECT to_regclass('nexus_meta.schema_migrations') IS NOT NULL").fetchone()
    assert ok, "ledger nexus_meta.schema_migrations missing"
    migrator.rollback()
    MG.remove_stale_probes(migrator, _real_files(), apply._take_lock)


def _ledger(conn):
    rows = conn.execute(
        "SELECT migration_id, checksum, applied_at, applied_by FROM nexus_meta.schema_migrations "
        "ORDER BY migration_id").fetchall()
    conn.rollback()
    return rows


def _state(conn):
    ledger = _ledger(conn)
    acl = privspec.actual_acl(conn)
    conn.rollback()
    return ledger, acl


def _copy(tmp_path, drop=()):
    dst = tmp_path / "migrations"
    shutil.copytree(MIGRATIONS, dst)
    for name in drop:
        (dst / name).unlink()
    return dst


def _exists(conn, rel):
    (ok,) = conn.execute("SELECT to_regclass(%s) IS NOT NULL", (rel,)).fetchone()
    conn.rollback()
    return ok


def _real_files():
    return {p.stem: apply.file_checksum(p) for p in sorted(MIGRATIONS.glob("*.sql"))}


def _ledger_checksums(conn):
    return {r[0]: bytes(r[1]) for r in _ledger(conn)}


@pytest.fixture
def m020_stage(migrator, _require_ledger):
    """Guard for every test that runs migrate() on the real directory or a copy (plan s5, CQ-3).

    Before (migration_guard.before_reason): 010_schema and 020_tables are in the ledger, every real
    migration file is applied with a matching checksum and no ledger row lacks a real file, so neither
    the real directory nor a copy holds a pending real file. At any other stage (e.g. B0) the test fails
    here, before migrate() can apply a real migration or commit a probe.
    After (migration_guard.after_reason): the ledger rows and the real migration files are exactly as
    before, so the real sequence did not move and no probe row was left behind.
    """
    files = _real_files()
    ledger = _ledger_checksums(migrator)
    reason = MG.before_reason(ledger, files)
    if reason is not None:
        pytest.fail(f"requires stage M020 or later with every migration file applied (plan s5): {reason}; "
                    "not run, so migrate() could not change the real migration sequence", pytrace=False)
    yield
    reason = MG.after_reason(ledger, _ledger_checksums(migrator), files, _real_files())
    assert reason is None, reason


def test_ledger_rows_match_files(migrator):
    rows = _ledger(migrator)
    assert [r[0] for r in rows] == ["010_schema", "020_tables"]
    for mid, checksum, applied_at, applied_by in rows:
        assert bytes(checksum) == apply.file_checksum(MIGRATIONS / f"{mid}.sql"), mid
        assert applied_by == "nexus_migrator"
        assert applied_at is not None
    assert [r[2] for r in rows] == sorted(r[2] for r in rows)


@pytest.mark.usefixtures("m020_stage")
def test_migrate_rerun_is_noop(migrator, capsys):
    before = _state(migrator)
    apply.migrate()
    assert capsys.readouterr().out.strip() == "nothing to apply"
    assert _state(migrator) == before


@pytest.mark.usefixtures("m020_stage")
def test_changed_checksum_rejected(migrator, tmp_path):
    before = _state(migrator)
    d = _copy(tmp_path)
    with (d / "010_schema.sql").open("a", encoding="utf-8", newline="\n") as f:
        f.write("-- edited after being applied\n")
    with pytest.raises(apply.MigrationError) as e:
        apply.migrate(d)
    assert "010_schema" in str(e.value) and "checksum" in str(e.value)
    assert _state(migrator) == before


@pytest.mark.usefixtures("m020_stage")
def test_applied_migration_missing_rejected(migrator, tmp_path):
    before = _state(migrator)
    with pytest.raises(apply.MigrationError) as e:
        apply.migrate(_copy(tmp_path, drop=["010_schema.sql"]))
    assert "applied migration missing" in str(e.value)
    assert _state(migrator) == before


@pytest.mark.usefixtures("m020_stage")
def test_out_of_order_rejected(migrator, tmp_path):
    before = _state(migrator)
    d = _copy(tmp_path)
    (d / "015_late.sql").write_text("CREATE TABLE nexus.zz_late (id uuid);\n", encoding="utf-8")
    with pytest.raises(apply.MigrationError) as e:
        apply.migrate(d)
    assert "out of order" in str(e.value)
    assert not _exists(migrator, "nexus.zz_late")
    assert _state(migrator) == before


@pytest.mark.parametrize("name, body, reason", [
    ("999_fail.sql", "CREATE TABLE nexus.zz_fail (id uuid);\nSELECT 1/0;\n", "SQLSTATE 22012"),  # division by zero
    ("999_do_commit.sql", "CREATE TABLE nexus.zz_fail (id uuid);\nDO $$ BEGIN COMMIT; END $$;\n",
     "SQLSTATE 2D000"),  # invalid transaction termination
])
@pytest.mark.usefixtures("m020_stage")
def test_failed_migration_leaves_no_trace(migrator, tmp_path, name, body, reason):
    before = _state(migrator)
    d = _copy(tmp_path)
    (d / name).write_text(body, encoding="utf-8")
    apply.check_no_transaction_control(body)  # the DO variant passes the static check
    with pytest.raises(apply.MigrationError) as e:
        apply.migrate(d)
    assert reason in str(e.value)
    assert "zz_fail" not in str(e.value)  # no SQL text in the message
    assert not _exists(migrator, "nexus.zz_fail")
    assert name.removesuffix(".sql") not in [r[0] for r in _ledger(migrator)]
    assert _state(migrator) == before


_OT_GRANT = f"GRANT CREATE ON SCHEMA nexus TO {OT.PROBE_OWNER};\n"
_OT_REVOKE = f"REVOKE CREATE ON SCHEMA nexus FROM {OT.PROBE_OWNER};\n"


@pytest.mark.parametrize("name, body, reason", [
    # fails at the transfer, while the temporary grant is open (undefined function)
    ("999_owner_fail.sql",
     OT.PROBE_OBJECTS + _OT_GRANT + f"ALTER FUNCTION nexus.zz_missing() OWNER TO {OT.PROBE_OWNER};\n" + _OT_REVOKE,
     "SQLSTATE 42883"),
    # the whole bracket succeeds, then a later statement in the same file fails
    ("999_owner_late_fail.sql", OT.probe_migration() + "SELECT 1/0;\n", "SQLSTATE 22012"),
], ids=["fails-inside-bracket", "fails-after-bracket"])
@pytest.mark.usefixtures("m020_stage")
def test_failed_owner_transfer_leaves_no_trace(migrator, tmp_path, name, body, reason):
    """s3.5.2: grant and revoke share the file's transaction, so a failure leaves no CREATE behind."""
    before = _state(migrator)
    d = _copy(tmp_path)
    (d / name).write_text(body, encoding="utf-8")
    apply.check_no_transaction_control(body)
    apply.check_owner_transfers(body)  # both pass the static checks; they fail only at run time
    with pytest.raises(apply.MigrationError) as e:
        apply.migrate(d)
    assert str(e.value) == f"{name.removesuffix('.sql')}: migration failed, database error ({reason})"
    (gone, create) = migrator.execute(
        "SELECT to_regtype('nexus.zz_probe_result') IS NULL AND to_regprocedure('nexus.zz_probe_fn()') IS NULL, "
        "has_schema_privilege(%s, 'nexus', 'CREATE')", (OT.PROBE_OWNER,)).fetchone()
    migrator.rollback()
    assert gone is True and create is False
    assert name.removesuffix(".sql") not in [r[0] for r in _ledger(migrator)]
    assert _state(migrator) == before


def _run_bounded(fn, limit, while_running=None):
    """Run fn() in one worker thread; return its result or raise its exception within `limit`
    seconds of host time. Callers pass apply.migrate as fn, so the guard check sees it there.

    Every connection g2db.migrator_conn() returns *in the worker thread* is recorded. If the
    wait expires (or while_running raises), exactly those backends are cancelled with psycopg's
    cancel_safe(), which uses each connection's own cancel key (backend pid + secret key): no
    other session, including the caller's lock holder, can be hit. Nothing here blocks without
    a bound: no executor context manager, bounded joins, shutdown(wait=False). The caller owns
    its lock-holding connection and must release it in its own finally.
    """
    worker_ident = None
    worker_conns = []  # (backend_pid, connection) opened by fn in the worker thread
    real_conn = g2db.migrator_conn

    def recording_conn(*args, **kwargs):
        conn = real_conn(*args, **kwargs)
        if threading.get_ident() == worker_ident:
            worker_conns.append((conn.info.backend_pid, conn))
        return conn

    def run():
        nonlocal worker_ident
        worker_ident = threading.get_ident()
        return fn()

    def stop_worker(fut) -> str:
        notes = []
        for pid, conn in worker_conns:
            try:
                conn.cancel_safe(timeout=5)  # no-op if fn already closed it
                notes.append(f"cancel sent to worker backend {pid}")
            except Exception as ex:
                notes.append(f"cancel of worker backend {pid} failed: {type(ex).__name__}")
        if not worker_conns:
            notes.append("no worker connection recorded, nothing cancelled")
        try:
            fut.exception(timeout=10)
            notes.append("worker finished")
        except FuturesTimeout:
            notes.append("worker still running")
        return "; ".join(notes)

    pool = ThreadPoolExecutor(max_workers=1)
    g2db.migrator_conn = recording_conn
    try:
        deadline = time.monotonic() + limit
        fut = pool.submit(run)
        if while_running is not None:
            try:
                while_running(fut, deadline)
            except BaseException:
                stop_worker(fut)
                raise
        try:
            return fut.result(timeout=max(0.0, deadline - time.monotonic()))
        except FuturesTimeout:
            if fut.done():
                raise  # fn itself raised TimeoutError: not a hang
        pytest.fail(f"migrate still waiting after {limit:.0f}s: lock_timeout was not applied "
                    f"({stop_worker(fut)})")
    finally:
        g2db.migrator_conn = real_conn
        pool.shutdown(wait=False)  # never wait on a hung worker


@pytest.mark.usefixtures("m020_stage")
def test_ledger_lock_serialises_runs(migrator):
    before = _state(migrator)
    a = g2db.migrator_conn()
    try:
        a.execute("LOCK TABLE nexus_meta.schema_migrations IN ACCESS EXCLUSIVE MODE")
        # Both timeout bounds on the server's clock, the one PostgreSQL's lock_timeout uses, so
        # host/container clock drift or steps cannot move them; the host clock only bounds liveness.
        s0 = a.execute("SELECT clock_timestamp()").fetchone()[0]
        t0 = time.monotonic()
        with pytest.raises(apply.MigrationError) as e:
            _run_bounded(apply.migrate, TIMEOUT_S + 10)
        elapsed = time.monotonic() - t0
        s1 = a.execute("SELECT clock_timestamp()").fetchone()[0]
        server_elapsed = (s1 - s0).total_seconds()
        timing = f"server {server_elapsed:.3f}s, host {elapsed:.3f}s"
        assert "lock timeout" in str(e.value)
        assert server_elapsed >= TIMEOUT_S, timing
        assert server_elapsed <= TIMEOUT_S + 3, timing
        assert elapsed <= TIMEOUT_S + 10, timing  # host liveness only: survives container clock steps
    finally:
        try:
            a.rollback()
        finally:
            a.close()  # ends the session, so the lock is released even if rollback failed
    assert _state(migrator) == before


@pytest.mark.usefixtures("m020_stage")
def test_advisory_lock_serialises_runs(migrator, capsys):
    fresh = g2db.migrator_conn()
    try:
        assert fresh.execute("SHOW lock_timeout").fetchone()[0] == "0"
    finally:
        fresh.close()
    before = _state(migrator)
    a = g2db.migrator_conn()
    a_pid = a.info.backend_pid
    seen = threading.Event()
    try:
        a.execute("SELECT pg_advisory_xact_lock(%s, %s)", apply.MIGRATE_LOCK_KEY)

        def watch(fut, deadline):
            watcher = g2db.migrator_conn(autocommit=True)  # main thread: never recorded as the worker's
            try:
                while not fut.done() and time.monotonic() < deadline:
                    row = watcher.execute(
                        "SELECT query FROM pg_stat_activity WHERE usename = 'nexus_migrator' AND pid <> %s "
                        "AND pid <> pg_backend_pid() AND wait_event_type = 'Lock' AND wait_event = 'advisory'",
                        (a_pid,)).fetchone()
                    if row:
                        assert "pg_advisory_xact_lock" in row[0]  # waiting on the key, before any ledger read
                        seen.set()
                        break
                    time.sleep(0.05)
            finally:
                watcher.close()

        # Timeout bounds on the server's clock (see test_ledger_lock_serialises_runs).
        s0 = a.execute("SELECT clock_timestamp()").fetchone()[0]
        t0 = time.monotonic()
        with pytest.raises(apply.MigrationError) as e:
            _run_bounded(apply.migrate, TIMEOUT_S + 10, while_running=watch)
        elapsed = time.monotonic() - t0
        s1 = a.execute("SELECT clock_timestamp()").fetchone()[0]
        server_elapsed = (s1 - s0).total_seconds()
        timing = f"server {server_elapsed:.3f}s, host {elapsed:.3f}s"
        assert seen.is_set(), "migrate backend never observed waiting on the advisory lock"
        assert "lock timeout" in str(e.value)
        assert server_elapsed >= TIMEOUT_S, timing
        assert server_elapsed <= TIMEOUT_S + 3, timing
        assert elapsed <= TIMEOUT_S + 10, timing  # host liveness only: survives container clock steps
        assert _state(migrator) == before
    finally:
        try:
            a.rollback()
        finally:
            a.close()  # ends the session, so the lock is released even if rollback failed
    capsys.readouterr()
    apply.migrate()
    assert capsys.readouterr().out.strip() == "nothing to apply"


@pytest.mark.parametrize("role", g2db.RUNTIME_ROLES)
def test_runtime_roles_cannot_reach_ledger(migrator, runtime, role):
    (usage,) = migrator.execute("SELECT has_schema_privilege(%s, 'nexus_meta', 'USAGE')", (role,)).fetchone()
    assert usage is False
    conn = runtime(role)
    with pytest.raises(psycopg.errors.InsufficientPrivilege) as e:
        conn.execute("SELECT 1 FROM nexus_meta.schema_migrations")
    assert e.value.sqlstate == "42501"
    conn.rollback()


# ---------------------------------------------------------------- fix round 1, finding M1

# The scanner (standard_conforming_strings = on) sees ONE statement here: 'a\' closes the first
# string, '; COMMIT; SELECT ' is the second, and "-- \' ' --" is a line comment. With
# standard_conforming_strings = off the server would instead see SELECT 'a'' ', a top-level
# COMMIT, then SELECT '-- '' ', committing zz_exploit with no ledger row. migrate pins the
# setting per transaction (SET LOCAL), so the server lexes it like the scanner: one statement,
# which is a syntax error (adjacent literals on one line), and the whole file rolls back.
EXPLOIT = "CREATE TABLE nexus.zz_exploit (id uuid);\nSELECT 'a\\' '; COMMIT; SELECT '-- \\' ' --\n;\n"


def _cleanup_exploit(conn):
    """Restore the shared database. The SET-only probe has no objects, just a ledger row, which is
    removed only by ID, exact probe checksum and applier (migration_guard.remove_stale_probes)."""
    conn.rollback()
    conn.execute("DROP TABLE IF EXISTS nexus.zz_exploit")
    conn.commit()
    MG.remove_stale_probes(conn, _real_files(), apply._take_lock)


@pytest.mark.usefixtures("m020_stage")
def test_carried_over_session_state_cannot_split_a_migration(migrator, tmp_path):
    before = _state(migrator)
    apply.check_no_transaction_control(EXPLOIT)  # the scanner accepts it (one statement)
    assert len(apply.scan_statements(EXPLOIT)) == 2  # CREATE TABLE, then the single SELECT
    d = _copy(tmp_path)
    (d / "900_scs_off.sql").write_text(MG.PROBES["900_scs_off"], encoding="utf-8", newline="\n")
    (d / "901_exploit.sql").write_text(EXPLOIT, encoding="utf-8", newline="\n")
    try:
        with pytest.raises(apply.MigrationError) as e:
            apply.migrate(d)
        assert "901_exploit" in str(e.value) and "SQLSTATE 42601" in str(e.value)
        assert not _exists(migrator, "nexus.zz_exploit")  # no COMMIT effect
        ids = [r[0] for r in _ledger(migrator)]
        assert "901_exploit" not in ids
        # the first file was either rolled back or recorded atomically with its (session-only) effect
        assert ids in (["010_schema", "020_tables"], ["010_schema", "020_tables", "900_scs_off"])
    finally:
        _cleanup_exploit(migrator)
    assert _state(migrator) == before


@pytest.mark.usefixtures("m020_stage")
def test_pgoptions_session_state_cannot_split_a_migration(migrator, tmp_path, monkeypatch):
    before = _state(migrator)
    d = _copy(tmp_path)
    (d / "900_exploit.sql").write_text(EXPLOIT, encoding="utf-8", newline="\n")
    monkeypatch.setenv("PGOPTIONS", "-c standard_conforming_strings=off -c search_path=nexus,pg_catalog")
    try:
        with pytest.raises(apply.MigrationError) as e:
            apply.migrate(d)
        assert "900_exploit" in str(e.value) and "SQLSTATE 42601" in str(e.value)
        assert not _exists(migrator, "nexus.zz_exploit")
        assert "900_exploit" not in [r[0] for r in _ledger(migrator)]
    finally:
        monkeypatch.delenv("PGOPTIONS")
        _cleanup_exploit(migrator)
    assert _state(migrator) == before
