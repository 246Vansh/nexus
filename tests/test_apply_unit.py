"""Unit tests for scripts/apply.py segment safety (no database)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import apply  # noqa: E402


@pytest.mark.parametrize("body", [
    "CREATE/**/DATABASE x; SELECT 1",
    "create  -- c\n database x; select 1;",
    "CREATE DATABASE x; CREATE ROLE y;",
])
def test_create_database_with_other_statement_refused(body):
    with pytest.raises(SystemExit) as e:
        apply.check_segments([("postgres", body)])
    assert apply.HINT in str(e.value)


@pytest.mark.parametrize("body", ["CREATE DATABASE x", "-- a; b\nCREATE DATABASE x;\n", "/* ; */ CREATE DATABASE x;"])
def test_lone_create_database_accepted(body):
    apply.check_segments([("postgres", body)])


def test_other_multistatement_segments_allowed():
    apply.check_segments([("nexus_g2", "REVOKE ALL ON SCHEMA public FROM PUBLIC; SELECT 1;")])


def _env(**over):
    env = {f"{r.upper()}_PASSWORD": "x" * 43 for r in apply.g2db.LOGIN_ROLES}
    env.update(over)
    return env


def test_valid_passwords_accepted():
    apply.check_passwords(_env())


@pytest.mark.parametrize("value", ["", "abc123XYZ", "x" * 31])
def test_empty_or_short_password_refused_naming_only_key(value):
    with pytest.raises(SystemExit) as e:
        apply.check_passwords(_env(NEXUS_APP_PASSWORD=value))
    msg = str(e.value)
    assert "NEXUS_APP_PASSWORD" in msg and apply.HINT in msg
    if value:
        assert value not in msg


def test_missing_password_key_refused():
    env = _env()
    del env["NEXUS_MAILER_PASSWORD"]
    with pytest.raises(SystemExit) as e:
        apply.check_passwords(env)
    assert "NEXUS_MAILER_PASSWORD" in str(e.value)


# ================================================================ Task 2: ledger, scanner, migrate (no DB)

import hashlib  # noqa: E402
import re  # noqa: E402
from types import SimpleNamespace  # noqa: E402

import psycopg  # noqa: E402

MigrationError = apply.MigrationError
IDENTITY = "current_user"
CREATE_CHECK = "pg_catalog.has_schema_privilege"  # marks the SEC-L4 gate query
DRAIN, SEAL = "SET CONSTRAINTS ALL IMMEDIATE", "SET TRANSACTION READ ONLY"
# what migrate runs after a file, in order (SEC-L4, F1)
# The server lexes each statement with the session's current settings, which an earlier one may have changed.
LEXING_PINS = ["SET LOCAL standard_conforming_strings = on", "SET LOCAL client_encoding = 'UTF8'"]
FILE_STMT = ["pin", "pin", "file"]
AFTER_FILE = ["xact", "insert", "drain", "seal", "seal_check", "create_check"]


# ---------------------------------------------------------------- checksum, discover, plan

def test_checksum_normalises_line_endings(tmp_path):
    lf, crlf, cr = tmp_path / "a.sql", tmp_path / "b.sql", tmp_path / "c.sql"
    lf.write_bytes(b"SELECT 1;\nSELECT 2;\n")
    crlf.write_bytes(b"SELECT 1;\r\nSELECT 2;\r\n")
    cr.write_bytes(b"SELECT 1;\rSELECT 2;\r")
    assert apply.file_checksum(lf) == apply.file_checksum(crlf) == apply.file_checksum(cr)
    assert apply.file_checksum(lf) == hashlib.sha256(b"SELECT 1;\nSELECT 2;\n").digest()
    assert len(apply.file_checksum(lf)) == 32
    changed = tmp_path / "d.sql"
    changed.write_bytes(b"SELECT 1;\nSELECT 3;\n")
    assert apply.file_checksum(changed) != apply.file_checksum(lf)
    bad = tmp_path / "e.sql"
    bad.write_bytes(b"SELECT '\xff';\n")
    with pytest.raises(MigrationError):
        apply.file_checksum(bad)


def test_discover_orders_and_rejects_duplicates(tmp_path):
    for name in ("020_b.sql", "010_a.sql", "000_constants.md", "030_c.sql"):
        (tmp_path / name).write_text("SELECT 1;\n", encoding="utf-8")
    assert [p.name for p in apply.discover(tmp_path)] == ["010_a.sql", "020_b.sql", "030_c.sql"]
    (tmp_path / "010_other.sql").write_text("SELECT 1;\n", encoding="utf-8")
    with pytest.raises(MigrationError) as e:
        apply.discover(tmp_path)
    assert "010" in str(e.value)


def _files(tmp_path, *names):
    out = []
    for n in names:
        p = tmp_path / f"{n}.sql"
        p.write_text(f"SELECT '{n}';\n", encoding="utf-8")
        out.append(p)
    return out


def test_plan_pending_after_applied(tmp_path):
    f010, f020 = _files(tmp_path, "010_a", "020_b")
    assert apply.plan_pending([f010, f020], {"010_a": apply.file_checksum(f010)}) == [f020]
    assert apply.plan_pending([f010, f020], {p.stem: apply.file_checksum(p) for p in (f010, f020)}) == []
    assert apply.plan_pending([f010, f020], {}) == [f010, f020]


def test_plan_rejects_changed_missing_out_of_order(tmp_path):
    f010, f015, f020 = _files(tmp_path, "010_a", "015_late", "020_b")
    good = {"010_a": apply.file_checksum(f010), "020_b": apply.file_checksum(f020)}
    with pytest.raises(MigrationError, match="010_a.*changed checksum"):
        apply.plan_pending([f010, f020], {**good, "010_a": b"\x00" * 32})
    with pytest.raises(MigrationError, match="010_a.*applied migration missing"):
        apply.plan_pending([f020], good)
    with pytest.raises(MigrationError, match="015_late.*out of order"):
        apply.plan_pending([f010, f015, f020], good)


# ---------------------------------------------------------------- scanner (s3.5.1)

REJECTED_FORMS = [
    "BEGIN;", "begin work;", "START TRANSACTION;", "COMMIT;", "commit prepared 'x';", "END;", "ROLLBACK;",
    "rollback to savepoint s;", "ABORT;", "SAVEPOINT s;", "RELEASE s;", "PREPARE TRANSACTION 'x';",
]


def _variants(form):
    bare = form.rstrip(";")
    return [
        form,                                   # alone
        "SELECT 1;\n" + form,                   # after a valid statement
        "/* x */ " + form,                      # leading block comment
        "-- x\n" + form,                        # leading line comment
        bare,                                   # no trailing ';' at end of file
        "SELECT 1;\n" + bare,
    ]


@pytest.mark.parametrize("text", [v for f in REJECTED_FORMS for v in _variants(f)])
def test_transaction_control_in_migration_rejected(text):
    with pytest.raises(MigrationError) as e:
        apply.check_no_transaction_control(text)
    msg = str(e.value)
    assert "line " in msg
    assert text.strip() not in msg


@pytest.mark.parametrize("text", [
    "SELECT 'COMMIT';",
    "SELECT 'it''s; COMMIT';",
    "SELECT E'\\'; COMMIT; ';",
    'SELECT 1 AS "COMMIT";',
    'CREATE TABLE t ("COMMIT" int);',
    "SELECT $$ BEGIN COMMIT; END; $$;",
    "SELECT $fn$ a; $$ COMMIT; $$ b; COMMIT; $fn$;",
    "SELECT 1; -- COMMIT;\nSELECT 2;",
    "SELECT 1 /* COMMIT; */;",
    "SELECT 1 /* /* COMMIT; */ ; ROLLBACK; */;",
    "PREPARE q AS SELECT 1;",
    "DO $$ BEGIN PERFORM 1; END $$;",
    "SELECT U&'COMMIT; \\0041', B'01', X'1F', N'COMMIT;';",
    'SELECT U&"COMMIT;" FROM t;',
])
def test_scanner_accepts_quoted_and_commented_keywords(text):
    apply.check_no_transaction_control(text)


def _rejected_line(text):
    with pytest.raises(MigrationError) as e:
        apply.check_no_transaction_control(text)
    return str(e.value)


def test_scanner_splits_correctly():
    assert len(apply.scan_statements("SELECT ';'; COMMIT;")) == 2
    assert "line 1" in _rejected_line("SELECT ';'; COMMIT;")
    # $1 is a positional parameter and a$b is an identifier: neither opens a dollar quote
    assert len(apply.scan_statements("SELECT $1; SELECT 2")) == 2
    assert len(apply.scan_statements("SELECT a$b$c; COMMIT;")) == 2
    _rejected_line("SELECT a$b$c; COMMIT;")
    # a dollar quote ends only at the exact (case-sensitive) tag
    assert len(apply.scan_statements("SELECT $a$ x $A$; COMMIT; $a$; COMMIT;")) == 2
    _rejected_line("SELECT $a$ x $A$; COMMIT; $a$; COMMIT;")
    # E'\\' : the escaped backslash closes the string, so COMMIT is top level
    _rejected_line("SELECT E'\\\\'; COMMIT;")
    # '\' under standard strings: the backslash is ordinary, the string closes at the second quote
    _rejected_line("SELECT '\\'; COMMIT;")
    # line numbers point at the offending statement
    assert "line 3" in _rejected_line("SELECT 1;\n\nCOMMIT;\n")
    assert apply.scan_statements("  ;; SELECT 1 ;\n -- tail\n") == ["SELECT 1"]


@pytest.mark.parametrize("text, line", [
    ("SELECT 1;\nSELECT 'secret-a;\n", 2),
    ("SELECT 1;\nSELECT E'secret-b\\';\n", 2),
    ('SELECT "secret-c;\n', 1),
    ("SELECT 1;\n\nSELECT $$ secret-d;\n", 3),
    ("SELECT $tag$ secret-e; $TAG$;\n", 1),
    ("SELECT 1; /* secret-f\n", 1),
    ("/* /* secret-g */\nSELECT 1;\n", 1),
    ("CREATE FUNCTION f() RETURNS int LANGUAGE sql\nBEGIN ATOMIC\n  SELECT 1;\nEND;\n", 2),
    ("SELECT 1;\nSELECT 'a\x00b';\n", 2),
    ("SELECT 1;\n\\c other_db\nSELECT 2;\n", 2),
], ids=["quote", "escape-quote", "ident", "dollar", "tagged-dollar", "comment", "nested-comment",
        "begin-atomic", "nul", "psql-meta"])
def test_scanner_fails_closed(text, line):
    with pytest.raises(MigrationError) as e:
        apply.scan_statements(text)
    msg = str(e.value)
    assert f"line {line}" in msg
    assert "secret" not in msg and "SELECT" not in msg and "ATOMIC" not in msg and "other_db" not in msg


# ---------------------------------------------------------------- migrate with a fake connection

class FakeCursor:
    def __init__(self, rows):
        self._rows = rows

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)


class FakeConn:
    """Records every statement per transaction; answers migrate's queries from in-memory state."""

    def __init__(self, *, user="nexus_migrator", superuser=False, ledger=None, regclass="nexus_meta.schema_migrations",
                 ledger_reads=None, xact_ids=None, fail_on=None, lock_error_on=None, session_ok=None,
                 error_cls=psycopg.errors.DivisionByZero, schema_create=None, sealed=None):
        self.user, self.superuser, self.regclass = user, superuser, regclass
        self.ledger = dict(ledger or {})
        self.ledger_reads = list(ledger_reads) if ledger_reads is not None else None
        self.xact_ids = list(xact_ids) if xact_ids is not None else None
        self.fail_on, self.lock_error_on = fail_on, lock_error_on
        self.session_ok = list(session_ok) if session_ok is not None else None
        self.schema_create = list(schema_create) if schema_create is not None else None  # SEC-L4 answers
        self.sealed = list(sealed) if sealed is not None else None  # read-only check answers
        self.prepare_threshold = 5  # psycopg's default
        self.thresholds = []  # the value in force at each execute
        self.error_cls = error_cls
        self.txs = [[]]
        self.calls = []
        self.pending_inserts = {}
        self.files_executed = []
        self.closed = False
        self.advisory_calls = 0

    @property
    def statements(self):
        return [s for tx in self.txs for s, _ in tx]

    def _end(self, what):
        self.calls.append(what)
        if self.txs[-1]:
            self.txs.append([])

    def commit(self):
        self.ledger.update(self.pending_inserts)
        self.pending_inserts = {}
        self._end("commit")

    def rollback(self):
        self.pending_inserts = {}
        self._end("rollback")

    def close(self):
        self.closed = True

    def execute(self, query, params=None, *, binary=None):
        q = str(query)
        self.txs[-1].append((q, params))
        self.calls.append("execute")
        self.thresholds.append(self.prepare_threshold)
        if q in (DRAIN, SEAL):
            if self.fail_on == q:
                raise self.error_cls()
            return FakeCursor([])
        if "'transaction_read_only'" in q:
            return FakeCursor([(self.sealed.pop(0) if self.sealed else True,)])
        if q.startswith("SET LOCAL "):
            return FakeCursor([])
        if CREATE_CHECK in q:
            return FakeCursor([(self.schema_create.pop(0) if self.schema_create else False,)])
        if "current_setting('standard_conforming_strings')" in q:
            return FakeCursor([(self.session_ok.pop(0) if self.session_ok else True,)])
        if IDENTITY in q and "rolsuper" in q:
            return FakeCursor([(self.user, self.superuser)])
        if "set_config" in q:
            return FakeCursor([(apply.MIGRATE_LOCK_TIMEOUT,)])
        if "pg_advisory_xact_lock" in q:
            self.advisory_calls += 1
            if self.lock_error_on is not None and self.advisory_calls == self.lock_error_on:
                raise psycopg.errors.LockNotAvailable()
            return FakeCursor([(None,)])
        if "to_regclass" in q:
            return FakeCursor([(self.regclass,)])
        if q.lstrip().upper().startswith("LOCK TABLE"):
            return FakeCursor([])
        if "pg_current_xact_id" in q:
            return FakeCursor([(self.xact_ids.pop(0) if self.xact_ids else "100",)])
        if "INSERT INTO nexus_meta.schema_migrations" in q:
            self.pending_inserts[params[0]] = params[1]
            return FakeCursor([])
        if "FROM nexus_meta.schema_migrations" in q:
            state = self.ledger_reads.pop(0) if self.ledger_reads else self.ledger
            return FakeCursor(sorted(state.items()))
        assert binary is True and params is None, "migration statements must use the extended protocol"
        self.files_executed.append(q)
        if self.fail_on and self.fail_on in q:
            raise self.error_cls()
        return FakeCursor([])


