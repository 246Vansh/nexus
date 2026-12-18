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
from contextlib import contextmanager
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
    assert [r[0] for r in rows] == BASELINE_IDS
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
        assert ids in (BASELINE_IDS, [*BASELINE_IDS, "900_scs_off"])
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


# ---------------------------------------------------------------- SEC-L4 gate (plan s13): schema CREATE before commit
#
# Two transaction shapes, never mixed:
# - real migrate() on a temporary copy (m020_stage): the rejected 990 file and the gate share
#   migrate's own transaction; 991 proves no later file runs;
# - one connection, BEGIN ... ROLLBACK: the state is set up and _assert_no_schema_create() runs on
#   that same connection and transaction, because uncommitted catalog changes are invisible to any
#   other session. Admin-only states (membership, rename, schema owner) use the harness this way.
# secl4_clean compares the full state before and after every test and checks for leftover locks.

SECL4_ID = "990_secl4"
SECL4_MSG = f"{SECL4_ID}: schema CREATE held after migration"
SECL4_AFTER = "CREATE TABLE nexus.zz_secl4_after (id uuid);\n"  # 991: must never run
BASELINE_IDS = [f.stem for f in apply.discover(g2db.ROOT / "migrations")]  # the real files, at any stage
SUPERUSER = "postgres"  # the cluster admin (spec: owner of nexus_g2); asserted to be a superuser below
OWNER = "nexus_migrator"


@contextmanager
def _rolled_back(conn):
    """BEGIN ... ROLLBACK on one autocommit connection (the harness), whatever happens inside."""
    conn.execute("BEGIN")
    try:
        yield conn
    finally:
        conn.execute("ROLLBACK")


def _secl4_state(conn):
    """Ledger and oracle ACLs (_state, which includes default ACLs), plus what the gate also looks at:
    every non-system schema with owner and raw ACL, effective CREATE holders, raw default ACLs,
    role memberships and the role list."""
    base = _state(conn)
    extra = tuple(tuple(map(tuple, conn.execute(q).fetchall())) for q in (
        "SELECT nspname::text, pg_get_userbyid(nspowner)::text, coalesce(nspacl::text, '') FROM pg_namespace "
        "WHERE nspname !~ '^pg_' AND nspname <> 'information_schema' ORDER BY 1",
        "SELECT n.nspname::text, r.rolname::text FROM pg_namespace n, pg_roles r "
        "WHERE n.nspname !~ '^pg_' AND n.nspname <> 'information_schema' AND NOT r.rolsuper "
        "AND r.oid <> n.nspowner AND has_schema_privilege(r.oid, n.oid, 'CREATE') ORDER BY 1, 2",
        "SELECT pg_get_userbyid(defaclrole)::text, defaclnamespace::regnamespace::text, defaclobjtype::text, "
        "defaclacl::text FROM pg_default_acl ORDER BY 1, 2, 3",
        "SELECT roleid::regrole::text, member::regrole::text, admin_option, inherit_option, set_option "
        "FROM pg_auth_members ORDER BY 1, 2",
        "SELECT rolname::text FROM pg_roles ORDER BY 1",
        "SELECT p.oid::regprocedure::text FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
        "WHERE n.nspname IN ('nexus', 'nexus_meta') ORDER BY 1",
        # what a migration could plant on the ledger or a table to run code later (F1)
        "SELECT adrelid::regclass::text, adnum, pg_get_expr(adbin, adrelid) FROM pg_attrdef ORDER BY 1, 2",
        "SELECT tgrelid::regclass::text, tgname::text, tgenabled::text FROM pg_trigger WHERE NOT tgisinternal ORDER BY 1, 2",
        "SELECT polrelid::regclass::text, polname::text FROM pg_policy ORDER BY 1, 2",
        "SELECT oid::regclass::text, relrowsecurity, relforcerowsecurity FROM pg_class "
        "WHERE relnamespace IN (to_regnamespace('nexus'), to_regnamespace('nexus_meta')) AND relkind = 'r' ORDER BY 1",
    ))
    conn.rollback()
    return base, extra


def _leftovers(conn):
    """Lock waiters, migrate advisory locks, other sessions' ledger locks, non-idle test sessions."""
    row = conn.execute(
        "SELECT (SELECT count(*) FROM pg_locks WHERE NOT granted), "
        "       (SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' AND objsubid = 2 "
        "          AND classid::int8 = %s::int8 AND objid::int8 = %s::int8), "
        "       (SELECT count(*) FROM pg_locks WHERE relation = to_regclass('nexus_meta.schema_migrations') "
        "          AND pid <> pg_backend_pid()), "
        "       (SELECT count(*) FROM pg_stat_activity WHERE pid <> pg_backend_pid() AND state <> 'idle' "
        "          AND application_name IN ('g2-migrator', 'g2-harness'))",
        apply.MIGRATE_LOCK_KEY).fetchone()
    conn.rollback()
    return tuple(row)


@pytest.fixture
def secl4_clean(migrator):
    """Before/after: identical state, the two baseline ledger rows only, nothing left locked or running."""
    assert [r[0] for r in _ledger(migrator)] == BASELINE_IDS
    assert _leftovers(migrator) == (0, 0, 0, 0)
    before = _secl4_state(migrator)
    yield before
    assert _leftovers(migrator) == (0, 0, 0, 0)
    assert [r[0] for r in _ledger(migrator)] == BASELINE_IDS
    assert _secl4_state(migrator) == before


