"""CQ-3 (Step 10 review): migration tests must never change the real migration sequence.

No database. Two parts:
- the stage guard used by test_migrations.m020_stage, as a pure function of the ledger and files;
- a structural check that every test in test_migrations.py that runs migrate() requests that guard;
- (fix round 2) cleanup of probe residue left by an interrupted test, and a structural check that
  reaches apply through rebinding, dynamic import or a path to scripts/apply.py, with a per-test
  rule for test_apply_unit.py instead of a whole-file exemption.
"""
import ast
import sys

import psycopg
import pytest

import g2db
import migration_guard as MG

sys.path.insert(0, str(g2db.ROOT / "scripts"))
import apply  # noqa: E402  (file_checksum, scan_statements, _take_lock only)

H1, H2, HX = b"\x01" * 32, b"\x02" * 32, b"\xff" * 32
FILES = {"010_schema": H1, "020_tables": H2}


def test_guard_accepts_fully_applied_real_files():
    assert MG.before_reason(dict(FILES), FILES) is None


@pytest.mark.parametrize("ledger, why", [
    ({}, "empty"),                                            # freshly bootstrapped cluster (stage B0)
    ({"010_schema": H1}, "020_tables"),                       # 020 still pending: a copy would apply it
    ({"020_tables": H2}, "010_schema"),
    ({"010_schema": HX, "020_tables": H2}, "checksum"),       # file edited after being applied
    ({"010_schema": H1, "020_tables": H2, "900_x": H1}, "900_x"),  # ledger row with no real file
], ids=["b0-empty", "pending-020", "pending-010", "changed-checksum", "unknown-ledger-row"])
def test_guard_rejects_any_other_stage(ledger, why):
    reason = MG.before_reason(ledger, FILES)
    assert reason is not None and why in reason


def test_guard_requires_the_baseline_migrations():
    """Even with every file applied, the guard needs at least 010 and 020 (no stage below M020)."""
    assert MG.before_reason({"010_schema": H1}, {"010_schema": H1}) is not None
    assert MG.before_reason({}, {}) is not None


def test_guard_after_accepts_unchanged_state():
    assert MG.after_reason(dict(FILES), dict(FILES), FILES, dict(FILES)) is None


@pytest.mark.parametrize("after_ledger, after_files, why", [
    ({**FILES, "900_scs_off": H1}, FILES, "ledger"),          # a probe migration was committed
    ({"010_schema": H1}, FILES, "ledger"),                    # a ledger row disappeared
    ({"010_schema": HX, "020_tables": H2}, FILES, "ledger"),  # a ledger checksum changed
    (FILES, {"010_schema": HX, "020_tables": H2}, "files"),   # a real migration file changed
    (FILES, {**FILES, "030_new": H1}, "files"),               # a real migration file appeared
], ids=["probe-committed", "row-removed", "row-changed", "file-changed", "file-added"])
def test_guard_after_rejects_any_change(after_ledger, after_files, why):
    reason = MG.after_reason(dict(FILES), after_ledger, FILES, after_files)
    assert reason is not None and why in reason


GUARD = "m020_stage"
MIGRATE_CALLS = {"migrate", "_migrate"}


def _migrate_refs(tree) -> list[ast.AST]:
    """Every reference to apply.migrate / apply._migrate: called, passed as a callable, or via getattr."""
    refs = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr in MIGRATE_CALLS and getattr(node.value, "id", None) == "apply":
            refs.append(node)
        elif (isinstance(node, ast.Call) and getattr(node.func, "id", None) == "getattr" and len(node.args) >= 2
              and getattr(node.args[0], "id", None) == "apply"):
            refs.append(node)  # getattr(apply, <anything>): fail closed whatever the name
    return refs


def _calls_migrate(fn: ast.FunctionDef) -> bool:
    return bool(_migrate_refs(fn))


_DYNAMIC_LOADERS = {"__import__", "import_module", "run_path", "run_module", "spec_from_file_location",
                    "SourceFileLoader", "exec_module", "load_module", "reload"}


def _docstrings(tree) -> set[int]:
    ids = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                ids.add(id(first.value))
    return ids


_NAMESPACE_CALLS = {"exec", "eval", "compile", "globals", "locals"}


def _names_apply(value: str) -> bool:
    """A string that can name the apply module or script: 'apply' (`-m apply`, import_module),
    a path ending in /apply or \\apply (+ '.py' later), or anything containing apply.py."""
    return value == "apply" or "apply.py" in value or value.endswith(("/apply", "\\apply"))