def _dir(tmp_path, files, name="m"):
    d = tmp_path / name
    d.mkdir()
    for name, body in files.items():
        (d / name).write_text(body, encoding="utf-8", newline="\n")
    return d


TWO = {"010_a.sql": "CREATE TABLE nexus.a (id uuid);\n", "020_b.sql": "CREATE TABLE nexus.b (id uuid);\n"}


@pytest.fixture
def fake(monkeypatch):
    """Install with fake(**kw). From setup on, real migrator connections are refused, so a test that
    requests fake but forgets to install it can never reach a database (fix round 2)."""
    made = []

    def refuse(*a, **k):
        raise AssertionError("fake requested but not installed: call fake(...) before migrate()")
    monkeypatch.setattr(apply.g2db, "migrator_conn", refuse)

    def install(**kw):
        conn = FakeConn(**kw)

        def factory(*a, **k):
            made.append(conn)
            return conn
        monkeypatch.setattr(apply.g2db, "migrator_conn", factory)
        return conn
    install.made = made
    return install


def _kind(stmt):
    if stmt in (DRAIN, SEAL):
        return "drain" if stmt == DRAIN else "seal"
    if "'transaction_read_only'" in stmt:
        return "seal_check"
    if stmt.startswith("SET LOCAL "):
        return "pin"
    if CREATE_CHECK in stmt:
        return "create_check"
    if "current_setting('standard_conforming_strings')" in stmt:
        return "session_check"
    if IDENTITY in stmt and "rolsuper" in stmt:
        return "identity"
    for marker, kind in (("set_config", "set_config"), ("pg_advisory_xact_lock", "advisory"),
                         ("to_regclass", "regclass"), ("pg_current_xact_id", "xact"),
                         ("INSERT INTO nexus_meta.schema_migrations", "insert"),
                         ("FROM nexus_meta.schema_migrations", "read")):
        if marker in stmt:
            return kind
    if stmt.lstrip().upper().startswith("LOCK TABLE"):
        return "lock_table"
    return "file"