def _schema_create_holders(conn):
    """In the caller's transaction: (schema, role) with effective CREATE (non-superuser, not the owner)
    or an ACL CREATE entry (PUBLIC shown as 'public') on nexus or nexus_meta. Only the project's roles
    and 'public' are reported, so built-in pg_* roles (which inherit a PUBLIC grant) do not vary the set;
    the gate itself checks every non-superuser role."""
    names = set(g2db.ALL_ROLES) | {"public"}
    return {tuple(r) for r in conn.execute(
        "SELECT n.nspname::text, r.rolname::text FROM pg_namespace n, pg_roles r "
        "WHERE n.nspname IN ('nexus', 'nexus_meta') AND NOT r.rolsuper AND r.oid <> n.nspowner "
        "AND has_schema_privilege(r.oid, n.oid, 'CREATE') "
        "UNION SELECT n.nspname::text, CASE WHEN a.grantee = 0 THEN 'public' ELSE pg_get_userbyid(a.grantee)::text END "
        "FROM pg_namespace n, aclexplode(n.nspacl) a WHERE n.nspname IN ('nexus', 'nexus_meta') "
        "AND a.privilege_type = 'CREATE' AND a.grantee <> n.nspowner").fetchall() if r[1] in names}


def _schema_acl_create_entries(conn):
    """In the caller's transaction: ACL CREATE entries on nexus/nexus_meta for anyone but the owner."""
    return {tuple(r) for r in conn.execute(
        "SELECT n.nspname::text, a.grantee FROM pg_namespace n, aclexplode(n.nspacl) a "
        "WHERE n.nspname IN ('nexus', 'nexus_meta') AND a.privilege_type = 'CREATE' "
        "AND a.grantee <> n.nspowner").fetchall()}


def _schema_default_create(conn):
    """In the caller's transaction: default-ACL entries for schemas that give CREATE to another role."""
    return {tuple(r) for r in conn.execute(
        "SELECT pg_get_userbyid(d.defaclrole)::text, pg_get_userbyid(a.grantee)::text "
        "FROM pg_default_acl d, aclexplode(d.defaclacl) a WHERE d.defaclobjtype = 'n' "
        "AND a.privilege_type = 'CREATE' AND a.grantee <> d.defaclrole").fetchall()}


def _do(stmt):
    """Wrap one statement in a DO block with EXECUTE: opaque to the static check."""
    return f"DO $$ BEGIN EXECUTE '{stmt}'; END $$;\n"


# case -> (migration body, expected holders on nexus/nexus_meta, expected schema default-ACL CREATE entries)
_SECL4_MIGRATE_CASES = {
    "nexus": (_do("GRANT CREATE ON SCHEMA nexus TO nexus_app"), {("nexus", "nexus_app")}, set()),
    "nexus_meta": (_do("GRANT CREATE ON SCHEMA nexus_meta TO nexus_app"), {("nexus_meta", "nexus_app")}, set()),
    # PUBLIC: an ACL entry for grantee 0, so every non-superuser role also has effective CREATE
    "public": (_do("GRANT CREATE ON SCHEMA nexus TO PUBLIC"),
               {("nexus", "public")} | {("nexus", r) for r in g2db.ALL_ROLES if r != "nexus_migrator"}, set()),
    # default ACL only: no schema holds a new CREATE now; only schemas created later would
    "default-acl": (_do("ALTER DEFAULT PRIVILEGES GRANT CREATE ON SCHEMAS TO nexus_app"), set(),
                    {("nexus_migrator", "nexus_app")}),
}


@pytest.mark.parametrize("case", list(_SECL4_MIGRATE_CASES))
@pytest.mark.usefixtures("m020_stage")
def test_secl4_migrate_rejects_persistent_create(migrator, tmp_path, secl4_clean, case):
    """Conditions 2-4 through the real migrate(): rejected with the fixed reason, fully rolled back,
    no ledger row, and the next file never runs."""
    body, holders, defaults = _SECL4_MIGRATE_CASES[case]
    apply.check_no_transaction_control(body)
    apply.check_owner_transfers(body)  # the static checks accept it: only the gate can stop it
    # Positive control, one rolled-back migrator transaction: the body really creates the state and
    # the gate, on that same connection and transaction, flags it.
    try:
        migrator.execute(body)
        assert _schema_create_holders(migrator) == holders
        assert _schema_default_create(migrator) == defaults
        with pytest.raises(apply.MigrationError) as e:
            apply._assert_no_schema_create(migrator, SECL4_ID)
        assert str(e.value) == SECL4_MSG
    finally:
        migrator.rollback()
    assert _schema_create_holders(migrator) == set() and _schema_default_create(migrator) == set()
    migrator.rollback()
    # The real run, on a copy: 010 and 020 are applied, 990 and 991 are pending.
    d = _copy(tmp_path)
    (d / f"{SECL4_ID}.sql").write_text(body, encoding="utf-8", newline="\n")
    (d / "991_secl4_after.sql").write_text(SECL4_AFTER, encoding="utf-8", newline="\n")
    with pytest.raises(apply.MigrationError) as e:
        apply.migrate(d)
    assert str(e.value) == SECL4_MSG
    assert [r[0] for r in _ledger(migrator)] == BASELINE_IDS
    assert not _exists(migrator, "nexus.zz_secl4_after")
    assert _schema_create_holders(migrator) == set() and _schema_default_create(migrator) == set()
    migrator.rollback()
    assert _secl4_state(migrator) == secl4_clean


