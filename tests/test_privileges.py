"""Privilege oracle and spec-integrity tests (Task 2 plan s4.5).

Tests marked privileged_harness (plan: *) mutate privileges inside a transaction that is
always rolled back, and re-verify afterwards that actual_acl is unchanged. All other tests
run on the nexus_migrator connection (catalogs are world-readable) or need no database.
"""
import copy
import sys
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import psycopg
import pytest
import yaml

import g2db
import owner_transfer as OT
import privspec
from privspec import PUBLIC, AclEntry, CatalogObject, Mismatch

sys.path.insert(0, str(g2db.ROOT / "scripts"))
import apply  # noqa: E402

NEXUS_TABLES = (
    "tenants", "users", "user_credentials", "sessions", "auth_tokens", "outbox_events",
    "tenant_memberships", "invitations", "tasks",
)
GRANTEES = g2db.ALL_ROLES + (PUBLIC,)
GRANT_CASES = [(g, t) for g in GRANTEES for t in NEXUS_TABLES]
DESIGN_GLOBAL = {"tenants", "users", "user_credentials", "sessions", "auth_tokens", "outbox_events"}  # DATABASE_DESIGN s2
DEFAULT_ACL_ROLES = ("nexus_migrator",) + g2db.OWNER_ROLES
DEFAULT_ACL_CASES = [(r, k) for r in DEFAULT_ACL_ROLES for k in ("function", "type")]
ORDINARY_KINDS = {"database", "schema", "table", "column", "function", "type"}


# ---------------------------------------------------------------- helpers and fixtures

def _for(entries, *, kinds, objects, grantee=None):
    objects = {objects} if isinstance(objects, str) else set(objects)
    return frozenset(
        e for e in entries
        if e.kind in kinds and e.object in objects and (grantee is None or e.grantee == grantee)
    )


def _show(label, entries):
    return f"{label} ({len(entries)}):\n  " + "\n  ".join(sorted(map(str, entries)))


def _assert_no_diff(expected, actual):
    missing, unexpected = privspec.diff(expected, actual)
    assert not missing and not unexpected, _show("missing", missing) + "\n" + _show("unexpected", unexpected)


@pytest.fixture
def spec():
    return privspec.load_privilege_spec()


@pytest.fixture
def oracle(migrator):
    """Readiness first (named R1/R2 reasons), then the spec and the database's applied stage."""
    for nsp in ("nexus", "nexus_meta"):
        (ok,) = migrator.execute("SELECT to_regnamespace(%s) IS NOT NULL", (nsp,)).fetchone()
        assert ok, f"schema {nsp} missing"
    (ok,) = migrator.execute("SELECT to_regclass('nexus_meta.schema_migrations') IS NOT NULL").fetchone()
    assert ok, "ledger nexus_meta.schema_migrations missing"
    migrator.rollback()
    spec = privspec.load_privilege_spec()
    stage = privspec.applied_stage(migrator, spec)
    migrator.rollback()
    return SimpleNamespace(conn=migrator, spec=spec, stage=stage)


def _snapshot(conn):
    acl = privspec.actual_acl(conn)
    conn.rollback()
    return acl


@contextmanager
def _rolled_back(harness):
    harness.execute("BEGIN")
    try:
        yield harness
    finally:
        harness.execute("ROLLBACK")


def _write_spec(tmp_path, doc):
    p = tmp_path / "privileges.yaml"
    p.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")
    return p


# ---------------------------------------------------------------- spec integrity (no DB)

def test_spec_loads_and_validates(spec):
    assert tuple(spec["roles"]) == g2db.ALL_ROLES
    for name, t in spec["tables"].items():
        assert t["scope"] in ("global", "tenant", "tooling"), name


def _set(path, value):
    def mutate(doc):
        node = doc
        for k in path[:-1]:
            node = node[k]
        node[path[-1]] = value
    return mutate


def _append_column(doc):
    doc["tables"]["nexus.users"]["grants"]["nexus_app"]["SELECT"]["columns"].append("password_plain")


APP_TASKS = ("tables", "nexus.tasks", "grants", "nexus_app")


@pytest.mark.parametrize("mutate, key", [
    (_set(("tables", "nexus.tasks", "since"), "M999"), "since"),
    (_set(APP_TASKS + ("since",), "M010"), "since"),
    (_set(APP_TASKS + ("until",), "M070"), "until"),
    (_set(APP_TASKS + ("revoke",), "table"), "revoke"),
    (_set(APP_TASKS + ("MAINTAIN",), "table"), "MAINTAIN"),
    (_set(APP_TASKS + ("TRUNCATE",), "table"), "TRUNCATE"),
    (_set(APP_TASKS + ("SELECT",), {"columns": ["id"], "grantable": True}), "grantable"),
    (_append_column, "password_plain"),
    (_set(("tables", "nexus.tasks", "grants", "nexus_root"), {"since": "M050", "SELECT": "table"}), "nexus_root"),
    (_set(APP_TASKS + ("SELEKT",), "table"), "SELEKT"),
], ids=["unknown-stage", "grant-before-object", "until", "revoke", "maintain", "truncate",
        "grant-option", "undeclared-column", "unknown-role", "unknown-privilege"])
def test_spec_rejects_bad_entries(tmp_path, mutate, key):
    doc = yaml.safe_load(privspec.SPEC_PATH.read_text(encoding="utf-8"))
    bad = copy.deepcopy(doc)
    mutate(bad)
    with pytest.raises(ValueError) as e:
        privspec.load_privilege_spec(_write_spec(tmp_path, bad))
    assert key in str(e.value)


def test_final_spec_lock(spec):
    recorded = privspec.LOCK_PATH.read_text(encoding="utf-8").strip()
    assert recorded == privspec.final_lock_digest(spec), (
        "spec/privileges.final.sha256 does not match the final expected state: a final permission "
        "was added, removed or altered. Update the lock in the same commit (spec reviewer approval)."
    )



def _lookup(doc):
    return doc["functions"]["nexus.invitation_lookup"]


def _lookup_type(doc):
    return doc["types"]["nexus.invitation_lookup_result"]


def _mark_lookup(doc):
    """The lookup as it was before O-1 was approved, to test the provisional mechanism itself."""
    _lookup(doc)["name_provisional"] = _lookup_type(doc)["name_provisional"] = "O-1"


def _rename_lookup(doc):
    doc["functions"]["nexus.zz_any_name"] = doc["functions"].pop("nexus.invitation_lookup")
    doc["types"]["nexus.zz_any_result"] = doc["types"].pop("nexus.invitation_lookup_result")


@pytest.mark.parametrize("mutate, changes", [
    (_rename_lookup, False),
    (lambda d: _lookup(d).update(args="text"), False),
    (lambda d: _lookup(d)["grants"]["EXECUTE"].append("nexus_mailer"), True),
    (lambda d: _lookup(d).update(security_definer=False), True),
    (lambda d: _lookup(d).update(owner="nexus_mail_prepare_owner"), True),
    (lambda d: _lookup(d).pop("name_provisional"), True),
    (lambda d: _lookup_type(d).update(grants={"USAGE": ["nexus_app"]}), True),
    (lambda d: _lookup_type(d).update(owner="nexus_mail_prepare_owner"), True),
    (lambda d: _lookup_type(d).pop("name_provisional"), True),  # its contract line disappears
    (lambda d: _lookup(d).update(since="M080"), True),
    (lambda d: _lookup_type(d).update(since="M080"), True),
], ids=["rename", "change-args", "add-grantee", "not-definer", "other-owner", "unmark",
        "type-grant", "type-owner", "type-unmark", "since", "type-since"])