def _escapes(tree) -> list[tuple[ast.AST, str]]:
    """Ways to reach apply that _migrate_refs cannot follow (fix round 2): `apply` used as a value
    (rebinding `ap = apply`, `vars(apply)`, passing it on), a dunder attribute (`apply.__dict__`),
    a dynamic import or module run whose target is not a constant clearly other than apply,
    `sys.modules`, exec/eval/compile/globals/locals, and any non-docstring string that can name the
    module or script (_names_apply: a subprocess, `-m apply` or runpy run)."""
    parents = {c: n for n in ast.walk(tree) for c in ast.iter_child_nodes(n)}
    docs = _docstrings(tree)
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id == "apply":
            par = parents.get(node)
            if isinstance(par, ast.Attribute) and par.value is node and not par.attr.startswith("__"):
                continue
            if (isinstance(par, ast.Call) and getattr(par.func, "id", None) == "getattr"
                    and par.args and par.args[0] is node):
                continue  # already a migrate reference (_migrate_refs), reported against its function
            out.append((node, "apply used as a value or through a dunder"))
        elif isinstance(node, ast.Call):
            f = node.func
            name = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else None
            if name in _NAMESPACE_CALLS and isinstance(f, ast.Name):
                out.append((node, f"namespace access via {name}"))
            elif name in _DYNAMIC_LOADERS:
                arg = node.args[0] if node.args else None
                if not (isinstance(arg, ast.Constant) and isinstance(arg.value, str) and "apply" not in arg.value):
                    out.append((node, f"dynamic load via {name}"))
        elif (isinstance(node, ast.Attribute) and node.attr == "modules"
              and getattr(node.value, "id", None) == "sys"):
            out.append((node, "sys.modules lookup"))
        elif (isinstance(node, ast.Constant) and isinstance(node.value, str) and _names_apply(node.value)
              and id(node) not in docs):
            out.append((node, "string naming apply"))
    return out


def _statement(tree) -> dict[int, str]:
    """id(node) -> ast.unparse of the innermost statement containing it."""
    where = {}
    for stmt in (n for n in ast.walk(tree) if isinstance(n, ast.stmt)):
        text = ast.unparse(stmt) if not isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) else None
        for n in ast.walk(stmt):
            if text is not None and (id(n) not in where or len(text) < len(where[id(n)])):
                where[id(n)] = text
    return where


def _enclosing(tree) -> dict[int, str]:
    """id(node) -> name of the innermost enclosing function (absent: module level)."""
    where = {}

    def visit(node, fn):
        for c in ast.iter_child_nodes(node):
            name = c.name if isinstance(c, (ast.FunctionDef, ast.AsyncFunctionDef)) else fn
            if name is not None:
                where[id(c)] = name
            visit(c, name)
    visit(tree, None)
    return where


def unguarded_migrate_calls(src: str, guard: str = GUARD, allow_escapes=()) -> list[str]:
    """Names of the functions (any nesting, methods included) that reference migrate without being a
    test that requests `guard`; `<module>` for module-level references; `import: ...` for any
    `from apply import` or aliased `import apply as X`; `escape: ...` for any other way to reach apply
    (_escapes), except an exact (function, statement source) pair listed in allow_escapes."""
    tree = ast.parse(src)
    out = []
    where, stmts = _enclosing(tree), _statement(tree)
    for node, why in _escapes(tree):
        fn = where.get(id(node), "<module>")
        if (fn, stmts.get(id(node))) not in allow_escapes:
            out.append(f"escape: {why} in {fn}")
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "apply":
            out.append("import: from apply import ...")
        elif isinstance(node, ast.Import) and any(a.name == "apply" and a.asname not in (None, "apply") for a in node.names):
            out.append("import: apply aliased")
    seen = set()
    for fn in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
        refs = _migrate_refs(fn)
        seen |= {id(r) for r in refs}
        if refs and not (fn.name.startswith("test_") and _requests_guard(fn, guard)):
            out.append(fn.name)
    if any(id(r) not in seen for r in _migrate_refs(tree)):
        out.append("<module>")
    return out


def _requests_guard(fn: ast.FunctionDef, guard: str = GUARD) -> bool:
    if guard in {a.arg for a in fn.args.args}:
        return True
    for dec in fn.decorator_list:
        if (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == "usefixtures"
                and any(isinstance(a, ast.Constant) and a.value == guard for a in dec.args)):
            return True
    return False


