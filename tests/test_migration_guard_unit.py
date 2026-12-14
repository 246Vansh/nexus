"""CQ-3 (Step 10 review): migration tests must never change the real migration sequence.

No database. Two parts:
- the stage guard used by test_migrations.m020_stage, as a pure function of the ledger and files;
- a structural check that every test in test_migrations.py that runs migrate() requests that guard.
"""
import ast

import pytest

import g2db
import migration_guard as MG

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


def _calls_migrate(fn: ast.FunctionDef) -> bool:
    for node in ast.walk(fn):
        if isinstance(node, ast.Call):
            f = node.func
            if isinstance(f, ast.Attribute) and f.attr in MIGRATE_CALLS and getattr(f.value, "id", None) == "apply":
                return True
        # passed as a callable, e.g. pool.submit(apply.migrate)
        if isinstance(node, ast.Attribute) and node.attr in MIGRATE_CALLS and getattr(node.value, "id", None) == "apply":
            return True
    return False


def _requests_guard(fn: ast.FunctionDef) -> bool:
    if GUARD in {a.arg for a in fn.args.args}:
        return True
    for dec in fn.decorator_list:
        if (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == "usefixtures"
                and any(isinstance(a, ast.Constant) and a.value == GUARD for a in dec.args)):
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


def test_guard_check_detects_unguarded_test():
    """Negative control for the structural check itself."""
    src = ("import apply\n@pytest.mark.usefixtures('m020_stage')\ndef test_a(tmp_path):\n    apply.migrate(tmp_path)\n"
           "def test_b(m020_stage):\n    apply.migrate()\n"
           "def test_c():\n    pool.submit(apply.migrate)\n")
    fns = {f.name: f for f in ast.parse(src).body if isinstance(f, ast.FunctionDef)}
    assert all(_calls_migrate(f) for f in fns.values())
    assert [n for n, f in fns.items() if not _requests_guard(f)] == ["test_c"]