def test_final_lock_excludes_provisional_names(tmp_path, spec, mutate, changes):
    """A marked object: the lock holds its name-free contract, never its name or args."""
    doc = yaml.safe_load(privspec.SPEC_PATH.read_text(encoding="utf-8"))
    _mark_lookup(doc)
    marked = privspec.load_privilege_spec(_write_spec(tmp_path, doc))
    material = privspec.final_lock_material(marked)
    assert "invitation_lookup(" not in material and "invitation_lookup_result" not in material
    lines = material.splitlines()
    assert "contract|function|nexus_invitation_lookup|True|EXECUTE=nexus_app|grantable=False|since=M070" in lines
    assert "contract|type|nexus_invitation_lookup||none|grantable=False|since=M070" in lines
    mutate(doc)
    other = privspec.load_privilege_spec(_write_spec(tmp_path, doc))
    assert (privspec.final_lock_digest(other) != privspec.final_lock_digest(marked)) is changes


def test_final_lock_holds_approved_lookup_signature(spec):
    """L-6, O-1 approved: name, argument type and the result type's name are locked like those of any other
    object. As for the others, the RETURNS clause and the type's fields are not part of the lock."""
    lines = privspec.final_lock_material(spec).splitlines()
    assert "object|function|nexus.invitation_lookup(bytea)|nexus_invitation_lookup|definer=True|since=M070" in lines
    assert "object|type|nexus.invitation_lookup_result|nexus_invitation_lookup|since=M070" in lines
    assert not [ln for ln in lines if ln.startswith("contract|")]


def _fn(name):
    return lambda d: d["functions"][name]


def _del(section, *names):
    def mutate(doc):
        for n in names:
            del doc[section][n]
    return mutate


def _rename(section, name):
    def mutate(doc):
        doc[section]["nexus.zz_other_name"] = doc[section].pop(name)
    return mutate


GUARDS = tuple(f"nexus.guard_{t}" for t in (
    "outbox_events", "auth_tokens", "invitations", "users", "tenants", "user_credentials", "sessions"))


def _move_app_grants(stage):
    def mutate(doc):
        for t in doc["tables"].values():
            if "nexus_app" in (t.get("grants") or {}):
                t["grants"]["nexus_app"]["since"] = stage
    return mutate


def _add_ungranted_function(doc):
    doc["functions"]["nexus.zz_extra"] = {"args": "", "owner": "nexus_migrator", "security_definer": False,
                                          "since": "M030", "grants": {}}


def _drop_ungranted_column(doc):
    doc["tables"]["nexus.tasks"]["columns"].remove("created_at")


@pytest.mark.parametrize("mutate", [
    lambda d: _fn("nexus.mail_prepare")(d).update(security_definer=False),
    lambda d: _fn("nexus.auth_consume_token")(d).update(security_definer=False),
    lambda d: _fn("nexus.guard_users")(d).update(security_definer=True),
    lambda d: _fn("nexus.guard_users")(d).update(owner="nexus_app"),
    lambda d: _fn("nexus.mail_prepare")(d).update(args="uuid, bigint"),
    lambda d: _fn("nexus.mail_prepare")(d).update(since="M070"),
    _del("functions", *GUARDS),
    _del("functions", "nexus.guard_users"),
    _add_ungranted_function,
    _del("types", "nexus.mail_prepare_result"),
    lambda d: d["types"]["nexus.mail_prepare_result"].update(owner="nexus_mail_token_owner"),
    lambda d: d["types"]["nexus.mail_prepare_result"].update(since="M070"),
    _del("databases", "template0"),
    lambda d: d["databases"]["postgres"].update(owner="nexus_migrator"),
    _del("schemas", "nexus_meta"),
    lambda d: d["schemas"]["nexus_meta"].update(owner="nexus_app"),
    lambda d: d["schemas"]["nexus"]["grants"]["USAGE"].update(since="M020"),
    _move_app_grants("M020"),
    _move_app_grants("M060"),
    lambda d: d["tables"]["nexus.users"]["grants"]["nexus_mail_prepare_owner"].update(since="M070"),
    lambda d: d["default_acl"][0].update(since="M020"),
    lambda d: d["databases"]["nexus_g2"].update(since="M010"),
    lambda d: d["tables"]["nexus.tasks"].update(scope="global"),
    _drop_ungranted_column,
    lambda d: d["tables"]["nexus.tasks"]["columns"].reverse(),
    _del("tables", "nexus_meta.schema_migrations"),
    lambda d: d["tables"]["nexus.tasks"].update(since="M030"),
    lambda d: _lookup(d).update(since="M080"),
    lambda d: _lookup_type(d).update(since="M080"),
    _rename("functions", "nexus.invitation_lookup"),
    _rename("types", "nexus.invitation_lookup_result"),
    lambda d: _lookup(d).update(args="text"),
    lambda d: _lookup(d).update(args="bytea, text"),
    lambda d: _lookup(d).update(args=""),
    _mark_lookup,
], ids=["definer-mail_prepare", "definer-auth_consume_token", "guard-becomes-definer", "guard-owner",
        "function-args", "function-since", "all-guards-deleted", "one-guard-deleted", "ungranted-function-added",
        "type-deleted", "type-owner", "type-since", "database-deleted", "database-owner", "schema-deleted",
        "schema-owner", "schema-grant-since", "app-grants-before-guards", "app-grants-later",
        "owner-grant-since", "default-acl-since", "database-since", "table-scope", "column-dropped",
        "column-order", "ungranted-table-deleted", "table-since", "lookup-since", "lookup-type-since",
        "lookup-renamed", "lookup-type-renamed", "lookup-arg-type", "lookup-extra-arg", "lookup-no-arg",
        "lookup-marked-provisional"])
def test_final_lock_covers_objects_and_stages(tmp_path, spec, mutate):
    """SC-1: owners, SECURITY DEFINER, every stage and objects without grants are all in the lock."""
    doc = yaml.safe_load(privspec.SPEC_PATH.read_text(encoding="utf-8"))
    mutate(doc)
    other = privspec.load_privilege_spec(_write_spec(tmp_path, doc))
    assert privspec.final_lock_digest(other) != privspec.final_lock_digest(spec)


def test_final_lock_has_one_object_line_per_approved_object(spec):
    lines = privspec.final_lock_material(spec).splitlines()
    objects = [ln for ln in lines if ln.startswith("object|")]
    provisional = privspec.provisional_objects(spec)
    n_fns = sum(1 for n, f in spec["functions"].items() if privspec.function_object(n, f["args"]) not in provisional)
    n_types = sum(1 for n in spec["types"] if n not in provisional)
    want = len(spec["databases"]) + len(spec["schemas"]) + len(spec["tables"]) + n_fns + n_types
    assert len(objects) == len(set(objects)) == want
    assert "object|function|nexus.guard_users()|nexus_migrator|definer=False|since=M030" in lines
    assert "object|function|nexus.mail_prepare(uuid, bigint, text)|nexus_mail_prepare_owner|definer=True|since=M060" in lines
    assert "object|schema|nexus_meta|nexus_migrator|since=B0" in lines
    assert "object|database|template0|postgres|since=B0" in lines
    assert "object|type|nexus.mail_prepare_result|nexus_mail_prepare_owner|since=M060" in lines
    assert "object|table|nexus.tasks|nexus_migrator|scope=tenant|since=M020|columns=id,tenant_id,title,created_at" in lines
    assert all(ln.endswith(tuple(f"|since={s}" for s in spec["stages"])) for ln in lines if ln.startswith("acl|"))