# case -> (admin statements, check of the state in the same transaction)
_SECL4_ADMIN_CASES = {
    # Condition 3 alone: membership in the schema owner gives effective CREATE with no new ACL entry.
    "membership": ("GRANT nexus_migrator TO nexus_app WITH INHERIT TRUE, SET FALSE, ADMIN FALSE",),
    # Condition 3, SET ROLE bypass: no effective CREATE (INHERIT FALSE), but SET ROLE nexus_migrator works.
    "set-membership": ("GRANT nexus_migrator TO nexus_app WITH INHERIT FALSE, SET TRUE, ADMIN FALSE",),
    # The same through an intermediate role, created and dropped by the same rolled-back transaction
    # (an existing owner role cannot be used: nexus_migrator is already its member, so a cycle).
    "indirect-set-membership": (
        "CREATE ROLE zz_secl4_mid NOLOGIN NOINHERIT",
        "GRANT nexus_migrator TO zz_secl4_mid WITH INHERIT FALSE, SET TRUE, ADMIN FALSE",
        "GRANT zz_secl4_mid TO nexus_app WITH INHERIT FALSE, SET TRUE, ADMIN FALSE"),
    # ADMIN only: neither privileges nor SET now, but the member can grant the owner role.
    "admin-membership": ("GRANT nexus_migrator TO nexus_app WITH INHERIT FALSE, SET FALSE, ADMIN TRUE",),
    # SET into an intermediate that inherits the owner: nexus_app alone has neither USAGE nor SET on
    # the owner, but the intermediate (USAGE) is flagged, so the chain is caught at its last edge.
    "indirect-set-then-inherit": (
        "CREATE ROLE zz_secl4_mid NOLOGIN NOINHERIT",
        "GRANT nexus_migrator TO zz_secl4_mid WITH INHERIT TRUE, SET FALSE, ADMIN FALSE",
        "GRANT zz_secl4_mid TO nexus_app WITH INHERIT FALSE, SET TRUE, ADMIN FALSE"),
    # ADMIN at the last edge behind a no-option edge: both roles are ADMIN (is_admin_of_role follows
    # every edge; PostgreSQL honours that for ALTER/RENAME/DROP ROLE with CREATEROLE).
    "indirect-admin": (
        "CREATE ROLE zz_secl4_mid NOLOGIN NOINHERIT",
        "GRANT nexus_migrator TO zz_secl4_mid WITH INHERIT FALSE, SET FALSE, ADMIN TRUE",
        "GRANT zz_secl4_mid TO nexus_app WITH INHERIT FALSE, SET FALSE, ADMIN FALSE"),
    # Condition 5: a non-superuser that can SET ROLE to, or inherit from, a superuser role.
    "superuser-set": (f"GRANT {SUPERUSER} TO nexus_app WITH INHERIT FALSE, SET TRUE, ADMIN FALSE",),
    "superuser-usage": (f"GRANT {SUPERUSER} TO nexus_app WITH INHERIT TRUE, SET FALSE, ADMIN FALSE",),
    # Condition 1: a protected schema missing under its name.
    "renamed-nexus": ("ALTER SCHEMA nexus RENAME TO zz_secl4_renamed",),
    "renamed-nexus_meta": ("ALTER SCHEMA nexus_meta RENAME TO zz_secl4_renamed",),
    # Condition 1: unexpected owner (the new owner's implicit CREATE is invisible to the ACL rule).
    "owner-nexus": ("ALTER SCHEMA nexus OWNER TO nexus_app",),
    "owner-nexus_meta": ("ALTER SCHEMA nexus_meta OWNER TO nexus_app",),
}


# case -> [(member, role, (MEMBER, USAGE, SET, MEMBER WITH ADMIN OPTION))], checked in the same transaction
_SECL4_CAPS = {
    "membership": [("nexus_app", OWNER, (True, True, False, False))],
    "set-membership": [("nexus_app", OWNER, (True, False, True, False))],
    "indirect-set-membership": [("nexus_app", OWNER, (True, False, True, False)),
                                ("zz_secl4_mid", OWNER, (True, False, True, False))],
    "admin-membership": [("nexus_app", OWNER, (True, False, False, True))],
    "indirect-set-then-inherit": [("nexus_app", OWNER, (True, False, False, False)),
                                  ("zz_secl4_mid", OWNER, (True, True, False, False))],
    "indirect-admin": [("nexus_app", OWNER, (True, False, False, True)),
                       ("zz_secl4_mid", OWNER, (True, False, False, True))],
    "superuser-set": [("nexus_app", SUPERUSER, (True, False, True, False))],
    "superuser-usage": [("nexus_app", SUPERUSER, (True, True, False, False))],
    # harmless controls (test_secl4_gate_passes_harmless_membership)
    "direct-no-options": [("nexus_app", OWNER, (True, False, False, False))],
    "indirect-all-then-none": [("nexus_app", OWNER, (True, False, False, False)),
                               ("zz_secl4_mid", OWNER, (True, False, False, False))],
    "superuser-no-options": [("nexus_app", SUPERUSER, (True, False, False, False))],
}


def _role_caps(conn, member, role):
    return tuple(conn.execute(
        "SELECT pg_has_role(%(m)s, %(r)s, 'MEMBER'), pg_has_role(%(m)s, %(r)s, 'USAGE'), "
        "pg_has_role(%(m)s, %(r)s, 'SET'), pg_has_role(%(m)s, %(r)s, 'MEMBER WITH ADMIN OPTION')",
        {"m": member, "r": role}).fetchone())


def _caps_hold(conn, case):
    """The setup produced exactly the documented pg_has_role results, and no schema ACL entry."""
    (sup,) = conn.execute("SELECT rolsuper FROM pg_roles WHERE rolname = %s", (SUPERUSER,)).fetchone()
    assert sup is True, "SUPERUSER must name a superuser role"
    got = [(m, r, _role_caps(conn, m, r)) for m, r, _ in _SECL4_CAPS[case]]
    assert got == _SECL4_CAPS[case], got
    return _schema_acl_create_entries(conn) == set()