def test_static_check_runs_before_any_db_access(tmp_path, fake):
    conn = fake()
    d = _dir(tmp_path, {"010_a.sql": "SELECT 1;\n", "020_b.sql": "SELECT 2;\nCOMMIT;\n"})
    with pytest.raises(MigrationError) as e:
        apply.migrate(d)
    assert "020_b" in str(e.value) and "line 2" in str(e.value)
    assert [_kind(s) for s in conn.statements] == ["identity"]
    assert conn.files_executed == []


def test_advisory_lock_is_first_in_every_transaction(tmp_path, fake, capsys):
    conn = fake()
    apply.migrate(_dir(tmp_path, TWO))
    txs = [[(_kind(s), p) for s, p in tx] for tx in conn.txs if tx]
    assert len(txs) == 3  # pre-flight + one per file
    for i, tx in enumerate(txs):
        kinds = [k for k, _ in tx]
        a = kinds.index("advisory")
        assert kinds[:a] == (["identity", "set_config"] if i == 0 else ["set_config"]), kinds
        assert tx[a][1] == apply.MIGRATE_LOCK_KEY
        assert tx[a - 1][1] == (apply.MIGRATE_LOCK_TIMEOUT,)
        # then the session pin and its check, and only then the ledger (M1)
        assert kinds[a + 1:a + 6] == ["pin", "pin", "pin", "session_check", "regclass"], kinds
        assert all(k not in ("regclass", "lock_table", "read", "file", "insert") for k in kinds[:a + 4])
    for s in conn.statements:
        assert "pg_advisory_lock" not in s and "pg_advisory_unlock" not in s
        if "set_config" in s:
            assert "'lock_timeout'" in s and "true" in s
    assert conn.ledger.keys() == {"010_a", "020_b"}
    assert "applied 010_a" in capsys.readouterr().out