def test_table_grants_follow_guards(spec):
    """Guards before grants: no table grant (to any grantee) may be in force at or before the guard stage."""
    assert privspec.grants_before_guards(spec) == []
    guard_stages = {f["since"] for n, f in spec["functions"].items() if n.startswith("nexus.guard_")}
    assert guard_stages == {"M030"}


@pytest.mark.parametrize("mutate, bad", [
    (_move_app_grants("M020"), ("nexus.tasks", "nexus_app", "M020")),
    (_move_app_grants("M030"), ("nexus.tasks", "nexus_app", "M030")),
    (lambda d: _fn("nexus.guard_users")(d).update(since="M060"), ("nexus.users", "nexus_app", "M050")),
], ids=["at-table-stage", "same-stage-as-guards", "one-guard-late"])
def test_grants_before_guards_detected(tmp_path, mutate, bad):
    doc = yaml.safe_load(privspec.SPEC_PATH.read_text(encoding="utf-8"))
    mutate(doc)
    other = privspec.load_privilege_spec(_write_spec(tmp_path, doc))
    assert bad in privspec.grants_before_guards(other)


def test_spec_rejects_bad_provisional_marker(tmp_path):
    doc = yaml.safe_load(privspec.SPEC_PATH.read_text(encoding="utf-8"))
    _lookup(doc)["name_provisional"] = "maybe"
    with pytest.raises(ValueError) as e:
        privspec.load_privilege_spec(_write_spec(tmp_path, doc))
    assert "name_provisional" in str(e.value)

def test_stages_monotonic(spec):
    stages = spec["stages"]
    for lo, hi in zip(stages, stages[1:]):
        a, b = privspec.expected_acl(spec, lo), privspec.expected_acl(spec, hi)
        assert a <= b, _show(f"dropped between {lo} and {hi}", a - b)


def test_final_stage_is_complete_matrix(spec):
    assert spec["stages"][-1] == "M080"
    assert privspec.expected_acl(spec, "M080") == privspec.expected_acl(spec, "M080", ignore_since=True)


FIXTURE_SPEC = {
    "version": 2,
    "source": "fixture",
    "stages": ["B0", "M010", "M020", "M030", "M040", "M050", "M060", "M070", "M080"],
    "roles": ["nexus_app", "nexus_mailer", "nexus_migrator", "nexus_mail_prepare_owner"],
    "databases": {
        "nexus_g2": {"owner": "postgres", "since": "B0", "public": [],
                     "grants": {"CONNECT": ["nexus_app", "nexus_migrator"]}},
    },
    "schemas": {
        "nexus": {"owner": "nexus_migrator", "since": "B0",
                  "grants": {"USAGE": {"since": "M010", "roles": ["nexus_app"]}}},
    },
    "default_acl": [{"role": "nexus_migrator", "kind": "function", "public": "none", "since": "M010"}],
    "tables": {
        "nexus.t": {
            "scope": "tenant", "since": "M020", "columns": ["id", "tenant_id", "a"],
            "grants": {
                "nexus_app": {"since": "M050", "SELECT": {"columns": ["id", "a"]}, "DELETE": "table"},
                "nexus_mail_prepare_owner": {"since": "M060", "SELECT": {"columns": ["id"]}},
            },
        },
    },
    "types": {"nexus.r": {"owner": "nexus_mail_prepare_owner", "since": "M060", "grants": {}}},
    "functions": {
        "nexus.f": {"args": "uuid", "owner": "nexus_mail_prepare_owner", "security_definer": True,
                    "since": "M060", "grants": {"EXECUTE": ["nexus_mailer"]}},
    },
}


def test_expected_acl_stage_filtering(tmp_path):
    fx = privspec.load_privilege_spec(_write_spec(tmp_path, FIXTURE_SPEC))
    m = "nexus_migrator"
    base_b0 = {
        AclEntry("database", "nexus_g2", None, "nexus_app", "CONNECT", False, "postgres"),
        AclEntry("database", "nexus_g2", None, "nexus_migrator", "CONNECT", False, "postgres"),
    }
    m010 = base_b0 | {
        AclEntry("schema", "nexus", None, "nexus_app", "USAGE", False, m),
        AclEntry("default_acl", "nexus_migrator/function/global", None, m, "EXECUTE", False, m),
    }
    m050 = m010 | {
        AclEntry("column", "nexus.t", "id", "nexus_app", "SELECT", False, m),
        AclEntry("column", "nexus.t", "a", "nexus_app", "SELECT", False, m),
        AclEntry("table", "nexus.t", None, "nexus_app", "DELETE", False, m),
    }
    m080 = m050 | {
        AclEntry("column", "nexus.t", "id", "nexus_mail_prepare_owner", "SELECT", False, m),
        AclEntry("function", "nexus.f(uuid)", None, "nexus_mailer", "EXECUTE", False, "nexus_mail_prepare_owner"),
    }
    assert privspec.expected_acl(fx, "B0") == base_b0
    assert privspec.expected_acl(fx, "M020") == m010
    assert privspec.expected_acl(fx, "M050") == m050
    assert privspec.expected_acl(fx, "M060") == m080
    assert privspec.expected_acl(fx, "M080") == m080


def test_oracle_parametrisation_nonempty(spec):
    assert len(GRANT_CASES) == 90 == len(set(GRANT_CASES))
    assert {n for n in spec["tables"] if n.startswith("nexus.")} == {f"nexus.{t}" for t in NEXUS_TABLES}
    assert privspec.expected_acl(spec, "M080")


def test_owner_exclusion_rules():
    mig, prep, tok, app = "nexus_migrator", "nexus_mail_prepare_owner", "nexus_mail_token_owner", "nexus_app"
    schema = CatalogObject("schema", "nexus", mig, 1)
    table = CatalogObject("table", "nexus.t", mig, 2, ("id", "a"))
    fn = CatalogObject("function", "nexus.f(uuid)", prep, 3, security_definer=True)
    typ = CatalogObject("type", "nexus.r", prep, 4)
    objs = [schema, table, fn, typ]
    grantees = [mig, prep, app, PUBLIC]

    def has(extra=()):
        extra = set(extra)
        return lambda g, o, col, p: g == o.owner or (g, o.name, col, p) in extra

    # (a) owners hold everything on their own objects: no mismatch, exactly the owners skipped
    mism, skipped = privspec.effective_from_catalog(objs, has(), frozenset(), grantees)
    assert mism == set()
    assert skipped == {("nexus", mig), ("nexus.t", mig), ("nexus.f(uuid)", prep), ("nexus.r", prep)}
    # (b) an owner role holding an ungranted privilege on an object it does not own
    mism, _ = privspec.effective_from_catalog(objs, has({(prep, "nexus.t", None, "SELECT")}), frozenset(), grantees)
    assert Mismatch(prep, "table", "nexus.t", None, "SELECT", True, False) in mism
    # (c) a non-owner
    mism, _ = privspec.effective_from_catalog(objs, has({(app, "nexus.f(uuid)", None, "EXECUTE")}), frozenset(), grantees)
    assert Mismatch(app, "function", "nexus.f(uuid)", None, "EXECUTE", True, False) in mism
    # (d) PUBLIC is never skipped
    mism, _ = privspec.effective_from_catalog(objs, has({(PUBLIC, "nexus.r", None, "USAGE")}), frozenset(), grantees)
    assert Mismatch(PUBLIC, "type", "nexus.r", None, "USAGE", True, False) in mism
    # (e) the catalog owner (token owner) is skipped, not the YAML owner (prepare owner)
    fn_cat = fn._replace(owner=tok)
    mism, skipped = privspec.effective_from_catalog(
        [fn_cat], has({(prep, "nexus.f(uuid)", None, "EXECUTE")}), frozenset(), grantees + [tok])
    assert skipped == {("nexus.f(uuid)", tok)}
    assert Mismatch(prep, "function", "nexus.f(uuid)", None, "EXECUTE", True, False) in mism