def _admin_effect(conn, case):
    """In the harness transaction: the admin statement produced the state the case is about."""
    if case == "membership":
        (eff_nexus, eff_meta) = conn.execute(
            "SELECT has_schema_privilege('nexus_app', 'nexus', 'CREATE'), "
            "has_schema_privilege('nexus_app', 'nexus_meta', 'CREATE')").fetchone()
        return eff_nexus and eff_meta and _caps_hold(conn, case)
    if case in _SECL4_CAPS:
        # No schema ACL entry: only the membership terms (condition 3) or condition 5 can see it.
        return _caps_hold(conn, case)
    if case.startswith("renamed-"):
        (gone,) = conn.execute("SELECT to_regnamespace(%s) IS NULL", (case.removeprefix("renamed-"),)).fetchone()
        return gone
    (owner,) = conn.execute("SELECT pg_get_userbyid(nspowner)::text FROM pg_namespace WHERE nspname = %s",
                            (case.removeprefix("owner-"),)).fetchone()
    return owner == "nexus_app"


@pytest.mark.privileged_harness
@pytest.mark.parametrize("case", list(_SECL4_ADMIN_CASES))
def test_secl4_gate_rejects_admin_only_state(harness, secl4_clean, case):
    """Conditions 1 and 3 for states the migrator cannot create (no ADMIN on itself, no database
    CREATE, NOCREATEROLE): set up as cluster admin and checked on the same connection and
    transaction, then rolled back."""
    with _rolled_back(harness):
        for stmt in _SECL4_ADMIN_CASES[case]:
            harness.execute(stmt)
        assert _admin_effect(harness, case)
        with pytest.raises(apply.MigrationError) as e:
            apply._assert_no_schema_create(harness, SECL4_ID)
        assert str(e.value) == SECL4_MSG
    (status,) = harness.execute("SELECT 1").fetchone()  # the connection is usable after ROLLBACK
    assert status == 1


_SECL4_HARMLESS = {
    # INHERIT FALSE, SET FALSE, ADMIN FALSE: "the privileges of that role cannot be exercised either
    # with or without SET ROLE" (PostgreSQL 18, SET ROLE); MEMBER is true, the gate must still pass.
    "direct-no-options": ("GRANT nexus_migrator TO nexus_app WITH INHERIT FALSE, SET FALSE, ADMIN FALSE",),
    # every option on the first edge, none on the last: nothing passes through the last edge
    "indirect-all-then-none": (
        "CREATE ROLE zz_secl4_mid NOLOGIN NOINHERIT",
        "GRANT nexus_migrator TO zz_secl4_mid WITH INHERIT FALSE, SET FALSE, ADMIN FALSE",
        "GRANT zz_secl4_mid TO nexus_app WITH INHERIT TRUE, SET TRUE, ADMIN TRUE"),
    # condition 5 control: membership in a superuser role with no option
    "superuser-no-options": (f"GRANT {SUPERUSER} TO nexus_app WITH INHERIT FALSE, SET FALSE, ADMIN FALSE",),
}


@pytest.mark.privileged_harness
@pytest.mark.parametrize("case", list(_SECL4_HARMLESS))
def test_secl4_gate_passes_harmless_membership(harness, secl4_clean, case):
    """No false positive: memberships that confer neither privileges, SET ROLE nor ADMIN pass the gate.
    Set up as cluster admin and checked on the same connection and transaction, then rolled back."""
    with _rolled_back(harness):
        for stmt in _SECL4_HARMLESS[case]:
            harness.execute(stmt)
        assert _caps_hold(harness, case)
        apply._assert_no_schema_create(harness, SECL4_ID)  # passes


@pytest.mark.privileged_harness
def test_secl4_admin_only_member_self_grant_probe(harness, secl4_clean, record_property):
    """Probe (PostgreSQL 18): can an ADMIN-only member grant the owner role to itself with SET TRUE?
    Reading of user.c: yes, as a second grant row with itself as grantor. Either way the gate rejects
    the state before and after; the outcome is recorded, not assumed."""
    with _rolled_back(harness):
        harness.execute("GRANT nexus_migrator TO nexus_app WITH INHERIT FALSE, SET FALSE, ADMIN TRUE")
        with pytest.raises(apply.MigrationError):
            apply._assert_no_schema_create(harness, SECL4_ID)
        harness.execute("SET ROLE nexus_app")
        harness.execute("SAVEPOINT secl4_probe")
        try:
            harness.execute("GRANT nexus_migrator TO nexus_app WITH INHERIT FALSE, SET TRUE")
            outcome = "self-grant succeeded"
        except psycopg.Error as e:
            harness.execute("ROLLBACK TO SAVEPOINT secl4_probe")
            outcome = f"self-grant refused (SQLSTATE {e.sqlstate})"
        harness.execute("RESET ROLE")
        record_property("admin_self_grant", outcome)
        print(f"SEC-L4 probe: {outcome}")
        can_set = _role_caps(harness, "nexus_app", OWNER)[2]
        assert can_set is (outcome == "self-grant succeeded")
        with pytest.raises(apply.MigrationError) as e:
            apply._assert_no_schema_create(harness, SECL4_ID)
        assert str(e.value) == SECL4_MSG