def test_migrate_sets_own_lock_timeout(tmp_path, fake):
    conn = fake()
    apply.migrate(_dir(tmp_path, TWO))
    assert len(fake.made) == 1
    for tx in [t for t in conn.txs if t]:
        assert any("set_config" in s and p == (apply.MIGRATE_LOCK_TIMEOUT,) for s, p in tx)
    conn2 = fake(lock_error_on=1)
    with pytest.raises(MigrationError, match="lock timeout"):
        apply.migrate(_dir(tmp_path, TWO, name="m2"))
    assert conn2.calls[-1] == "rollback"
    assert conn2.files_executed == []
    assert [_kind(s) for s in conn2.statements] == ["identity", "set_config", "advisory"]


def test_missing_ledger_rejected_after_lock(tmp_path, fake):
    conn = fake(regclass=None)
    with pytest.raises(MigrationError, match=r"ledger missing \(run bootstrap\)"):
        apply.migrate(_dir(tmp_path, TWO))
    kinds = [_kind(s) for s in conn.statements]
    assert kinds == ["identity", "set_config", "advisory", "pin", "pin", "pin", "session_check", "regclass"]
    assert conn.files_executed == [] and conn.ledger == {}
    assert conn.calls[-1] == "rollback"


@pytest.mark.parametrize("fresh", ["same", "higher"])
def test_concurrent_ledger_change_detected(tmp_path, fake, fresh):
    d = _dir(tmp_path, TWO)
    cs = apply.file_checksum(d / "010_a.sql")
    concurrent = {"010_a": cs} if fresh == "same" else {"030_z": b"\x01" * 32}
    conn = fake(ledger_reads=[{}, concurrent])
    with pytest.raises(MigrationError, match="ledger changed concurrently"):
        apply.migrate(d)
    assert conn.files_executed == []
    assert conn.calls[-1] == "rollback"
    assert conn.ledger == {}


def test_failure_rolls_back_file_and_ledger(tmp_path, fake, capsys):
    secret = "zz_marker_table_name"
    conn = fake(fail_on=secret)
    d = _dir(tmp_path, {**TWO, "030_c.sql": f"CREATE TABLE nexus.{secret} (id uuid);\nSELECT 1/0;\n",
                        "040_d.sql": "SELECT 4;\n"})
    with pytest.raises(MigrationError) as e:
        apply.migrate(d)
    assert "030_c" in str(e.value) and "SQLSTATE 22012" in str(e.value)
    assert conn.calls[-1] == "rollback"
    assert set(conn.ledger) == {"010_a", "020_b"}
    assert not any("SELECT 4" in s for s in conn.files_executed)
    out = capsys.readouterr()
    for text in (str(e.value), out.out, out.err):
        assert secret not in text and "1/0" not in text


def test_xact_id_change_detected(tmp_path, fake):
    conn = fake(xact_ids=["100", "101"])
    with pytest.raises(MigrationError, match="transaction ended inside migration"):
        apply.migrate(_dir(tmp_path, TWO))
    assert conn.calls[-1] == "rollback"
    assert conn.ledger == {}


@pytest.mark.parametrize("user, superuser", [("postgres", False), ("nexus_migrator", True)])
def test_migrate_refuses_wrong_identity(tmp_path, fake, user, superuser):
    conn = fake(user=user, superuser=superuser)
    with pytest.raises(MigrationError):
        apply.migrate(_dir(tmp_path, TWO))
    assert [_kind(s) for s in conn.statements] == ["identity"]
    assert conn.files_executed == []


# ---------------------------------------------------------------- fix round 1: M1 (session state) and R-L2

def test_session_state_pinned_and_checked_in_every_transaction(tmp_path, fake):
    conn = fake()
    apply.migrate(_dir(tmp_path, TWO))
    txs = [tx for tx in conn.txs if tx]
    assert len(txs) == 3
    for tx in txs:
        stmts = [q for q, _ in tx]
        kinds = [_kind(q) for q in stmts]
        a = kinds.index("pin")
        assert kinds[a - 2:a] == ["set_config", "advisory"]
        assert stmts[a:a + 3] == [*LEXING_PINS, "SET LOCAL search_path = pg_catalog, pg_temp"]
        assert kinds[a + 3] == "session_check"
        check = stmts[a + 3]
        assert "current_user OPERATOR(pg_catalog.=) 'nexus_migrator'" in check
        assert "pg_catalog.current_setting('search_path') OPERATOR(pg_catalog.=) 'pg_catalog, pg_temp'" in check
        if "file" in kinds:
            f = kinds.index("file")
            assert f > a + 3 and stmts[f - 2:f] == LEXING_PINS  # again before every file statement


@pytest.mark.parametrize("session_ok, txs_before_failure", [([False], 0), ([True, False], 1)],
                         ids=["pre-flight", "per-file"])
def test_wrong_session_state_rejected_before_execution(tmp_path, fake, session_ok, txs_before_failure):
    conn = fake(session_ok=session_ok)
    with pytest.raises(MigrationError) as e:
        apply.migrate(_dir(tmp_path, TWO))
    assert "session state check failed" in str(e.value)
    assert conn.files_executed == []
    assert conn.ledger == {}
    assert conn.calls[-1] == "rollback"
    failing = [tx for tx in conn.txs if tx][-1]
    assert [_kind(q) for q, _ in failing][-1] == "session_check"  # nothing after the failed check


def test_catalog_calls_are_schema_qualified(tmp_path, fake):
    conn = fake()
    apply.migrate(_dir(tmp_path, TWO))
    names = ("set_config", "pg_advisory_xact_lock", "to_regclass", "pg_current_xact_id", "current_setting",
             "pg_roles", "pg_namespace", "aclexplode", "has_schema_privilege", "pg_default_acl", "to_regrole",
             "count", "pg_has_role")
    checked = 0
    for q in conn.statements:
        if _kind(q) == "file":
            continue
        for name in names:
            for m in re.finditer(name, q):
                checked += 1
                assert q[:m.start()].endswith("pg_catalog."), (name, q)
        assert _kind(q) == "pin" or " = " not in q, q  # operators qualified too
    assert checked >= 10


class _LeakyError(psycopg.errors.SyntaxError):
    """A server error whose message_primary echoes SQL text (ruling R-L2)."""

    @property
    def diag(self):
        return SimpleNamespace(message_primary='syntax error at or near "zz_secret_col"')