def test_every_migrate_test_is_guarded():
    tree = ast.parse((g2db.ROOT / "tests" / "test_migrations.py").read_text(encoding="utf-8"))
    fns = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
    helpers = [f.name for f in fns if not f.name.startswith("test_") and _calls_migrate(f)]
    assert helpers == [], f"helpers calling migrate (callers would escape this check): {helpers}"
    tests = [f for f in fns if f.name.startswith("test_") and _calls_migrate(f)]
    assert len(tests) >= 10
    unguarded = sorted(f.name for f in tests if not _requests_guard(f))
    assert unguarded == [], f"tests running migrate() without the {GUARD} guard: {unguarded}"


@pytest.mark.parametrize("src, bad", [
    ("import apply\n@pytest.mark.usefixtures('m020_stage')\ndef test_a(tmp_path):\n    apply.migrate(tmp_path)\n", []),
    ("import apply\ndef test_b(m020_stage):\n    apply.migrate()\n", []),
    ("import apply\ndef test_c():\n    pool.submit(apply.migrate)\n", ["test_c"]),
    ("import apply\ndef helper():\n    apply.migrate()\n", ["helper"]),
    ("import apply\nclass TestX:\n    def test_m(self):\n        apply._migrate(c, d)\n", ["test_m"]),
    ("from apply import migrate\ndef test_d(m020_stage):\n    migrate()\n", ["import"]),
    ("import apply as A\ndef test_e(m020_stage):\n    A.migrate()\n", ["import"]),
    ("import apply\ndef test_f():\n    getattr(apply, 'migrate')()\n", ["test_f"]),
    ("import apply\nm = apply.migrate\n", ["<module>"]),
    ("import apply\ndef test_g():\n    ap = apply\n    ap.migrate()\n", ["escape", "test_g"]),
    ("import apply\ndef test_h():\n    vars(apply)['migrate']()\n", ["escape", "test_h"]),
    ("import apply\ndef test_i():\n    apply.__dict__['migrate']()\n", ["escape", "test_i"]),
    ("import importlib\ndef test_j():\n    importlib.import_module('apply').migrate()\n", ["escape", "test_j"]),
    ("def test_k(name):\n    __import__(name).migrate()\n", ["escape", "test_k"]),
    ("import runpy\ndef test_l():\n    runpy.run_path(P)\n", ["escape", "test_l"]),
    ("import subprocess\ndef test_m():\n    subprocess.run(['python', 'scripts/apply.py', 'migrate'])\n",
     ["escape", "test_m"]),
    ("def test_n():\n    p = ROOT / 'scripts' / 'apply.py'\n", ["escape", "test_n"]),
    ("import apply\nap = apply\n", ["escape", "<module>"]),
    ("import apply\ndef helper():\n    ns = dict(vars(apply))\n", ["escape", "helper"]),
    ("import sys\ndef test_o():\n    sys.modules['apply'].migrate()\n", ["escape", "test_o"]),
    ("def test_p():\n    globals()['apply'].migrate()\n", ["escape", "test_p"]),
    ("def test_q():\n    exec('apply.migrate()')\n", ["escape", "test_q"]),
    ("import subprocess, sys\ndef test_r():\n    subprocess.run([sys.executable, '-m', 'apply', 'migrate'])\n",
     ["escape", "test_r"]),
    ("import subprocess\ndef test_s():\n    subprocess.run(['python', 'scripts/apply' + '.py'])\n", ["escape", "test_s"]),
    ("def test_t(capsys):\n    assert capsys.readouterr().out == 'nothing to apply'\n", []),
    ('"""Docstring that mentions scripts/apply.py."""\nimport pathlib\nP = __import__("pathlib")\n', []),
], ids=["usefixtures", "argument", "unguarded-callable", "helper", "class-method", "from-import", "alias",
        "getattr", "module-level", "rebind", "vars", "dunder-dict", "import-module", "dunder-import-dynamic",
        "runpy", "subprocess", "path-to-script", "module-rebind", "vars-in-helper", "sys-modules", "globals", "exec",
        "dash-m", "concat-path", "clean-docstring-and-import", "clean-message-text"])
def test_guard_check_negative_control(src, bad):
    found = unguarded_migrate_calls(src)
    assert [b for b in bad if not any(b in f for f in found)] == [] and bool(found) is bool(bad), found