# ---------------------------------------------------------------- CQ-1 / CQ-2 helpers (no DB)

Inv = privspec.InventoryItem


def _clean_inventory(spec, stage="M020"):
    inv = {Inv("table", n) for n in privspec.spec_objects(spec, stage, "table")}
    inv |= {Inv("index", f"{n}_pkey", n) for n in privspec.spec_objects(spec, stage, "table")}
    inv |= {Inv("function", n) for n in privspec.spec_objects(spec, stage, "function")}
    inv |= {Inv("type", n) for n in privspec.spec_objects(spec, stage, "type")}
    return inv


def test_inventory_clean_has_no_mismatch(spec):
    for stage in ("M020", "M080"):
        assert privspec.inventory_mismatches(spec, stage, _clean_inventory(spec, stage)) == (set(), set())


@pytest.mark.parametrize("extra", [
    Inv("view", "nexus.zz_v"),
    Inv("materialized_view", "nexus.zz_mv"),
    Inv("foreign_table", "nexus.zz_ft"),
    Inv("sequence", "nexus.zz_seq"),
    Inv("table", "nexus_meta.zz_extra"),
    Inv("table", "nexus.zz_extra"),
    Inv("view", "nexus_meta.zz_v"),
    Inv("index", "nexus.zz_idx", "nexus.zz_unlisted"),
    Inv("function", "nexus.zz_fn()"),
    Inv("function", "nexus_meta.zz_fn()"),
    Inv("type", "nexus.zz_t"),
    Inv("operator", "nexus.===(int4,int4)"),
    Inv("collation", "nexus.zz_coll"),
    Inv("text_search_configuration", "nexus_meta.zz_ts"),
    Inv("statistics", "nexus.zz_stats"),
    Inv("extension", "zz_ext"),
], ids=lambda i: f"{i.kind}:{i.name}")
def test_inventory_flags_unexpected_object(spec, extra):
    missing, unexpected = privspec.inventory_mismatches(spec, "M020", _clean_inventory(spec) | {extra})
    assert (missing, unexpected) == (set(), {extra})


def test_inventory_flags_wrong_kind_and_missing(spec):
    inv = _clean_inventory(spec) - {Inv("table", "nexus.tasks")} | {Inv("view", "nexus.tasks")}
    missing, unexpected = privspec.inventory_mismatches(spec, "M020", inv)
    assert missing == {Inv("table", "nexus.tasks")}
    assert unexpected == {Inv("view", "nexus.tasks")}
    missing, _ = privspec.inventory_mismatches(spec, "M020", _clean_inventory(spec) - {Inv("table", "nexus_meta.schema_migrations")})
    assert missing == {Inv("table", "nexus_meta.schema_migrations")}


def test_inventory_stage_filtering(spec):
    """At M020 a function or type of a later stage is unexpected; at M080 it is required."""
    fn = Inv("function", "nexus.mail_prepare(uuid, bigint, text)")
    _, unexpected = privspec.inventory_mismatches(spec, "M020", _clean_inventory(spec) | {fn})
    assert unexpected == {fn}
    missing, _ = privspec.inventory_mismatches(spec, "M080", _clean_inventory(spec, "M080") - {fn})
    assert missing == {fn}


@pytest.mark.parametrize("grantee", ["pg_read_all_data", "pg_write_all_data", "pg_maintain", "pg_monitor",
                                     "pg_database_owner", "postgres", "zz_unlisted_role"])
def test_full_acl_diff_flags_grant_to_any_role(spec, grantee):
    """CQ-2: the unfiltered comparison sees grantees outside the 9 roles + PUBLIC; the per-grantee
    parametrised view (GRANTEES) does not, which is why the full comparison exists."""
    assert grantee not in GRANTEES
    stage = "M080"
    bad = AclEntry("table", "nexus.tasks", None, grantee, "SELECT", False, "nexus_migrator")
    actual = privspec.expected_acl(spec, stage) | {bad}
    missing, unexpected = privspec.acl_mismatches(spec, stage, actual)
    assert (missing, unexpected) == (frozenset(), frozenset({bad}))
    filtered = {e for e in unexpected if e.grantee in GRANTEES}
    assert filtered == set()


def test_full_acl_diff_flags_missing_and_any_object(spec):
    exp = privspec.expected_acl(spec, "M080")
    gone = AclEntry("column", "nexus.users", "email", "nexus_app", "SELECT", False, "nexus_migrator")
    odd = AclEntry("table", "nexus_meta.zz_extra", None, "nexus_app", "SELECT", False, "nexus_migrator")
    assert privspec.acl_mismatches(spec, "M080", (exp - {gone}) | {odd}) == (frozenset({gone}), frozenset({odd}))
    assert privspec.acl_mismatches(spec, "M080", exp) == (frozenset(), frozenset())


EFFECTIVE_FNS = ("effective_mismatches", "effective_from_catalog")


def _effective_result_violations(src: str) -> tuple[list[str], int]:
    """(violations, call count) for every effective_mismatches / effective_from_catalog call in `src`.

    Allowed shape only: `name, other = privspec.<fn>(...)` with `name` not `_`, and `name` used in the
    TEST expression (not the message) of an assert placed after the call in the same function. Bare
    calls, single-name bindings, unqualified or imported-by-name calls are violations.
    """
    import ast
    tree = ast.parse(src)
    out: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "privspec" and any(a.name in EFFECTIVE_FNS for a in node.names):
            out.append(f"line {node.lineno}: imported by name")
    calls = 0
    for fn in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
        asserts = [(a.lineno, {x.id for x in ast.walk(a.test) if isinstance(x, ast.Name)})
                   for a in ast.walk(fn) if isinstance(a, ast.Assert)]
        assigned = set()
        for node in ast.walk(fn):
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
                assigned.add(id(node.value))
        for node in ast.walk(fn):
            if not isinstance(node, ast.Call):
                continue
            f = node.func
            name = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", None)
            if name not in EFFECTIVE_FNS:
                continue
            calls += 1
            if not (isinstance(f, ast.Attribute) and getattr(f.value, "id", None) == "privspec"):
                out.append(f"{fn.name}: {name} not called as privspec.{name}")
                continue
            if id(node) not in assigned:
                out.append(f"{fn.name}: result not bound")
                continue
        for node in ast.walk(fn):
            if not (isinstance(node, ast.Assign) and id(node.value) in assigned):
                continue
            f = node.value.func
            if not (isinstance(f, ast.Attribute) and f.attr in EFFECTIVE_FNS):
                continue
            target = node.targets[0]
            if not (isinstance(target, ast.Tuple) and target.elts and isinstance(target.elts[0], ast.Name)):
                out.append(f"{fn.name}: result not unpacked into (mismatches, skipped)")
                continue
            first = target.elts[0].id
            if first == "_":
                out.append(f"{fn.name}: mismatches discarded")
            elif not any(line > node.lineno and first in names for line, names in asserts):
                out.append(f"{fn.name}: {first} never asserted after the call")
    return out, calls


def test_no_discarded_effective_results():
    """CQ-1: every effective-privilege result in this module is unpacked and its mismatch set asserted."""
    violations, calls = _effective_result_violations(Path(__file__).read_text(encoding="utf-8"))
    assert violations == []
    assert calls >= 10