def test_error_output_is_sqlstate_and_fixed_reason_only(tmp_path, fake, capsys):
    fake(fail_on="zz_trigger", error_cls=_LeakyError)
    d = _dir(tmp_path, {"010_a.sql": "SELECT zz_trigger;\n"})
    with pytest.raises(MigrationError) as e:
        apply.migrate(d)
    msg = str(e.value)
    assert msg == "010_a: migration failed, database error (SQLSTATE 42601)"
    out = capsys.readouterr()
    for text in (msg, out.out, out.err):
        assert "zz_secret_col" not in text and "syntax error" not in text and "zz_trigger" not in text


# ---------------------------------------------------------------- owner-transfer bracket (s3.5.2, C1)

import owner_transfer  # noqa: E402

OWNER = "nexus_mail_prepare_owner"
CANONICAL = owner_transfer.bracket(
    OWNER, ["TYPE nexus.mail_prepare_result", "FUNCTION nexus.mail_prepare(uuid, bigint, text)"])
G = f"GRANT CREATE ON SCHEMA nexus TO {OWNER};\n"
A = f"ALTER FUNCTION nexus.f(uuid) OWNER TO {OWNER};\n"
R = f"REVOKE CREATE ON SCHEMA nexus FROM {OWNER};\n"


@pytest.mark.parametrize("text", [
    CANONICAL,
    owner_transfer.bracket("nexus_invitation_lookup", ["FUNCTION nexus.f(bytea)"])
    + owner_transfer.bracket("nexus_token_consume_owner", ["FUNCTION nexus.g(text, bytea)"]),
    "grant  create\n on schema nexus to NEXUS_MAIL_PREPARE_OWNER;\n"
    "alter type nexus.t owner to nexus_mail_prepare_owner;\n"
    "revoke create on schema nexus from nexus_mail_prepare_owner;\n",
    "CREATE TABLE nexus.a (id uuid);\nALTER TABLE nexus.a OWNER TO nexus_migrator;\n",
    "GRANT SELECT (created_at) ON nexus.users TO nexus_app;\n",
    "-- GRANT CREATE ON SCHEMA nexus TO nexus_app;\nSELECT 'ALTER FUNCTION f() OWNER TO nexus_app';\n",
    'GRANT SELECT ("Id", tenant_id), UPDATE (name) ON nexus.tenants TO nexus_app;\n',
    "ALTER TABLE nexus.a OWNER TO nexus_migrator, ADD COLUMN b int;\n",
    "-- caf\u00e9\nSELECT 'caf\u00e9', $\u00e9$ \u017f $\u00e9$;\n",
], ids=["canonical", "two-brackets", "case-and-whitespace", "owner-to-migrator", "column-created_at",
        "quoted-and-commented", "quoted-column-list", "owner-to-migrator-then-add-column", "non-ascii-quoted"])
def test_owner_transfer_bracket_accepted(text):
    apply.check_no_transaction_control(text)
    apply.check_owner_transfers(text)


@pytest.mark.parametrize("text, line, reason", [
    (G + A, 1, "not revoked in the same migration"),
    (A, 1, "outside a temporary CREATE bracket"),
    (G + R + A, 3, "outside a temporary CREATE bracket"),
    (R, 1, "does not match the open grant"),
    (G + "REVOKE CREATE ON SCHEMA nexus FROM nexus_mail_token_owner;\n", 2, "does not match the open grant"),
    (G + G, 2, "while another is open"),
    (G + "CREATE TABLE nexus.zz (id uuid);\n" + R, 2, "only ALTER FUNCTION/TYPE"),
    (G + "ALTER TABLE nexus.tasks OWNER TO nexus_mail_prepare_owner;\n" + R, 2, "only ALTER FUNCTION/TYPE"),
    (G + "ALTER FUNCTION nexus.f(uuid) OWNER TO nexus_mail_token_owner;\n" + R, 2, "only ALTER FUNCTION/TYPE"),
    (G + "ALTER FUNCTION public.f(uuid) OWNER TO nexus_mail_prepare_owner;\n" + R, 2, "only ALTER FUNCTION/TYPE"),
    (G + "SET ROLE nexus_mail_prepare_owner;\n" + R, 2, "only ALTER FUNCTION/TYPE"),
    ("GRANT CREATE ON SCHEMA nexus TO nexus_app;\n", 1, "only to an owner role"),
    ("GRANT CREATE ON SCHEMA nexus TO nexus_migrator;\n", 1, "only to an owner role"),
    ("GRANT CREATE ON SCHEMA nexus_meta TO nexus_mail_prepare_owner;\n", 1, "temporary owner-transfer grant"),
    ('GRANT CREATE ON SCHEMA "nexus" TO nexus_mail_prepare_owner;\n', 1, "temporary owner-transfer grant"),
    ("GRANT USAGE, CREATE ON SCHEMA nexus TO nexus_mail_prepare_owner;\n", 1, "temporary owner-transfer grant"),
    ("GRANT ALL ON SCHEMA nexus TO nexus_app;\n", 1, "temporary owner-transfer grant"),
    ("GRANT ALL PRIVILEGES ON nexus.tasks TO nexus_app;\n", 1, "temporary owner-transfer grant"),
    ("GRANT CREATE ON DATABASE nexus_g2 TO nexus_app;\n", 1, "temporary owner-transfer grant"),
    ("ALTER DEFAULT PRIVILEGES FOR ROLE nexus_migrator GRANT CREATE ON SCHEMAS TO nexus_app;\n", 1,
     "temporary owner-transfer grant"),
    ('GRANT "create" ON SCHEMA nexus TO nexus_app;\n', 1, "temporary owner-transfer grant"),
    ('GRANT USAGE, "CREATE" ON SCHEMA nexus TO nexus_app;\n', 1, "temporary owner-transfer grant"),
    ('ALTER DEFAULT PRIVILEGES FOR ROLE nexus_migrator GRANT "create" ON SCHEMAS TO nexus_app;\n', 1,
     "temporary owner-transfer grant"),
    ("GRANT TEMPORARY ON DATABASE nexus_g2 TO nexus_app;\n", 1, "temporary owner-transfer grant"),
    ("GRANT nexus_mail_prepare_owner TO nexus_app;\n", 1, "without a readable privilege list"),
    ('GRANT\n"create"\n/* x */ON SCHEMA nexus TO nexus_app;\n', 1, "temporary owner-transfer grant"),
    ("ALTER FUNCTION nexus.f(uuid) OWNER TO nexus_app;\n", 1, "outside a temporary CREATE bracket"),
    ('ALTER FUNCTION nexus.f(uuid) OWNER TO "nexus_mail_prepare_owner";\n', 1, "outside a temporary CREATE bracket"),
    ("SELECT 1;\nREASSIGN OWNED BY nexus_migrator TO nexus_mail_prepare_owner;\n", 2, "REASSIGN OWNED"),
    # L-3: OWNER TO before the end of the statement
    ("ALTER TABLE nexus.tasks OWNER TO nexus_app, ADD COLUMN zz int;\n", 1, "outside a temporary CREATE bracket"),
    ("ALTER TABLE nexus.tasks OWNER TO nexus_mail_prepare_owner, ALTER COLUMN id SET NOT NULL;\n", 1,
     "outside a temporary CREATE bracket"),
    ("ALTER TABLE nexus.tasks OWNER TO nexus_app , OWNER TO nexus_migrator;\n", 1,
     "outside a temporary CREATE bracket"),
    # L-7: characters that Python folds to ASCII letters and PostgreSQL does not (long s, Kelvin sign)
    ("GRANT \u017fELECT ON nexus.tasks TO nexus_app;\n", 1, "non-ASCII character"),
    ("SELECT 1;\n\u017fET ROLE nexus_mail_prepare_owner;\n", 2, "non-ASCII character"),
    ("GRANT CREATE ON SCHEMA nexus TO nexus_to\u212aen_consume_owner;\n", 1, "non-ASCII character"),
], ids=["no-revoke", "alter-without-grant", "alter-after-revoke", "revoke-without-grant", "revoke-other-role",
        "nested-grant", "other-statement-inside", "table-owner-inside", "other-owner-inside", "other-schema-inside",
        "set-role-inside", "grant-to-runtime-role", "grant-to-migrator", "grant-on-nexus-meta", "quoted-schema",
        "grant-list-with-create", "grant-all-schema", "grant-all-table", "grant-create-database",
        "default-privileges-create", "quoted-create", "quoted-create-in-list", "default-privileges-quoted",
        "temporary", "role-membership-grant", "quoted-create-odd-spacing", "owner-to-runtime-role", "owner-to-quoted-role", "reassign-owned",
        "owner-to-then-add-column", "owner-to-then-set-not-null", "two-owner-to", "long-s-privilege", "long-s-set-role",
        "kelvin-role"])