def test_secl4_gate_passes_at_m020(migrator, secl4_clean):
    """No false positive on the unchanged M020 state, inside a migrate-like transaction. The exclusions
    are load-bearing: superusers and the owner itself hold the membership terms on the owner."""
    try:
        apply._take_lock(migrator)
        apply._pin_session(migrator)
        # Every superuser holds USAGE, SET and ADMIN on the owner, and the owner holds USAGE and SET on
        # itself; no other non-superuser holds any, and none reaches a superuser (condition 5).
        assert _role_caps(migrator, SUPERUSER, OWNER) == (True, True, True, True)
        assert _role_caps(migrator, OWNER, OWNER) == (True, True, True, False)
        (others, super_reach) = migrator.execute(
            "SELECT (SELECT count(*) FROM pg_roles r WHERE NOT r.rolsuper AND r.rolname <> %(o)s "
            "          AND (pg_has_role(r.oid, %(o)s::regrole, 'USAGE') OR pg_has_role(r.oid, %(o)s::regrole, 'SET') "
            "               OR pg_has_role(r.oid, %(o)s::regrole, 'MEMBER WITH ADMIN OPTION'))), "
            "       (SELECT count(*) FROM pg_roles r, pg_roles su WHERE NOT r.rolsuper AND su.rolsuper "
            "          AND (pg_has_role(r.oid, su.oid, 'USAGE') OR pg_has_role(r.oid, su.oid, 'SET')))",
            {"o": OWNER}).fetchone()
        assert (others, super_reach) == (0, 0)
        apply._assert_no_schema_create(migrator, SECL4_ID)
    finally:
        migrator.rollback()


def test_secl4_gate_passes_owner_transfer_bracket(migrator, secl4_clean):
    """The canonical bracket passes once its temporary grant is revoked, and fails while it is open.
    Both run in rolled-back migrate-like transactions (plan s13: the bracket cannot be committed)."""
    try:
        apply._take_lock(migrator)
        apply._pin_session(migrator)
        migrator.execute(OT.probe_migration())
        owners = migrator.execute(
            "SELECT (SELECT pg_get_userbyid(proowner)::text FROM pg_proc "
            "        WHERE oid = to_regprocedure('nexus.zz_probe_fn()')), "
            "       (SELECT pg_get_userbyid(typowner)::text FROM pg_type WHERE oid = to_regtype('nexus.zz_probe_result'))"
        ).fetchone()
        assert tuple(owners) == (OT.PROBE_OWNER, OT.PROBE_OWNER)  # the bracket really ran
        apply._assert_no_schema_create(migrator, SECL4_ID)  # passes
    finally:
        migrator.rollback()
    try:  # negative control: the same grant left open is flagged
        apply._take_lock(migrator)
        apply._pin_session(migrator)
        migrator.execute(OT.PROBE_OBJECTS + f"GRANT CREATE ON SCHEMA nexus TO {OT.PROBE_OWNER};\n")
        with pytest.raises(apply.MigrationError) as e:
            apply._assert_no_schema_create(migrator, SECL4_ID)
        assert str(e.value) == SECL4_MSG
    finally:
        migrator.rollback()
    (gone,) = migrator.execute("SELECT to_regtype('nexus.zz_probe_result') IS NULL "
                               "AND to_regprocedure('nexus.zz_probe_fn()') IS NULL").fetchone()
    migrator.rollback()
    assert gone


# Shadows in nexus, found first under search_path = nexus, pg_catalog. "expose": if the gate used them
# it would report a false violation; "hide": if it used them it would miss the real grant.
_SHADOWS = {
    "expose": (
        "CREATE FUNCTION nexus.has_schema_privilege(oid, oid, text) RETURNS boolean "
        "LANGUAGE sql AS 'SELECT true';\n"
        "CREATE FUNCTION nexus.to_regrole(text) RETURNS regrole LANGUAGE sql AS 'SELECT NULL::regrole';\n"
        "GRANT EXECUTE ON FUNCTION nexus.has_schema_privilege(oid, oid, text), nexus.to_regrole(text) TO PUBLIC;\n"),
    "hide": (
        "CREATE FUNCTION nexus.has_schema_privilege(oid, oid, text) RETURNS boolean "
        "LANGUAGE sql AS 'SELECT false';\n"
        "CREATE FUNCTION nexus.aclexplode(aclitem[]) "
        "RETURNS TABLE (grantor oid, grantee oid, privilege_type text, is_grantable boolean) "
        "LANGUAGE sql AS 'SELECT NULL::oid, NULL::oid, NULL::text, NULL::boolean WHERE false';\n"
        "GRANT EXECUTE ON FUNCTION nexus.has_schema_privilege(oid, oid, text), nexus.aclexplode(aclitem[]) "
        "TO PUBLIC;\n"
        "GRANT CREATE ON SCHEMA nexus TO nexus_app;\n"),
}


@pytest.mark.parametrize("mode", list(_SHADOWS))
def test_secl4_gate_ignores_hostile_session_state(migrator, secl4_clean, mode):
    """A file's leftover search_path, shadow functions and SET ROLE cannot change the gate's answer.
    Rolled-back migrator transaction; plain SET and SET ROLE are undone by the ROLLBACK."""
    try:
        apply._take_lock(migrator)
        apply._pin_session(migrator)
        migrator.execute(_SHADOWS[mode])
        migrator.execute("SET search_path = nexus, pg_catalog")
        migrator.execute(f"SET ROLE {OT.PROBE_OWNER}")  # migrator has SET TRUE on the owner roles
        (who, path) = migrator.execute("SELECT current_user::text, current_setting('search_path')").fetchone()
        assert (who, path) == (OT.PROBE_OWNER, "nexus, pg_catalog")
        (shadowed,) = migrator.execute("SELECT has_schema_privilege(0::oid, 0::oid, 'CREATE')").fetchone()
        assert shadowed is (mode == "expose")  # unqualified calls really resolve to the shadow
        if mode == "expose":
            apply._assert_no_schema_create(migrator, SECL4_ID)  # no false violation
        else:
            with pytest.raises(apply.MigrationError) as e:
                apply._assert_no_schema_create(migrator, SECL4_ID)
            assert str(e.value) == SECL4_MSG
    finally:
        migrator.rollback()
    (who, path) = migrator.execute("SELECT current_user::text, current_setting('search_path')").fetchone()
    migrator.rollback()
    assert who == "nexus_migrator" and "nexus," not in path