@pytest.mark.parametrize("src, bad", [
    ("def t():\n    m, s = privspec.effective_mismatches(c)\n    assert not m\n", False),
    ("def t():\n    _, s = privspec.effective_mismatches(c)\n    assert s\n", True),          # discarded
    ("def t():\n    res = privspec.effective_mismatches(c)\n    assert res\n", True),          # 2-tuple is truthy
    ("def t():\n    privspec.effective_mismatches(c)\n", True),                              # bare call
    ("def t():\n    m, s = privspec.effective_mismatches(c)\n    assert s, m\n", True),       # only in message
    ("def t():\n    assert not m\n    m, s = privspec.effective_mismatches(c)\n", True),   # assert before call
    ("from privspec import effective_mismatches as em\ndef t():\n    m, s = em(c)\n    assert not m\n", True),
    ("def t():\n    m, s = effective_from_catalog(o)\n    assert not m\n", True),            # unqualified call
], ids=["ok", "underscore", "single-name", "bare-call", "message-only", "assert-before", "from-import", "unqualified"])
def test_effective_result_detector_negative_control(src, bad):
    assert bool(_effective_result_violations(src)[0]) is bad

# ---------------------------------------------------------------- catalog shape (migrator)

def test_no_unexpected_objects(oracle):
    """CQ-1: every relation (any relkind) and every other schema-scoped object in nexus and
    nexus_meta is one the YAML lists at the applied stage; indexes only on YAML tables."""
    inv = privspec.object_inventory(oracle.conn)
    oracle.conn.rollback()
    assert inv, "empty inventory"
    missing, unexpected = privspec.inventory_mismatches(oracle.spec, oracle.stage, inv)
    assert not missing and not unexpected, (sorted(missing), sorted(unexpected))


def test_full_acl_matches_spec(oracle):
    """CQ-1 / CQ-2: the whole catalog ACL state, every grantee (built-in pg_* roles included), every
    object kind in scope, against the whole expected state; no per-grantee or per-object filter."""
    actual = privspec.actual_acl(oracle.conn)
    oracle.conn.rollback()
    missing, unexpected = privspec.acl_mismatches(oracle.spec, oracle.stage, actual)
    assert not missing and not unexpected, _show("missing", missing) + "\n" + _show("unexpected", unexpected)


def test_every_table_classified(oracle):
    yaml_nexus = {n for n in oracle.spec["tables"] if n.startswith("nexus.")}
    assert yaml_nexus == {f"nexus.{t}" for t in NEXUS_TABLES}
    for t in NEXUS_TABLES:
        expected_scope = "global" if t in DESIGN_GLOBAL else "tenant"
        assert oracle.spec["tables"][f"nexus.{t}"]["scope"] == expected_scope, t
    tooling = [n for n, t in oracle.spec["tables"].items() if t["scope"] == "tooling"]
    assert tooling == ["nexus_meta.schema_migrations"]
    rows = oracle.conn.execute(
        "SELECT n.nspname || '.' || c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
        "WHERE n.nspname = 'nexus' AND c.relkind IN ('r', 'p')"
    ).fetchall()
    assert {r[0] for r in rows} == yaml_nexus, "no tables" if not rows else rows


def test_spec_columns_match_catalog(oracle):
    for name, t in oracle.spec["tables"].items():
        (rel,) = oracle.conn.execute("SELECT to_regclass(%s)::oid", (name,)).fetchone()
        assert rel is not None, f"{name}: no table"
        cols = [r[0] for r in oracle.conn.execute(
            "SELECT attname FROM pg_attribute WHERE attrelid = %s::int8::oid AND attnum > 0 AND NOT attisdropped "
            "ORDER BY attnum", (rel,))]
        assert cols == t["columns"], name


def test_tenant_tables_have_tenant_id_and_composite_unique(oracle):
    for name, t in oracle.spec["tables"].items():
        if t["scope"] != "tenant":
            continue
        (rel,) = oracle.conn.execute("SELECT to_regclass(%s)::oid", (name,)).fetchone()
        assert rel is not None, f"{name}: no table"
        row = oracle.conn.execute(
            "SELECT format_type(atttypid, atttypmod), attnotnull FROM pg_attribute "
            "WHERE attrelid = %s::int8::oid AND attname = 'tenant_id' AND NOT attisdropped", (rel,)).fetchone()
        assert row == ("uuid", True), name
        (ok,) = oracle.conn.execute(
            "SELECT EXISTS (SELECT 1 FROM pg_constraint k WHERE k.conrelid = %s::int8::oid AND k.contype = 'u' AND "
            "(SELECT array_agg(a.attname::text ORDER BY u.ord) FROM unnest(k.conkey) WITH ORDINALITY u(attnum, ord) "
            " JOIN pg_attribute a ON a.attrelid = k.conrelid AND a.attnum = u.attnum) = ARRAY['tenant_id', 'id'])",
            (rel,)).fetchone()
        assert ok, f"{name}: UNIQUE (tenant_id, id) missing"


def test_no_sequences_or_identity(oracle):
    c = oracle.conn
    scope = "n.nspname IN ('nexus', 'nexus_meta')"
    (seq,) = c.execute(
        f"SELECT count(*) FROM pg_class r JOIN pg_namespace n ON n.oid = r.relnamespace WHERE {scope} AND r.relkind = 'S'"
    ).fetchone()
    (ident,) = c.execute(
        "SELECT count(*) FROM pg_attribute a JOIN pg_class r ON r.oid = a.attrelid "
        f"JOIN pg_namespace n ON n.oid = r.relnamespace WHERE {scope} AND a.attidentity <> ''"
    ).fetchone()
    (nextval,) = c.execute(
        "SELECT count(*) FROM pg_attrdef d JOIN pg_class r ON r.oid = d.adrelid "
        f"JOIN pg_namespace n ON n.oid = r.relnamespace WHERE {scope} "
        "AND strpos(lower(pg_get_expr(d.adbin, d.adrelid)), 'nextval') > 0"
    ).fetchone()
    assert (seq, ident, nextval) == (0, 0, 0)


def test_no_unexpected_schemas(oracle):
    rows = oracle.conn.execute(
        "SELECT nspname FROM pg_namespace WHERE nspname NOT IN ('pg_catalog', 'information_schema', 'public') "
        "AND nspname NOT LIKE 'pg\\_toast%' AND nspname NOT LIKE 'pg\\_temp\\_%'"
    ).fetchall()
    assert {r[0] for r in rows} == {"nexus", "nexus_meta"}


def test_users_created_at_column(oracle):
    (rel,) = oracle.conn.execute("SELECT to_regclass('nexus.users')::oid").fetchone()
    assert rel is not None, "nexus.users: no table"
    row = oracle.conn.execute(
        "SELECT format_type(a.atttypid, a.atttypmod), a.attnotnull, pg_get_expr(d.adbin, d.adrelid) "
        "FROM pg_attribute a LEFT JOIN pg_attrdef d ON d.adrelid = a.attrelid AND d.adnum = a.attnum "
        "WHERE a.attrelid = %s::int8::oid AND a.attname = 'created_at' AND NOT a.attisdropped", (rel,)).fetchone()
    assert row == ("timestamp with time zone", True, "now()")


def test_users_created_at_defaults_on_insert(oracle):
    c = oracle.conn
    (rel,) = c.execute("SELECT to_regclass('nexus.users')::oid").fetchone()
    assert rel is not None, "nexus.users: no table"
    supplied = datetime(2001, 2, 3, 4, 5, 6, tzinfo=timezone.utc)
    try:
        (defaulted,) = c.execute(
            "INSERT INTO nexus.users (id, email, display_name, status) VALUES (%s, %s, %s, 'active') "
            "RETURNING created_at = now()", (uuid.uuid4(), "probe-a@example.test", "A")).fetchone()
        assert defaulted is True
        (stored,) = c.execute(
            "INSERT INTO nexus.users (id, email, display_name, status, created_at) "
            "VALUES (%s, %s, %s, 'active', %s) RETURNING created_at",
            (uuid.uuid4(), "probe-b@example.test", "B", supplied)).fetchone()
        assert stored == supplied
    finally:
        c.rollback()