# Per-module rules (fix round 2; was a whole-file exemption for test_apply_unit.py). In
# test_apply_unit.py every test that reaches migrate() must request `fake`, whose setup already
# refuses real connections (test_fake_fixture_refuses_real_connections_until_installed).
MODULE_GUARD = {"test_apply_unit.py": "fake"}
# Exact statements allowed to reach apply as a namespace (pinned, not the whole function):
# _without_rule8 builds a rule-8 mutant of check_owner_transfers from vars(apply) and apply.__file__.
# Any other statement, even inside _without_rule8, is reported.
ALLOWED_ESCAPES = {"test_apply_unit.py": {
    ("_without_rule8", "ns = dict(vars(apply))"),
    ("_without_rule8", "exec(compile(src.replace(target, 'pass'), apply.__file__, 'exec'), ns)"),
}}
# This module holds the checker and its negative-control sources (strings naming apply.py); it is
# checked separately: no migrate reference and no aliased import (test_checker_module_never_migrates).
SELF = "test_migration_guard_unit.py"


def test_every_migrate_call_in_any_test_module_is_guarded():
    """Every tests/test_*.py, with the per-module guard above; only this checker module is skipped."""
    scanned = []
    for path in sorted((g2db.ROOT / "tests").glob("test_*.py")):
        if path.name == SELF:
            continue
        scanned.append(path.name)
        found = unguarded_migrate_calls(path.read_text(encoding="utf-8"), MODULE_GUARD.get(path.name, GUARD),
                                        ALLOWED_ESCAPES.get(path.name, ()))
        assert found == [], (path.name, found)
    assert "test_apply_unit.py" in scanned and "test_migrations.py" in scanned and len(scanned) >= 6


def test_checker_module_never_migrates():
    tree = ast.parse((g2db.ROOT / "tests" / SELF).read_text(encoding="utf-8"))
    assert _migrate_refs(tree) == []
    assert [n for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module == "apply"] == []
    assert [a for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names
            if a.name == "apply" and a.asname not in (None, "apply")] == []


def test_allowed_escapes_are_pinned_to_statements():
    """Finding (fix round 2 review): an allow-list entry covers its exact statement, not its function."""
    src = ("import apply\ndef _without_rule8():\n    ns = dict(vars(apply))\n"
           "    vars(apply)['migrate']()\n")
    allowed = ALLOWED_ESCAPES["test_apply_unit.py"]
    found = unguarded_migrate_calls(src, "fake", allowed)
    assert len(found) == 1 and "_without_rule8" in found[0], found
    assert unguarded_migrate_calls("import apply\ndef _without_rule8():\n    ns = dict(vars(apply))\n",
                                   "fake", allowed) == []