def test_owner_transfer_bracket_rejected(text, line, reason):
    with pytest.raises(MigrationError) as e:
        apply.check_owner_transfers(text)
    msg = str(e.value)
    assert msg.startswith(f"line {line}: ") and reason in msg, msg
    assert "nexus." not in msg and "nexus_" not in msg  # fixed reason, never SQL text or names


def test_owner_transfer_check_runs_before_any_db_access(tmp_path, fake):
    conn = fake()
    d = _dir(tmp_path, {"010_a.sql": "SELECT 1;\n", "060_x.sql": "SELECT 1;\n" + G + A})
    with pytest.raises(MigrationError) as e:
        apply.migrate(d)
    assert str(e.value) == "060_x: line 2: temporary CREATE grant is not revoked in the same migration"
    assert [_kind(s) for s in conn.statements] == ["identity"]
    assert conn.files_executed == []
    assert conn.calls[-1] == "rollback"


def test_owner_transfer_bracket_runs_as_one_file_transaction(tmp_path, fake):
    """The whole bracket, grant to assertion, is sent as one statement string inside the file's transaction,
    between the ledger re-read and the ledger insert: a failure anywhere rolls the grant back."""
    conn = fake()
    apply.migrate(_dir(tmp_path, {"060_x.sql": CANONICAL}))
    tx = [_kind(s) for s, _ in [t for t in conn.txs if t][1]]
    n = len(apply.scan_statements(CANONICAL))
    assert n == 5 and tx[-6 - 3 * n:] == FILE_STMT * n + AFTER_FILE and tx.count("file") == n
    assert conn.files_executed == apply.statement_sources(CANONICAL)


def test_owner_transfer_failure_rolls_back_whole_file(tmp_path, fake):
    conn = fake(fail_on="REVOKE CREATE")
    with pytest.raises(MigrationError):
        apply.migrate(_dir(tmp_path, {"060_x.sql": CANONICAL}))
    assert conn.calls[-1] == "rollback" and conn.ledger == {}


# ---------------------------------------------------------------- rule 8 coverage (review of ddf23fa, Low)

import inspect  # noqa: E402

RULE8_REASON = "GRANT statement without a readable privilege list is not allowed"
RULE8_CASE = "GRANT/**/nexus_mail_prepare_owner\nTO nexus_app WITH ADMIN OPTION;\n"  # role-membership grant


def _without_rule8():
    """check_owner_transfers with only rule 8's raise removed (a mutant built from the live source)."""
    src = inspect.getsource(apply.check_owner_transfers)
    target = f'raise _fail_at(sql_text, at, "{RULE8_REASON}")'
    assert src.count(target) == 1, "rule 8 not found: update this test with the code"
    ns = dict(vars(apply))
    exec(compile(src.replace(target, "pass"), apply.__file__, "exec"), ns)
    return ns["check_owner_transfers"]


def test_rule8_rejects_role_membership_grant_with_comment_and_newline():
    apply.check_no_transaction_control(RULE8_CASE)  # not a transaction-control statement
    with pytest.raises(MigrationError) as e:
        apply.check_owner_transfers(RULE8_CASE)
    assert str(e.value) == f"line 1: {RULE8_REASON}"  # rule 8's reason, not another rule's


def test_rule8_is_the_only_rule_that_rejects_it():
    _without_rule8()(RULE8_CASE)  # no other rule rejects it: without rule 8 it is accepted
    with pytest.raises(MigrationError):
        _without_rule8()(G + A)  # the mutant still enforces the other rules


def test_fake_fixture_refuses_real_connections_until_installed(tmp_path, fake):
    """Runtime half of the per-test rule (test_migration_guard_unit.test_apply_unit_migrate_tests_request_fake)."""
    with pytest.raises(AssertionError, match="not installed"):
        apply.migrate(_dir(tmp_path, TWO))
    conn = fake()
    apply.migrate(_dir(tmp_path, TWO, name="m2"))
    assert fake.made == [conn]