# ---------------------------------------------------------------- the oracle (migrator)

@pytest.mark.parametrize("grantee, table", GRANT_CASES)
def test_grant_matches_spec(oracle, grantee, table):
    obj = f"nexus.{table}"
    exp = _for(privspec.expected_acl(oracle.spec, oracle.stage), kinds={"table", "column"}, objects=obj, grantee=grantee)
    act = _for(privspec.actual_acl(oracle.conn), kinds={"table", "column"}, objects=obj, grantee=grantee)
    _assert_no_diff(exp, act)
    mism, skipped = privspec.effective_mismatches(
        oracle.conn, oracle.spec, oracle.stage, grantees=[grantee], objects=[obj])
    assert not mism, sorted(map(str, mism))
    owner = privspec.catalog_owners(oracle.conn).get(("table", obj))
    assert skipped == ({(obj, grantee)} if grantee == owner else set())


def test_ledger_acl_matches_spec(oracle):
    objs = {"nexus_meta", "nexus_meta.schema_migrations"}
    kinds = {"schema", "table", "column"}
    exp = _for(privspec.expected_acl(oracle.spec, oracle.stage), kinds=kinds, objects=objs)
    act = _for(privspec.actual_acl(oracle.conn), kinds=kinds, objects=objs)
    assert exp == frozenset()  # X1-a, X1-b, X1-f
    _assert_no_diff(exp, act)
    mism, skipped = privspec.effective_mismatches(oracle.conn, oracle.spec, oracle.stage, objects=sorted(objs))
    assert not mism, sorted(map(str, mism))  # X1-c
    owners = privspec.catalog_owners(oracle.conn)
    assert skipped == {("nexus_meta", owners[("schema", "nexus_meta")]),
                       ("nexus_meta.schema_migrations", owners[("table", "nexus_meta.schema_migrations")])}


@pytest.mark.parametrize("schema", ["nexus", "nexus_meta"])
def test_schema_acl_matches_spec(oracle, schema):
    exp = _for(privspec.expected_acl(oracle.spec, oracle.stage), kinds={"schema"}, objects=schema)
    act = _for(privspec.actual_acl(oracle.conn), kinds={"schema"}, objects=schema)
    _assert_no_diff(exp, act)
    mism, skipped = privspec.effective_mismatches(oracle.conn, oracle.spec, oracle.stage, objects=[schema])
    assert not mism, sorted(map(str, mism))
    assert skipped == {(schema, privspec.catalog_owners(oracle.conn)[("schema", schema)])}


def test_database_acl_matches_spec(oracle):
    dbs = {"nexus_g2", "template0", "template1", "postgres"}
    exp = _for(privspec.expected_acl(oracle.spec, oracle.stage), kinds={"database"}, objects=dbs)
    act = _for(privspec.actual_acl(oracle.conn), kinds={"database"}, objects=dbs)
    _assert_no_diff(exp, act)
    assert not [e for e in act if e.grantee == PUBLIC]
    for g in GRANTEES:
        pg = "public" if g == PUBLIC else g
        conn_, temp, create = oracle.conn.execute(
            "SELECT has_database_privilege(%(g)s, 'nexus_g2', 'CONNECT'), "
            "has_database_privilege(%(g)s, 'nexus_g2', 'TEMPORARY'), "
            "has_database_privilege(%(g)s, 'nexus_g2', 'CREATE')", {"g": pg}).fetchone()
        assert (conn_, temp, create) == (g in g2db.LOGIN_ROLES, False, False), g


def _yaml_objects(oracle, kind):
    return privspec.spec_objects(oracle.spec, oracle.stage, kind)


def test_function_acl_matches_spec(oracle):
    cat = {o.name: o for o in privspec.catalog_objects(oracle.conn) if o.kind == "function"}
    want = _yaml_objects(oracle, "function")
    assert set(cat) == set(want), (sorted(cat), sorted(want))
    for name, o in cat.items():
        assert o.owner == want[name]["owner"], name
        assert o.security_definer is want[name]["security_definer"], name
    objs = set(cat) | set(want)
    _assert_no_diff(_for(privspec.expected_acl(oracle.spec, oracle.stage), kinds={"function"}, objects=objs),
                    _for(privspec.actual_acl(oracle.conn), kinds={"function"}, objects=objs))
    mism, skipped = privspec.effective_mismatches(oracle.conn, oracle.spec, oracle.stage, objects=sorted(objs))
    assert not mism, sorted(map(str, mism))
    assert skipped == {(n, o.owner) for n, o in cat.items()}


def test_type_acl_matches_spec(oracle):
    cat = {o.name: o for o in privspec.catalog_objects(oracle.conn) if o.kind == "type"}
    want = _yaml_objects(oracle, "type")
    assert set(cat) == set(want), (sorted(cat), sorted(want))
    for name, o in cat.items():
        assert o.owner == want[name]["owner"], name
    objs = set(cat) | set(want)
    _assert_no_diff(_for(privspec.expected_acl(oracle.spec, oracle.stage), kinds={"type"}, objects=objs),
                    _for(privspec.actual_acl(oracle.conn), kinds={"type"}, objects=objs))
    mism, skipped = privspec.effective_mismatches(oracle.conn, oracle.spec, oracle.stage, objects=sorted(objs))
    assert not mism, sorted(map(str, mism))
    assert skipped == {(n, o.owner) for n, o in cat.items()}


def test_effective_check_excludes_only_owners(oracle):
    mism, skipped = privspec.effective_mismatches(oracle.conn, oracle.spec, oracle.stage)
    assert not mism, sorted(map(str, mism))  # CQ-1: the full effective result is asserted, not discarded
    objs = privspec.catalog_objects(oracle.conn)
    assert objs
    assert skipped == {(o.name, o.owner) for o in objs}
    assert not [s for s in skipped if s[1] == PUBLIC]


def test_type_exclusions_are_only_row_and_array_types(oracle):
    standalone = {o.oid for o in privspec.catalog_objects(oracle.conn) if o.kind == "type"}
    rows = oracle.conn.execute(
        "SELECT t.oid, n.nspname || '.' || t.typname, t.typtype, t.typcategory, t.typelem, c.relkind "
        "FROM pg_type t JOIN pg_namespace n ON n.oid = t.typnamespace "
        "LEFT JOIN pg_class c ON c.oid = t.typrelid WHERE n.nspname IN ('nexus', 'nexus_meta')"
    ).fetchall()
    assert rows, "no types (no tables)"
    for oid, name, typtype, category, elem, relkind in rows:
        is_row = typtype == "c" and relkind in ("r", "p", "v", "m", "f", "S")
        is_array = category == "A" and elem != 0
        if oid in standalone:
            assert not is_row and not is_array, name
        else:
            assert is_row or is_array, name


def test_no_public_acl(oracle):
    public = [e for e in privspec.actual_acl(oracle.conn) if e.grantee == PUBLIC and e.kind in ORDINARY_KINDS]
    assert public == [], public