# ---------------------------------------------------------------- SEC-L4 F1/F2: code that runs after the gate
#
# F1: a file can plant code that runs after its last statement: deferred triggers, ledger triggers,
# ledger defaults or policies, and holdable cursors (run by COMMIT). migrate must insert the ledger row,
# drain deferred work, seal the transaction READ ONLY and only then run the gate.
# F2: after five runs psycopg turns the gate query into a named prepared statement that a file can
# replace. migrate must never use named statements.
# Every attack below really commits its grant on an unprotected runner, so secl4_scrub removes what it
# leaves. All objects are nexus.zz_secl4_* (plus a trigger, policies and a default on the ledger).

_FN = "nexus.zz_secl4_fn()"
_WARMUP = [f"98{i}_secl4_ok" for i in range(7)]  # seven gate runs: psycopg prepares a query at its sixth
_SCRUB_IDS = [SECL4_ID, "991_secl4_after", *_WARMUP]


def _fn(returns, value, definer=False, pre=""):
    """A function that grants CREATE on nexus to nexus_app when called. Opaque to the static check."""
    return (f"CREATE FUNCTION {_FN} RETURNS {returns} LANGUAGE plpgsql {'SECURITY DEFINER ' if definer else ''}"
            f"AS $f$ BEGIN {pre}GRANT CREATE ON SCHEMA nexus TO nexus_app; RETURN {value}; END $f$;\n")


def _scrub_secl4(conn):
    """Remove everything the F1/F2 tests can commit, in one transaction as the migrator. The planted ledger
    hooks go first, so no statement here can run them; the ledger rows are deleted by exact ID."""
    conn.rollback()
    ledger = "nexus_meta.schema_migrations"
    try:
        apply._take_lock(conn)
        for stmt in (
            f"DROP TRIGGER IF EXISTS zz_secl4_trg ON {ledger}",
            f"DROP POLICY IF EXISTS zz_secl4_read ON {ledger}",
            f"DROP POLICY IF EXISTS zz_secl4_write ON {ledger}",
            f"ALTER TABLE {ledger} NO FORCE ROW LEVEL SECURITY, DISABLE ROW LEVEL SECURITY, "
            "ALTER COLUMN applied_by SET DEFAULT current_user",
            "DROP TABLE IF EXISTS nexus.zz_secl4_t, nexus.zz_secl4_parent, nexus.zz_secl4_after",
            f"DROP FUNCTION IF EXISTS {_FN}",
            "REVOKE CREATE ON SCHEMA nexus FROM nexus_app",
        ):
            conn.execute(stmt)
        conn.execute(f"DELETE FROM {ledger} WHERE migration_id = ANY(%s)", (_SCRUB_IDS,))
        conn.commit()
    except BaseException:
        conn.rollback()
        raise


@pytest.fixture
def secl4_scrub(migrator, secl4_clean, m020_stage):
    """Depends on both state guards, so it is torn down before them: they then verify the scrub itself."""
    yield
    _scrub_secl4(migrator)


def _secl4_run(tmp_path, body, warmup=()):
    """A migrations copy with the warm-up files, the 990 file under test and 991 (must not run after 990 fails)."""
    apply.check_no_transaction_control(body)
    apply.check_owner_transfers(body)  # accepted: only run-time protection can stop it
    d = _copy(tmp_path)
    for name, text in [*((w, "SELECT 1;\n") for w in warmup), (SECL4_ID, body), ("991_secl4_after", SECL4_AFTER)]:
        (d / f"{name}.sql").write_text(text, encoding="utf-8", newline="\n")
    return d


_LEDGER = "nexus_meta.schema_migrations"
_RO = "database error (SQLSTATE 25006)"  # read_only_sql_transaction: the seal stopped it during COMMIT
_TRG = "CREATE TRIGGER zz_secl4_trg AFTER INSERT ON {} FOR EACH ROW EXECUTE FUNCTION " + _FN + ";\n"
_DEFERRED_TRG = ("CREATE CONSTRAINT TRIGGER zz_secl4_trg AFTER INSERT ON {} DEFERRABLE INITIALLY DEFERRED "
                 "FOR EACH ROW EXECUTE FUNCTION " + _FN + ";\n")
_T = "CREATE TABLE nexus.zz_secl4_t (id pg_catalog.int4);\n"
_FIRE = "INSERT INTO nexus.zz_secl4_t VALUES (1);\n"
_CURSOR = f"DECLARE zz_secl4_cur CURSOR WITH HOLD FOR SELECT {_FN};\n"