# ---------------------------------------------------------------- SEC-L4 gate (plan s13): schema CREATE before commit

GATE_MSG = "{}: schema CREATE held after migration"
# Passes both static checks: the grant is inside a DO body, which the scanner sees only as a placeholder.
DO_GRANT = {s: f"DO $$ BEGIN EXECUTE 'GRANT CREATE ON SCHEMA {s} TO nexus_app'; END $$;\n"
            for s in ("nexus", "nexus_meta")}


def _file_txs(conn):
    """Kinds per per-file transaction (the first non-empty transaction is the pre-flight)."""
    return [[_kind(s) for s, _ in tx] for tx in [t for t in conn.txs if t][1:]]


def test_create_check_order_per_file(tmp_path, fake):
    """file -> transaction-ID check -> ledger insert -> drain -> READ ONLY -> its check -> CREATE check -> commit,
    once per file, nothing in between (F1: nothing a file planted runs unseen after the CREATE check)."""
    conn = fake()
    apply.migrate(_dir(tmp_path, TWO))
    txs = _file_txs(conn)
    assert len(txs) == 2
    for kinds in txs:
        f = kinds.index("file")
        assert kinds[f - 3:] == ["xact", *FILE_STMT, *AFTER_FILE], kinds
        assert kinds.count("create_check") == 1
    assert "create_check" not in [_kind(s) for s, _ in [t for t in conn.txs if t][0]]  # not in pre-flight
    assert conn.calls[-1] == "commit" and conn.ledger.keys() == {"010_a", "020_b"}


@pytest.mark.parametrize("violation", [True, None], ids=["violation", "null-fails-closed"])
def test_create_check_positive_rolls_back(tmp_path, fake, capsys, violation):
    """A flagged file is rolled back with no ledger row; later files are not attempted; earlier ones stay."""
    conn = fake(schema_create=[False, violation])
    d = _dir(tmp_path, {**TWO, "030_c.sql": "SELECT 3;\n"})
    with pytest.raises(MigrationError) as e:
        apply.migrate(d)
    assert str(e.value) == GATE_MSG.format("020_b")
    assert conn.calls[-1] == "rollback"
    assert conn.calls[-2] == "execute"  # rolled back straight after the check, no commit in between
    assert set(conn.ledger) == {"010_a"}
    last = [_kind(s) for s, _ in [t for t in conn.txs if t][-1]]
    assert last[-1] == "create_check"
    assert not any("SELECT 3" in s for s in conn.files_executed)
    assert "applied 020_b" not in capsys.readouterr().out


@pytest.mark.parametrize("schema", ["nexus", "nexus_meta"])
def test_create_check_message_fixed(tmp_path, fake, capsys, schema):
    """The message is the fixed s13 reason: no SQL text, schema, role or privilege values."""
    body = DO_GRANT[schema]
    apply.check_no_transaction_control(body)
    apply.check_owner_transfers(body)  # the static checks accept it: only the gate can stop it
    conn = fake(schema_create=[True])
    with pytest.raises(MigrationError) as e:
        apply.migrate(_dir(tmp_path, {"010_a.sql": body}))
    msg = str(e.value)
    assert msg == "010_a: schema CREATE held after migration"
    out = capsys.readouterr()
    for text in (out.out, out.err, msg.removeprefix("010_a: ")):
        for leak in ("nexus_app", "GRANT", "EXECUTE", "DO $$", "nexus_meta", "nexus."):
            assert leak not in text
    assert conn.ledger == {} and conn.calls[-1] == "rollback"


def test_create_check_runs_without_bracket(tmp_path, fake):
    """Every file is checked, not only files with an owner-transfer bracket."""
    conn = fake(schema_create=[True])
    with pytest.raises(MigrationError, match="schema CREATE held after migration"):
        apply.migrate(_dir(tmp_path, {"010_a.sql": "CREATE TABLE nexus.a (id uuid);\n"}))
    assert "GRANT" not in conn.files_executed[0]
    assert conn.ledger == {}


def test_create_check_runs_after_bracket(tmp_path, fake):
    """Negative case: a correct bracket (grant revoked in the same file) passes the gate and commits."""
    conn = fake(schema_create=[False])
    apply.migrate(_dir(tmp_path, {"060_x.sql": CANONICAL}))
    assert _file_txs(conn)[0][-6:] == AFTER_FILE
    assert set(conn.ledger) == {"060_x"} and conn.calls[-1] == "commit"


def test_create_check_query_covers_both_schemas_and_all_rules():
    """The gate query names both schemas and each approved check, fully qualified (plan s13, SEC-L4)."""
    q = apply._SCHEMA_CREATE_CHECK_SQL
    assert "'nexus'" in q and "'nexus_meta'" in q
    assert "pg_catalog.to_regrole('nexus_migrator')" in q and "OPERATOR(pg_catalog.<>) 2" in q  # 1. exist + owner
    assert "pg_catalog.aclexplode(s.nspacl)" in q and "privilege_type OPERATOR(pg_catalog.=) 'CREATE'" in q  # 2.
    assert "pg_catalog.has_schema_privilege(r.oid, s.oid, 'CREATE')" in q and "NOT r.rolsuper" in q  # 3.
    for priv in ("USAGE", "SET", "MEMBER WITH ADMIN OPTION"):  # 3. owner reachable or grantable
        assert f"pg_catalog.pg_has_role(r.oid, s.nspowner, '{priv}')" in q
    assert "'MEMBER')" not in q  # plain MEMBER would flag memberships that confer nothing
    for priv in ("USAGE", "SET"):  # 5. a superuser reachable
        assert f"pg_catalog.pg_has_role(r.oid, su.oid, '{priv}')" in q
    assert "pg_catalog.pg_default_acl" in q and "defaclobjtype OPERATOR(pg_catalog.=) 'n'" in q  # 4.
    bare = re.sub(r"OPERATOR\(pg_catalog\.(=|<>)\)", "", q)
    assert not re.search(r"[=<>]", bare), "unqualified operator in gate query"
    assert "search_path" not in q and "current_user" not in q  # independent of session state the file can change