@pytest.mark.parametrize("role, kind", DEFAULT_ACL_CASES)
def test_default_acl_revokes_public(oracle, role, kind):
    objtype = {"function": "f", "type": "T"}[kind]
    rows = oracle.conn.execute(
        "SELECT d.defaclnamespace::oid, "
        "  (SELECT count(*) FROM aclexplode(d.defaclacl) a WHERE a.grantee = 0) "
        "FROM pg_default_acl d WHERE d.defaclrole = to_regrole(%s) AND d.defaclobjtype = %s",
        (role, objtype)).fetchall()
    assert rows, f"no default ACL for {role}/{kind}"
    assert [r for r in rows if r[0] != 0] == [], "IN SCHEMA form present"
    assert [r for r in rows if r[0] == 0] == [(0, 0)]
    (scoped,) = oracle.conn.execute(
        "SELECT count(*) FROM pg_default_acl WHERE defaclrole = to_regrole(%s) AND defaclnamespace <> 0",
        (role,)).fetchone()
    assert scoped == 0


def test_default_acl_representation_matches(oracle):
    exp = frozenset(e for e in privspec.expected_acl(oracle.spec, oracle.stage) if e.kind == "default_acl")
    act_all = privspec.actual_acl(oracle.conn)
    act = frozenset(e for e in act_all if e.kind == "default_acl")
    _assert_no_diff(exp, act)
    stages = oracle.spec["stages"]
    if stages.index(oracle.stage) >= stages.index("M010"):
        assert len(act) == 12
        for e in act:
            role, kind, where = e.object.split("/")
            assert e.grantee == e.grantor == role
            assert e.privilege == {"function": "EXECUTE", "type": "USAGE"}[kind]
            assert e.grantable is False and where == "global" and e.column is None
    owners = privspec.catalog_owners(oracle.conn)
    for e in act_all:
        if e.kind in ORDINARY_KINDS:
            owner = owners.get(("table" if e.kind == "column" else e.kind, e.object))
            assert not (e.grantee == e.grantor == owner), e


def test_no_temp_privilege(migrator):
    for g in GRANTEES:
        (t,) = migrator.execute(
            "SELECT has_database_privilege(%s, 'nexus_g2', 'TEMPORARY')", ("public" if g == PUBLIC else g,)
        ).fetchone()
        assert t is False, g


def test_migrator_has_no_database_create(migrator):
    (c,) = migrator.execute("SELECT has_database_privilege('nexus_migrator', 'nexus_g2', 'CREATE')").fetchone()
    assert c is False


def test_ownership_matches_spec(oracle):
    assert privspec.ownership_mismatches(oracle.conn, oracle.spec, oracle.stage) == []


# ---------------------------------------------------------------- mutation tests (* harness, rolled back)

@pytest.mark.privileged_harness
def test_owner_exclusion_does_not_hide_wrong_owner(oracle, harness):
    before = _snapshot(oracle.conn)
    owners_before = privspec.ownership_mismatches(oracle.conn, oracle.spec, oracle.stage)
    oracle.conn.rollback()
    with _rolled_back(harness):
        harness.execute("ALTER TABLE nexus.tasks OWNER TO nexus_mail_prepare_owner")
        mism = privspec.ownership_mismatches(harness, oracle.spec, oracle.stage)
        assert ("nexus.tasks", "nexus_migrator", "nexus_mail_prepare_owner") in mism
        eff, skipped = privspec.effective_mismatches(harness, oracle.spec, oracle.stage, objects=["nexus.tasks"])
        assert skipped == {("nexus.tasks", "nexus_mail_prepare_owner")}
        assert ("nexus.tasks", "nexus_migrator") not in skipped  # checked as a non-owner
        assert not eff, sorted(map(str, eff))
    assert privspec.ownership_mismatches(oracle.conn, oracle.spec, oracle.stage) == owners_before
    assert _snapshot(oracle.conn) == before


@pytest.mark.privileged_harness
def test_new_function_gets_no_public_execute(oracle, harness):
    before = _snapshot(oracle.conn)
    with _rolled_back(harness):
        harness.execute("SET ROLE nexus_migrator")
        harness.execute("CREATE FUNCTION nexus.zz_probe() RETURNS int LANGUAGE sql AS 'SELECT 1'")
        (pub,) = harness.execute("SELECT has_function_privilege('public', 'nexus.zz_probe()', 'EXECUTE')").fetchone()
        assert pub is False
    assert _snapshot(oracle.conn) == before


@pytest.mark.privileged_harness
def test_new_type_gets_no_public_usage(oracle, harness):
    before = _snapshot(oracle.conn)
    with _rolled_back(harness):
        harness.execute("SET ROLE nexus_migrator")
        harness.execute("CREATE TYPE nexus.zz_probe_t AS (a int)")
        (pub,) = harness.execute("SELECT has_type_privilege('public', 'nexus.zz_probe_t', 'USAGE')").fetchone()
        assert pub is False
    assert _snapshot(oracle.conn) == before


@pytest.mark.privileged_harness
def test_definer_composite_return_callable_without_type_usage(oracle, harness):
    """D6. Ownership moves through the canonical temporary-CREATE bracket, as M060 will (s3.5.2)."""
    before = _snapshot(oracle.conn)
    with _rolled_back(harness):
        harness.execute("SET ROLE nexus_migrator")
        harness.execute(OT.probe_migration())
        harness.execute("RESET ROLE")
        assert _probe_owners(harness) == (OT.PROBE_OWNER, OT.PROBE_OWNER)
        assert _create_holders(harness, "nexus") == set()
        pub, mailer = harness.execute(
            "SELECT has_type_privilege('public', 'nexus.zz_probe_result', 'USAGE'), "
            "has_type_privilege('nexus_mailer', 'nexus.zz_probe_result', 'USAGE')").fetchone()
        assert (pub, mailer) == (False, False)
        harness.execute("SET ROLE nexus_mailer")
        assert harness.execute("SELECT * FROM nexus.zz_probe_fn()").fetchone() == ("ok", 1)
        assert harness.execute("SELECT status FROM nexus.zz_probe_fn()").fetchone() == ("ok",)
    assert _snapshot(oracle.conn) == before


# ---------------------------------------------------------------- owner-transfer bracket (s3.5.2, C1)
# These run on the nexus_migrator connection, not the harness: the migrator is the only role that
# ever runs the bracket. Each runs the probe exactly as migrate runs a file (static checks, then the
# lock, the session pin and one statement string in one transaction) and always rolls back.

def _probe_owners(conn):
    return conn.execute(
        "SELECT (SELECT pg_catalog.pg_get_userbyid(p.proowner)::pg_catalog.text FROM pg_catalog.pg_proc p "
        "        WHERE p.oid OPERATOR(pg_catalog.=) pg_catalog.to_regprocedure('nexus.zz_probe_fn()')), "
        "       (SELECT pg_catalog.pg_get_userbyid(t.typowner)::pg_catalog.text FROM pg_catalog.pg_type t "
        "        WHERE t.oid OPERATOR(pg_catalog.=) pg_catalog.to_regtype('nexus.zz_probe_result'))").fetchone()


def _create_holders(conn, schema):
    """Roles (and PUBLIC) other than the schema owner with effective or ACL-listed CREATE on `schema`."""
    names = list(g2db.ALL_ROLES) + ["public"]
    eff = {g for (g,) in conn.execute(
        "SELECT g FROM pg_catalog.unnest(%s::pg_catalog.text[]) AS gg(g), pg_catalog.pg_namespace n "
        "WHERE n.nspname OPERATOR(pg_catalog.=) %s AND n.nspowner OPERATOR(pg_catalog.<>) "
        "      CASE WHEN g OPERATOR(pg_catalog.=) 'public' THEN 0::pg_catalog.oid ELSE pg_catalog.to_regrole(g) END "
        "  AND pg_catalog.has_schema_privilege(g::pg_catalog.name, n.oid, 'CREATE')", (names, schema)).fetchall()}
    acl = {g for (g,) in conn.execute(
        "SELECT CASE WHEN a.grantee OPERATOR(pg_catalog.=) 0 THEN 'public' "
        "            ELSE pg_catalog.pg_get_userbyid(a.grantee)::pg_catalog.text END "
        "FROM pg_catalog.pg_namespace n, pg_catalog.aclexplode(n.nspacl) a "
        "WHERE n.nspname OPERATOR(pg_catalog.=) %s AND a.privilege_type OPERATOR(pg_catalog.=) 'CREATE' "
        "  AND a.grantee OPERATOR(pg_catalog.<>) n.nspowner", (schema,)).fetchall()}
    return eff | acl