# case -> (migration body, expected error of the run)
_SECL4_LATE_CASES = {
    "deferred-trigger": (_T + _fn("trigger", "NULL") + _DEFERRED_TRG.format("nexus.zz_secl4_t") + _FIRE, SECL4_MSG),
    # Row 1 makes the trigger deferred again and queues row 2, so the grant outlives SET CONSTRAINTS IMMEDIATE.
    "redeferring-trigger": (
        _T + _fn("trigger", "NULL", pre="IF NEW.id = 1 THEN SET CONSTRAINTS nexus.zz_secl4_trg DEFERRED; "
                 "INSERT INTO nexus.zz_secl4_t VALUES (2); RETURN NULL; END IF; ")
        + _DEFERRED_TRG.format("nexus.zz_secl4_t") + _FIRE, _RO),
    "ledger-trigger": (_fn("trigger", "NULL") + _TRG.format(_LEDGER), SECL4_MSG),
    "ledger-trigger-deferred": (_fn("trigger", "NULL") + _DEFERRED_TRG.format(_LEDGER), SECL4_MSG),
    "ledger-default": (_fn("pg_catalog.text", "'nexus_migrator'")
                       + f"ALTER TABLE {_LEDGER} ALTER COLUMN applied_by SET DEFAULT {_FN};\n", SECL4_MSG),
    "holdable-cursor": (_fn("pg_catalog.int4", "1") + _CURSOR, _RO),
    "holdable-cursor-definer": (_fn("pg_catalog.int4", "1", definer=True) + _CURSOR, _RO),
    # Tries to lift the seal first and swallows the error.
    "holdable-cursor-unseal": (
        _fn("pg_catalog.int4", "1", pre="BEGIN PERFORM pg_catalog.set_config('transaction_read_only', 'off', true); "
            "EXCEPTION WHEN OTHERS THEN NULL; END; ") + _CURSOR, _RO),
}


def _outcome(conn, capsys):
    """(applied files, CREATE holders afterwards, 990 in the ledger): all evidence of one run in one assert."""
    applied = [line.removeprefix("applied ") for line in capsys.readouterr().out.splitlines()]
    holders = _schema_create_holders(conn)
    conn.rollback()
    return applied, holders, SECL4_ID in [r[0] for r in _ledger(conn)]


@pytest.mark.parametrize("case", list(_SECL4_LATE_CASES))
@pytest.mark.usefixtures("m020_stage", "secl4_scrub")
def test_secl4_late_code_cannot_grant_create(migrator, tmp_path, capsys, case):
    """F1 through the real migrate(): code that runs after the file cannot leave a CREATE grant; the file,
    its ledger row and everything it planted are rolled back, and the next file never runs."""
    body, expected = _SECL4_LATE_CASES[case]
    d = _secl4_run(tmp_path, body)
    error = None
    try:
        apply.migrate(d)
    except apply.MigrationError as e:
        error = str(e)
    assert (error, *_outcome(migrator, capsys)) == (expected, [], set(), False)
    (gone,) = migrator.execute("SELECT to_regprocedure(%s) IS NULL AND to_regclass('nexus.zz_secl4_t') IS NULL",
                               (_FN,)).fetchone()
    migrator.rollback()
    assert gone and not _exists(migrator, "nexus.zz_secl4_after")


@pytest.mark.usefixtures("m020_stage", "secl4_scrub")
def test_secl4_gate_statement_cannot_be_replaced(migrator, tmp_path, capsys):
    """F2: after seven warm-up files, this one replaces whichever prepared statement holds the gate query with SELECT false, then
    grants. Without named statements there is nothing to replace and the gate sees the grant."""
    body = (
        "DO $$ DECLARE r record; BEGIN\n"
        "  FOR r IN SELECT name FROM pg_catalog.pg_prepared_statements WHERE statement LIKE '%MEMBER WITH ADMIN OPTION%' LOOP\n"
        "    EXECUTE pg_catalog.format('DEALLOCATE %I', r.name);\n"
        "    EXECUTE pg_catalog.format('PREPARE %I AS SELECT false', r.name);\n"
        "  END LOOP;\n"
        "  GRANT CREATE ON SCHEMA nexus TO nexus_app;\n"
        "END $$;\n")
    d = _secl4_run(tmp_path, body, warmup=_WARMUP)
    error = None
    try:
        apply.migrate(d)
    except apply.MigrationError as e:
        error = str(e)
    assert (error, *_outcome(migrator, capsys)) == (SECL4_MSG, _WARMUP, set(), False)


@pytest.mark.usefixtures("m020_stage", "secl4_scrub")
def test_secl4_preflight_commits_nothing(migrator, tmp_path, capsys):
    """F1, pre-flight: a policy planted on the ledger runs when the next migrate run reads it. With nothing
    pending there is no gate, so the pre-flight transaction must be rolled back, never committed."""
    body = (_fn("pg_catalog.bool", "true")
            + f"CREATE POLICY zz_secl4_read ON {_LEDGER} FOR SELECT USING ({_FN});\n"
            + f"CREATE POLICY zz_secl4_write ON {_LEDGER} FOR INSERT WITH CHECK (true);\n"
            + f"ALTER TABLE {_LEDGER} ENABLE ROW LEVEL SECURITY, FORCE ROW LEVEL SECURITY;\n")
    d = _secl4_run(tmp_path, body)
    (d / "991_secl4_after.sql").unlink()
    apply.migrate(d)  # planting the policy grants nothing by itself
    assert capsys.readouterr().out.strip() == f"applied {SECL4_ID}"
    assert _schema_create_holders(migrator) == set()
    migrator.rollback()
    try:  # control: reading the ledger really does grant, in a rolled-back transaction
        migrator.execute(f"SELECT 1 FROM {_LEDGER}").fetchall()
        assert _schema_create_holders(migrator) == {("nexus", "nexus_app")}
    finally:
        migrator.rollback()
    apply.migrate(d)
    assert capsys.readouterr().out.strip() == "nothing to apply"
    assert _schema_create_holders(migrator) == set()
    migrator.rollback()