def test_create_check_membership_terms_are_guarded_like_effective_create():
    """SET ROLE bypass: the three owner-membership terms (USAGE, SET, MEMBER WITH ADMIN OPTION) sit in
    the same EXISTS as effective CREATE, so they share its exclusions: superusers (always true for
    every term) and the owner itself (a member of itself) are not flagged."""
    q = apply._SCHEMA_CREATE_CHECK_SQL
    [block] = [b for b in q.split("OR EXISTS (") if "s.nspowner, 'USAGE'" in b]
    assert "FROM s, pg_catalog.pg_roles r" in block
    assert "NOT r.rolsuper" in block and "r.oid OPERATOR(pg_catalog.<>) s.nspowner" in block
    assert re.search(r"AND \(pg_catalog\.has_schema_privilege\(r\.oid, s\.oid, 'CREATE'\)\s+"
                     r"OR pg_catalog\.pg_has_role\(r\.oid, s\.nspowner, 'USAGE'\)\s+"
                     r"OR pg_catalog\.pg_has_role\(r\.oid, s\.nspowner, 'SET'\)\s+"
                     r"OR pg_catalog\.pg_has_role\(r\.oid, s\.nspowner, 'MEMBER WITH ADMIN OPTION'\)\)", block)
    assert "pg_has_role(s.nspowner" not in q  # member -> role direction: candidate first, owner second


def test_create_check_superuser_reach_term():
    """Rule 5: a non-superuser that inherits from, or can SET ROLE to, any superuser role is flagged;
    superusers themselves are not (each is trivially a member of itself and of every role)."""
    q = apply._SCHEMA_CREATE_CHECK_SQL
    [block] = [b for b in q.split("OR EXISTS (") if "su.rolsuper" in b]
    assert "FROM pg_catalog.pg_roles r, pg_catalog.pg_roles su" in block
    assert "NOT r.rolsuper AND su.rolsuper" in block
    assert re.search(r"AND \(pg_catalog\.pg_has_role\(r\.oid, su\.oid, 'USAGE'\)\s+"
                     r"OR pg_catalog\.pg_has_role\(r\.oid, su\.oid, 'SET'\)\)", block)
    assert "pg_has_role(su.oid" not in q


# ---------------------------------------------------------------- SEC-L4 F1/F2: drain, seal, no named statements

def test_preflight_is_rolled_back(tmp_path, fake, capsys):
    """The pre-flight only reads. It ends with ROLLBACK, so code planted on the ledger cannot persist anything."""
    conn = fake()
    d = _dir(tmp_path, TWO)
    apply.migrate(d)
    assert [c for c in conn.calls if c != "execute"] == ["rollback", "commit", "commit"]
    again = fake(ledger=conn.ledger)
    capsys.readouterr()
    apply.migrate(d)  # nothing pending: no commit at all
    assert "commit" not in again.calls and capsys.readouterr().out.strip() == "nothing to apply"


def test_named_prepared_statements_disabled_before_any_query(tmp_path, fake):
    """F2: prepare_threshold is None from the first statement on, so no query gets a replaceable name."""
    conn = fake()
    apply.migrate(_dir(tmp_path, TWO))
    assert conn.thresholds and set(conn.thresholds) == {None}


@pytest.mark.parametrize("answer", [False, None], ids=["read-write", "null-fails-closed"])
def test_unsealed_transaction_rolls_back(tmp_path, fake, answer):
    conn = fake(sealed=[answer])
    with pytest.raises(MigrationError) as e:
        apply.migrate(_dir(tmp_path, TWO))
    assert str(e.value) == "010_a: transaction not read-only before the final check"
    assert conn.calls[-1] == "rollback" and "commit" not in conn.calls and conn.ledger == {}
    assert _file_txs(conn)[-1][-1] == "seal_check"


@pytest.mark.parametrize("stmt", [DRAIN, SEAL])
def test_failing_drain_or_seal_rolls_back(tmp_path, fake, stmt):
    conn = fake(fail_on=stmt, error_cls=psycopg.errors.ForeignKeyViolation)
    with pytest.raises(MigrationError) as e:
        apply.migrate(_dir(tmp_path, TWO))
    assert str(e.value) == "database error (SQLSTATE 23503)"
    assert conn.calls[-1] == "rollback" and "commit" not in conn.calls and conn.ledger == {}


# ---------------------------------------------------------------- independent review finding 1: hidden COMMIT

@pytest.mark.parametrize("text, reason", [
    ("SELECT E'a'\n'b\\' '; COMMIT; --'\n;", "line 2: continued escape string"),
    ("SELECT e'a' -- c\n /* d */ 'b\\' '; COMMIT; --'\n;", "line 2: continued escape string"),
    ("DO LANGUAGE $a$plpgsql$a$E'x --\\' '; COMMIT; --'\n;", "transaction control"),
    ("SELECT \"a\"E'x\\' '; COMMIT; --'\n;", "transaction control"),
    ("SELECT 1$a$'$a$; COMMIT; --'", "transaction control"),
    # U+00A0, U+0085, U+3000: spaces for Python, identifier characters for the server
    ("SELECT 1 AS \u00a0$a$; COMMIT; --$a$;", "transaction control"),
    ("SELECT 1 AS \u0085E'\\'; COMMIT; --';", "transaction control"),
    ("SELECT 1 AS \u3000$a$; COMMIT; --$a$;", "transaction control"),
])
def test_scanner_sees_commit_hidden_by_lexing(text, reason):
    """Each text holds a top-level COMMIT for the server; the scanner must see it or refuse the file."""
    with pytest.raises(MigrationError) as e:
        apply.check_no_transaction_control(text)
    assert reason in str(e.value)


def test_scanner_still_accepts_ordinary_adjacent_strings():
    for text in ("SELECT 'a'\n'b; COMMIT'", "SELECT E'a\\'b', 'c; COMMIT'", "SELECT E'a' AS x\n, 'b'",
                 "SELECT a$b$c, name'x', 1e5"):
        assert len(apply.scan_statements(text)) == 1
        apply.check_no_transaction_control(text)


def test_statement_sources_are_exact():
    text = "-- head\nSELECT ';' ; ;\n/* ; */ DO $$ BEGIN; END $$;\nSELECT 2 -- tail ;\n"
    assert apply.statement_sources(text) == ["-- head\nSELECT ';' ", "\n/* ; */ DO $$ BEGIN; END $$", "\nSELECT 2 -- tail ;\n"]
    assert len(apply.scan_statements(text)) == 3