def test_apply_unit_migrate_tests_request_fake():
    """Per-test, not per-file: every test_apply_unit.py function that reaches migrate() requests fake."""
    src = (g2db.ROOT / "tests" / "test_apply_unit.py").read_text(encoding="utf-8")
    fns = [n for n in ast.walk(ast.parse(src)) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    users = [f for f in fns if _calls_migrate(f)]
    assert len(users) >= 15
    assert [f.name for f in users if not (f.name.startswith("test_") and _requests_guard(f, "fake"))] == []


def test_apply_unit_rule_rejects_a_migrate_test_without_fake():
    """Negative control for the per-test rule."""
    src = "import apply\ndef test_a(tmp_path, fake):\n    apply.migrate(tmp_path)\ndef test_b(tmp_path):\n    apply.migrate(tmp_path)\n"
    assert unguarded_migrate_calls(src, "fake") == ["test_b"]
    assert unguarded_migrate_calls(src) == ["test_a", "test_b"]


# ---------------------------------------------------------------- probe residue (fix round 2)

P_ID = "900_scs_off"
P_SUM = MG.probe_checksum(MG.PROBES[P_ID])


def test_probe_checksum_matches_apply(tmp_path):
    """The guard's checksum formula is the one migrate records (CRLF on disk normalises the same)."""
    for mid, text in MG.PROBES.items():
        for newline in ("\n", "\r\n"):
            f = tmp_path / f"{mid}.sql"
            f.write_text(text, encoding="utf-8", newline=newline)
            assert apply.file_checksum(f) == MG.probe_checksum(text), (mid, newline)


def test_probes_have_no_persistent_effect():
    """Deleting a probe's ledger row restores the database only if the probe changed nothing durable."""
    for mid, text in MG.PROBES.items():
        stmts = apply.scan_statements(text)
        assert stmts, mid
        assert all(st.split()[0].upper() == "SET" for st in stmts), (mid, stmts)
        apply.check_no_transaction_control(text)
        apply.check_owner_transfers(text)


@pytest.mark.parametrize("ledger, files, stale", [
    ({**FILES, P_ID: P_SUM}, FILES, [P_ID]),                        # hard kill after the probe commit
    (dict(FILES), FILES, []),                                        # clean
    ({**FILES, P_ID: HX}, FILES, []),                                # same ID, other content: not ours
    ({**FILES, P_ID: P_SUM}, {**FILES, P_ID: P_SUM}, []),           # a real migration has that ID
    ({**FILES, "901_exploit": P_SUM}, FILES, []),                    # unregistered ID, even with probe checksum
    ({**FILES, "900_other": H1}, FILES, []),                         # any other unknown row
    ({P_ID: P_SUM}, {}, [P_ID]),                                     # independent of stage
], ids=["residue", "clean", "checksum-differs", "real-file", "unregistered-id", "unknown-row", "no-files"])
def test_stale_probe_ids(ledger, files, stale):
    assert MG.stale_probe_ids(ledger, files) == stale


def test_residue_cleanup_restores_the_guard_but_nothing_else():
    """After removing stale probes, the guard passes on pure residue and still refuses anything else."""
    residue = {**FILES, P_ID: P_SUM}
    assert MG.before_reason(residue, FILES) is not None             # the Low: guard refuses residue
    healed = {m: c for m, c in residue.items() if m not in MG.stale_probe_ids(residue, FILES)}
    assert MG.before_reason(healed, FILES) is None
    for other in ({**residue, "900_other": H1}, {**FILES, P_ID: HX}):
        rest = {m: c for m, c in other.items() if m not in MG.stale_probe_ids(other, FILES)}
        assert MG.before_reason(rest, FILES) is not None


class _Cur:
    def __init__(self, rows=(), rowcount=0):
        self._rows, self.rowcount = list(rows), rowcount

    def fetchall(self):
        return self._rows


class _LedgerConn:
    """Fake migrator connection: an in-memory ledger with (checksum, applied_by), per-call log."""

    def __init__(self, rows, delete_rowcount=None):
        self.rows, self.log, self.delete_rowcount = dict(rows), [], delete_rowcount
        self.pending = []

    def execute(self, q, params=None):
        self.log.append(("execute", q, params))
        if q.startswith("SELECT migration_id, checksum FROM nexus_meta.schema_migrations"):
            return _Cur(sorted((m, c) for m, (c, _) in self.rows.items()))
        if q.startswith("DELETE FROM nexus_meta.schema_migrations"):
            m, cs = params
            hit = m in self.rows and self.rows[m][0] == cs and self.rows[m][1] == "nexus_migrator"
            if hit:
                self.pending.append(m)
            return _Cur(rowcount=self.delete_rowcount if self.delete_rowcount is not None else int(hit))
        raise AssertionError(f"unexpected SQL: {q}")

    def commit(self):
        self.log.append(("commit",))
        for m in self.pending:
            del self.rows[m]
        self.pending = []

    def rollback(self):
        self.log.append(("rollback",))
        self.pending = []


def _lock(conn):
    conn.log.append(("lock",))


def test_remove_stale_probes_deletes_only_the_residue_under_the_lock():
    conn = _LedgerConn({"010_schema": (H1, "nexus_migrator"), "020_tables": (H2, "nexus_migrator"),
                        P_ID: (P_SUM, "nexus_migrator"), "900_other": (H1, "nexus_migrator")})
    assert MG.remove_stale_probes(conn, FILES, _lock) == [P_ID]
    assert conn.log[0] == ("lock",)                                   # lock before reading the ledger
    deletes = [e for e in conn.log if e[0] == "execute" and e[1].startswith("DELETE")]
    assert [e[2] for e in deletes] == [(P_ID, P_SUM)]                 # by ID and exact checksum
    assert "applied_by = 'nexus_migrator'" in deletes[0][1]
    assert conn.log[-1] == ("commit",)
    assert set(conn.rows) == {"010_schema", "020_tables", "900_other"}  # unknown row kept: guard still refuses


def test_remove_stale_probes_without_residue_deletes_nothing():
    conn = _LedgerConn({"010_schema": (H1, "nexus_migrator"), "020_tables": (H2, "nexus_migrator")})
    assert MG.remove_stale_probes(conn, FILES, _lock) == []
    assert not [e for e in conn.log if e[0] == "execute" and e[1].startswith("DELETE")]
    assert conn.log[-1] == ("rollback",) and ("commit",) not in conn.log


def test_remove_stale_probes_fails_closed_on_unexpected_rowcount():
    conn = _LedgerConn({**{m: (c, "nexus_migrator") for m, c in FILES.items()}, P_ID: (P_SUM, "nexus_migrator")},
                       delete_rowcount=2)
    with pytest.raises(RuntimeError, match="expected to delete 1 row"):
        MG.remove_stale_probes(conn, FILES, _lock)
    assert conn.log[-1] == ("rollback",) and P_ID in conn.rows


def test_remove_stale_probes_keeps_a_row_from_another_applier():
    conn = _LedgerConn({**{m: (c, "nexus_migrator") for m, c in FILES.items()}, P_ID: (P_SUM, "someone_else")})
    with pytest.raises(RuntimeError):
        MG.remove_stale_probes(conn, FILES, _lock)
    assert conn.log[-1] == ("rollback",) and P_ID in conn.rows


def test_remove_stale_probes_rolls_back_when_the_lock_fails():
    conn = _LedgerConn({P_ID: (P_SUM, "nexus_migrator")})

    def bad_lock(c):
        raise psycopg.errors.LockNotAvailable()
    with pytest.raises(psycopg.errors.LockNotAvailable):
        MG.remove_stale_probes(conn, {}, bad_lock)
    assert conn.log == [("rollback",)] and P_ID in conn.rows


def test_remove_stale_probes_uses_the_migrate_lock():
    """The fixtures pass apply._take_lock: the same advisory key migrate takes first in every transaction."""
    seen = []

    class C:
        def execute(self, q, params=None):
            seen.append((q, params))
    apply._take_lock(C())
    assert any("pg_advisory_xact_lock" in q and p == apply.MIGRATE_LOCK_KEY for q, p in seen)


def _fn(tree, name):
    return next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name)