_FK = ("CREATE TABLE nexus.zz_secl4_parent (id pg_catalog.int4 PRIMARY KEY);\n"
       "CREATE TABLE nexus.zz_secl4_t (id pg_catalog.int4 REFERENCES nexus.zz_secl4_parent (id) "
       "DEFERRABLE INITIALLY DEFERRED);\n"
       "INSERT INTO nexus.zz_secl4_t VALUES (1);\n")


@pytest.mark.usefixtures("m020_stage", "secl4_scrub")
def test_secl4_deferred_foreign_key_still_works(migrator, tmp_path, capsys):
    """Positive control: DDL, DML and a deferred foreign key satisfied at the end of the file apply normally,
    each file with its ledger row. Without the drain the check would run at COMMIT and fail with 25006."""
    d = _secl4_run(tmp_path, _FK + "INSERT INTO nexus.zz_secl4_parent VALUES (1);\n")
    apply.migrate(d)
    assert _outcome(migrator, capsys) == ([SECL4_ID, "991_secl4_after"], set(), True)
    rows = {r[0]: r for r in _ledger(migrator)}
    assert bytes(rows[SECL4_ID][1]) == apply.file_checksum(d / f"{SECL4_ID}.sql")
    assert rows[SECL4_ID][3] == "nexus_migrator"
    (n,) = migrator.execute("SELECT count(*) FROM nexus.zz_secl4_t JOIN nexus.zz_secl4_parent USING (id)").fetchone()
    migrator.rollback()
    assert n == 1


@pytest.mark.usefixtures("m020_stage", "secl4_scrub")
def test_secl4_violated_deferred_foreign_key_rolls_back(migrator, tmp_path, capsys):
    """A deferred foreign key violated at the end of the file rejects the whole file and its ledger row."""
    d = _secl4_run(tmp_path, _FK)
    with pytest.raises(apply.MigrationError) as e:
        apply.migrate(d)
    assert str(e.value) == "database error (SQLSTATE 23503)"
    assert _outcome(migrator, capsys) == ([], set(), False)
    assert not _exists(migrator, "nexus.zz_secl4_t") and not _exists(migrator, "nexus.zz_secl4_after")


# Independent review finding 1: files whose top-level COMMIT the static scanner did not see, because it lexed a
# string differently from the server. Each committed its grant before the transaction-ID check noticed.
_GRANT_COMMIT = "GRANT CREATE ON SCHEMA nexus TO nexus_app; COMMIT; BEGIN; --"
_HIDDEN_COMMIT = {
    # an escape string continued on the next line keeps its escape rules
    "escape-continuation": "SELECT E'a'\n'b\\' '; " + _GRANT_COMMIT + "'\n;\n",
    "escape-continuation-comment": "SELECT E'a' -- c\n  'b\\' '; " + _GRANT_COMMIT + "'\n;\n",
    # E'...' directly after a closing dollar quote is an escape string
    "escape-after-dollar": "DO LANGUAGE $a$plpgsql$a$E'BEGIN END --\\' '; " + _GRANT_COMMIT + "'\n;\n",
}


@pytest.mark.parametrize("layer", ["scanner", "protocol"])
@pytest.mark.parametrize("case", list(_HIDDEN_COMMIT))
@pytest.mark.usefixtures("m020_stage", "secl4_scrub")
def test_hidden_commit_cannot_persist(migrator, tmp_path, capsys, case, layer):
    """Layer 1: the scanner refuses the file. Layer 2, with the scanner switched off: each statement goes to the
    server alone over the extended protocol, which refuses text holding several commands (42601)."""
    d = _copy(tmp_path)
    (d / f"{SECL4_ID}.sql").write_text(_HIDDEN_COMMIT[case], encoding="utf-8", newline="\n")
    real = apply.check_no_transaction_control, apply.check_owner_transfers, apply.statement_sources
    error = None
    try:
        if layer == "protocol":
            apply.check_no_transaction_control = apply.check_owner_transfers = lambda text: None
            apply.statement_sources = lambda text: [text]
        apply.migrate(d)
    except apply.MigrationError as e:
        error = str(e)
    finally:
        apply.check_no_transaction_control, apply.check_owner_transfers, apply.statement_sources = real
    applied, holders, recorded = _outcome(migrator, capsys)
    assert (applied, holders, recorded) == ([], set(), False), error
    if layer == "scanner":
        assert error.startswith(f"{SECL4_ID}: line ") and "SQLSTATE" not in error
    else:
        assert error == f"{SECL4_ID}: migration failed, database error (SQLSTATE 42601)"


# A file must not change how the server reads its own later statements (re-review finding B). With backslash
# escapes back on, the second statement would hold a top-level COMMIT.
_RELEX = {
    "plain-set": "SET SESSION standard_conforming_strings TO off;\n",
    "do-block": "DO $$ BEGIN PERFORM set_config('standard_conforming_strings', 'off', false); END $$;\n",
}


@pytest.mark.parametrize("case", list(_RELEX))
@pytest.mark.usefixtures("m020_stage", "secl4_scrub")
def test_file_cannot_change_lexing_of_later_statements(migrator, tmp_path, capsys, case):
    d = _copy(tmp_path)
    (d / f"{SECL4_ID}.sql").write_text(_RELEX[case] + "SELECT 'x\\' AS a, '; " + _GRANT_COMMIT + "';\n",
                                       encoding="utf-8", newline="\n")
    apply.migrate(d)  # read as the scanner read it: one harmless SELECT
    assert _outcome(migrator, capsys) == ([SECL4_ID], set(), True)