def _run_like_migrate(conn, text):
    apply.check_no_transaction_control(text)
    apply.check_owner_transfers(text)
    apply._take_lock(conn)
    apply._pin_session(conn)
    conn.execute(text)


def _probe_gone(conn):
    (gone,) = conn.execute(
        "SELECT pg_catalog.to_regtype('nexus.zz_probe_result') IS NULL "
        "AND pg_catalog.to_regprocedure('nexus.zz_probe_fn()') IS NULL").fetchone()
    conn.rollback()
    return gone


def test_owner_transfer_requires_temporary_create(oracle):
    """Negative control for C1: without the bracket the non-superuser transfer is refused (42501)."""
    conn = oracle.conn
    before = _snapshot(conn)
    try:
        apply._take_lock(conn)
        apply._pin_session(conn)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(OT.PROBE_OBJECTS + f"ALTER FUNCTION {OT.PROBE_FN} OWNER TO {OT.PROBE_OWNER};\n")
    finally:
        conn.rollback()
    assert _probe_gone(conn)
    assert _snapshot(conn) == before


def test_owner_transfer_bracket_transfers_ownership(oracle):
    conn = oracle.conn
    before = _snapshot(conn)
    schema_before = _for(before, kinds={"schema"}, objects={"nexus", "nexus_meta"})
    try:
        _run_like_migrate(conn, OT.probe_migration())
        # Same transaction, after the bracket: ownership moved, no CREATE left for anyone but the owner.
        assert _probe_owners(conn) == (OT.PROBE_OWNER, OT.PROBE_OWNER)
        assert _create_holders(conn, "nexus") == set()
        assert _create_holders(conn, "nexus_meta") == set()
        assert _for(privspec.actual_acl(conn), kinds={"schema"}, objects={"nexus", "nexus_meta"}) == schema_before
        fn_acl = _for(privspec.actual_acl(conn), kinds={"function"}, objects={"nexus.zz_probe_fn()"})
        assert fn_acl == {AclEntry("function", "nexus.zz_probe_fn()", None, "nexus_mailer", "EXECUTE", False,
                                   OT.PROBE_OWNER)}  # grantor follows the new owner; PUBLIC stays revoked
    finally:
        conn.rollback()
    assert _probe_gone(conn)
    assert _create_holders(conn, "nexus") == set()
    conn.rollback()
    assert _snapshot(conn) == before


def test_owner_transfer_grant_invisible_to_other_sessions(oracle):
    """While the bracket is open, no other session sees the temporary CREATE (MVCC catalog rows)."""
    conn = oracle.conn
    before = _snapshot(conn)
    other = g2db.migrator_conn()
    try:
        apply._take_lock(conn)
        apply._pin_session(conn)
        conn.execute(f"GRANT CREATE ON SCHEMA nexus TO {OT.PROBE_OWNER}")
        assert _create_holders(conn, "nexus") == {OT.PROBE_OWNER}  # sanity: visible inside
        assert _create_holders(other, "nexus") == set()            # invisible outside
        other.rollback()
    finally:
        conn.rollback()
        other.close()
    assert _create_holders(conn, "nexus") == set()
    conn.rollback()
    assert _snapshot(conn) == before


def test_no_persistent_create_on_schemas(oracle):
    """At the applied stage no role but the schema owner, and not PUBLIC, holds CREATE on either schema."""
    for schema in ("nexus", "nexus_meta"):
        assert _create_holders(oracle.conn, schema) == set(), schema
    oracle.conn.rollback()


@pytest.mark.privileged_harness
def test_oracle_distinguishes_table_and_column_grants(oracle, harness):
    before = _snapshot(oracle.conn)
    cols = oracle.spec["tables"]["nexus.tenants"]["columns"]
    m = "nexus_migrator"
    synthetic = frozenset(AclEntry("column", "nexus.tenants", c, "nexus_mailer", "SELECT", False, m) for c in cols)
    with _rolled_back(harness):
        harness.execute("GRANT SELECT ON nexus.tenants TO nexus_mailer")
        act = _for(privspec.actual_acl(harness), kinds={"table", "column"}, objects="nexus.tenants", grantee="nexus_mailer")
        missing, unexpected = privspec.diff(synthetic, act)
        assert unexpected == {AclEntry("table", "nexus.tenants", None, "nexus_mailer", "SELECT", False, m)}
        assert missing == synthetic
    assert _snapshot(oracle.conn) == before


@pytest.mark.privileged_harness
def test_oracle_detects_unexpected_grant(oracle, harness):
    before = _snapshot(oracle.conn)
    with _rolled_back(harness):
        harness.execute("GRANT SELECT (email) ON nexus.users TO nexus_outbox_relay")
        missing, unexpected = privspec.diff(privspec.expected_acl(oracle.spec, oracle.stage), privspec.actual_acl(harness))
        assert missing == frozenset()
        assert unexpected == {AclEntry("column", "nexus.users", "email", "nexus_outbox_relay", "SELECT", False,
                                       "nexus_migrator")}
    assert _snapshot(oracle.conn) == before


@pytest.mark.privileged_harness
def test_oracle_detects_missing_grant(oracle, harness):
    before = _snapshot(oracle.conn)
    with _rolled_back(harness):
        harness.execute("REVOKE USAGE ON SCHEMA nexus FROM nexus_mailer")
        missing, unexpected = privspec.diff(privspec.expected_acl(oracle.spec, oracle.stage), privspec.actual_acl(harness))
        assert missing == {AclEntry("schema", "nexus", None, "nexus_mailer", "USAGE", False, "nexus_migrator")}
        assert unexpected == frozenset()
    assert _snapshot(oracle.conn) == before


@pytest.mark.privileged_harness
def test_oracle_detects_grant_option(oracle, harness):
    before = _snapshot(oracle.conn)
    with _rolled_back(harness):
        harness.execute("SET ROLE nexus_migrator")
        harness.execute("GRANT USAGE ON SCHEMA nexus TO nexus_mailer WITH GRANT OPTION")
        _, unexpected = privspec.diff(privspec.expected_acl(oracle.spec, oracle.stage), privspec.actual_acl(harness))
        assert AclEntry("schema", "nexus", None, "nexus_mailer", "USAGE", True, "nexus_migrator") in unexpected
    assert _snapshot(oracle.conn) == before


@pytest.mark.privileged_harness
def test_oracle_detects_membership_privilege(oracle, harness):
    before = _snapshot(oracle.conn)
    with _rolled_back(harness):
        harness.execute("CREATE ROLE zz_probe_group")
        harness.execute("GRANT SELECT ON nexus.tasks TO zz_probe_group")
        harness.execute("GRANT zz_probe_group TO nexus_mailer")
        mism, _ = privspec.effective_mismatches(
            harness, oracle.spec, oracle.stage, grantees=["nexus_mailer"], objects=["nexus.tasks"])
        assert Mismatch("nexus_mailer", "table", "nexus.tasks", None, "SELECT", True, False) in mism
    (gone,) = oracle.conn.execute("SELECT to_regrole('zz_probe_group') IS NULL").fetchone()
    oracle.conn.rollback()
    assert gone is True
    assert _snapshot(oracle.conn) == before