def _refs_name(fn, attr):
    return any(isinstance(n, ast.Attribute) and n.attr == attr for n in ast.walk(fn))


def test_migration_tests_use_the_safe_probe_cleanup():
    """test_migrations.py: residue is removed before every ledger test and m020_stage, probe files are
    written from MG.PROBES, and no other code deletes ledger rows."""
    src = (g2db.ROOT / "tests" / "test_migrations.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    req = _fn(tree, "_require_ledger")
    assert _refs_name(req, "remove_stale_probes") and _refs_name(req, "_take_lock")
    assert any(getattr(d, "keywords", None) and any(k.arg == "autouse" and k.value.value is True for k in d.keywords)
               for d in req.decorator_list)
    assert "_require_ledger" in {a.arg for a in _fn(tree, "m020_stage").args.args}
    cleanup = _fn(tree, "_cleanup_exploit")
    assert _refs_name(cleanup, "remove_stale_probes") and _refs_name(cleanup, "_take_lock")
    assert "DELETE FROM nexus_meta.schema_migrations" not in src
    # the only other deletion: the SEC-L4 scrub, by its fixed list of test IDs
    assert src.count("DELETE FROM") == 1 and ast.unparse(_fn(tree, "_scrub_secl4")).count("DELETE FROM") == 1
    assert "migration_id = ANY(%s)" in ast.unparse(_fn(tree, "_scrub_secl4"))
    for text in MG.PROBES.values():
        assert text.strip() not in src, "write probe files from MG.PROBES"


def test_guard_check_detects_unguarded_test():
    """Negative control for the structural check itself."""
    src = ("import apply\n@pytest.mark.usefixtures('m020_stage')\ndef test_a(tmp_path):\n    apply.migrate(tmp_path)\n"
           "def test_b(m020_stage):\n    apply.migrate()\n"
           "def test_c():\n    pool.submit(apply.migrate)\n")
    fns = {f.name: f for f in ast.parse(src).body if isinstance(f, ast.FunctionDef)}
    assert all(_calls_migrate(f) for f in fns.values())
    assert [n for n, f in fns.items() if not _requests_guard(f)] == ["test_c"]
