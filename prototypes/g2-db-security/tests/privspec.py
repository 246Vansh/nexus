"""Privilege oracle: spec loader, stage derivation, catalog snapshot, diff, effective cross-check.

No pytest imports. Task 2 plan s4.1-s4.4.

- `expected_acl(spec, stage)` is a pure function of the YAML and a stage.
- `actual_acl(conn)` reads raw ACLs (NULL ACLs through acldefault()), drops the implicit owner
  self-entry of ordinary objects and keeps it for default ACLs.
- `effective_mismatches` cross-checks has_*_privilege against the expected entries, skipping only
  each object's own catalog owner.
"""
import hashlib
import re
from pathlib import Path
from typing import NamedTuple

import yaml

import g2db

SPEC_PATH: Path = g2db.ROOT / "spec" / "privileges.yaml"
LOCK_PATH: Path = g2db.ROOT / "spec" / "privileges.final.sha256"
PUBLIC = "PUBLIC"
SCHEMAS = ("nexus", "nexus_meta")
DATABASES = ("nexus_g2", "template0", "template1", "postgres")
TABLE_OWNER = "nexus_migrator"     # owner and grantor of every table (ADR-005 s2.8.8.4 Ownership)
FINAL_STAGE = "M080"

TABLE_PRIVS = ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER", "MAINTAIN")
COLUMN_PRIVS = ("SELECT", "INSERT", "UPDATE", "REFERENCES")
SCHEMA_PRIVS = ("USAGE", "CREATE")
EFFECTIVE_PRIVS = {"schema": SCHEMA_PRIVS, "table": TABLE_PRIVS, "function": ("EXECUTE",), "type": ("USAGE",)}
DATABASE_PRIVS = {"CONNECT", "TEMPORARY", "CREATE"}
SPEC_TABLE_PRIVS = {"SELECT", "INSERT", "UPDATE", "DELETE"}
SPEC_COLUMN_PRIVS = {"SELECT", "INSERT", "UPDATE"}
NEVER_GRANTED = {"TRUNCATE", "REFERENCES", "TRIGGER", "MAINTAIN"}
FORBIDDEN_KEYS = {"until", "revoke", "remove", "override"}
GRANT_OPTION_KEYS = {"grantable", "grant_option", "with_grant_option"}
DEFAULT_ACL_PRIV = {"function": "EXECUTE", "type": "USAGE"}
DEFACL_KIND = {"r": "table", "S": "sequence", "f": "function", "T": "type", "n": "schema", "L": "large_object"}
SCOPES = {"global", "tenant", "tooling"}

RELKINDS_ACL = ("r", "p", "v", "m", "f", "S")
RELKINDS_OWNED = RELKINDS_ACL + ("i", "I")
# Standalone types: composite types of relkind 'c', domains, enums, ranges and multiranges.
# Table row types and array types are excluded (s4.3).
STANDALONE_TYPE = "((t.typtype = 'c' AND c.relkind = 'c') OR t.typtype IN ('d', 'e', 'r', 'm'))"
GRANTEE = "CASE WHEN a.grantee = 0 THEN 'PUBLIC' ELSE pg_get_userbyid(a.grantee)::text END"


class AclEntry(NamedTuple):
    kind: str            # database | schema | table | column | function | type | default_acl
    object: str
    column: str | None
    grantee: str         # role name or PUBLIC
    privilege: str
    grantable: bool
    grantor: str


class CatalogObject(NamedTuple):
    kind: str            # schema | table | function | type
    name: str
    owner: str
    oid: int
    columns: tuple[str, ...] = ()
    security_definer: bool | None = None


class InventoryItem(NamedTuple):
    kind: str            # table | index | view | materialized_view | foreign_table | sequence | function | type | ...
    name: str            # schema-qualified (functions with their argument types); extensions unqualified
    parent: str | None = None   # indexes: the indexed relation


class Mismatch(NamedTuple):
    grantee: str
    kind: str            # schema | table | column | function | type
    object: str
    column: str | None
    privilege: str
    effective: bool
    expected: bool


# ---------------------------------------------------------------- loader and validation (s4.1)

def _fail(key: str, why: str):
    raise ValueError(f"{key}: {why}")


def _walk_forbidden(node, path: str) -> None:
    if isinstance(node, dict):
        for k, v in node.items():
            kp = f"{path}.{k}" if path else str(k)
            if k in FORBIDDEN_KEYS:
                _fail(kp, "stages can only add entries; this key is not allowed")
            if k in GRANT_OPTION_KEYS:
                _fail(kp, "grant options are not allowed")
            _walk_forbidden(v, kp)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            _walk_forbidden(v, f"{path}[{i}]")


def _mapping(key: str, node, allowed: set[str]) -> dict:
    if not isinstance(node, dict):
        _fail(key, "expected a mapping")
    for k in node:
        if k not in allowed:
            _fail(f"{key}.{k}", "unknown key")
    return node


def _names(key: str, node) -> list[str]:
    if not isinstance(node, list) or not all(isinstance(x, str) for x in node):
        _fail(key, "expected a list of names")
    if len(set(node)) != len(node):
        _fail(key, "duplicate names")
    return node


def _validate(doc) -> None:
    _mapping("<root>", doc, {"version", "source", "stages", "roles", "databases", "schemas",
                             "default_acl", "tables", "types", "functions"})
    _walk_forbidden(doc, "")
    stages = _names("stages", doc.get("stages"))
    if not stages:
        _fail("stages", "empty")
    roles = set(_names("roles", doc.get("roles")))
    if PUBLIC in roles:
        _fail("roles", "PUBLIC is implicit and must not be listed")
    idx = {s: i for i, s in enumerate(stages)}

    def stage(key, value, floor=None):
        if value not in idx:
            _fail(key, f"unknown stage {value!r}")
        if floor is not None and idx[value] < idx[floor]:
            _fail(key, f"stage {value} is earlier than its object's stage {floor}")
        return value

    def role(key, r, extra=()):
        if r not in roles and r not in extra:
            _fail(key, f"unknown role {r!r}")

    for name, d in (doc.get("databases") or {}).items():
        k = f"databases.{name}"
        _mapping(k, d, {"owner", "since", "public", "grants"})
        stage(f"{k}.since", d.get("since"))
        role(f"{k}.owner", d.get("owner"), extra=("postgres",))
        if d.get("public", []) != []:
            _fail(f"{k}.public", "PUBLIC privileges are not allowed")
        for priv, grantees in (d.get("grants") or {}).items():
            if priv not in DATABASE_PRIVS:
                _fail(f"{k}.grants.{priv}", "unknown privilege")
            for g in _names(f"{k}.grants.{priv}", grantees):
                role(f"{k}.grants.{priv}", g)

    for name, sc in (doc.get("schemas") or {}).items():
        k = f"schemas.{name}"
        _mapping(k, sc, {"owner", "since", "grants"})
        s = stage(f"{k}.since", sc.get("since"))
        role(f"{k}.owner", sc.get("owner"))
        for priv, g in (sc.get("grants") or {}).items():
            pk = f"{k}.grants.{priv}"
            if priv not in SCHEMA_PRIVS:
                _fail(pk, "unknown privilege")
            _mapping(pk, g, {"since", "roles"})
            stage(f"{pk}.since", g.get("since", s), floor=s)
            for r in _names(f"{pk}.roles", g.get("roles")):
                role(f"{pk}.roles", r)

    for i, e in enumerate(doc.get("default_acl") or []):
        k = f"default_acl[{i}]"
        _mapping(k, e, {"role", "kind", "public", "since"})
        role(f"{k}.role", e.get("role"))
        if e.get("kind") not in DEFAULT_ACL_PRIV:
            _fail(f"{k}.kind", f"unknown kind {e.get('kind')!r}")
        if e.get("public") != "none":
            _fail(f"{k}.public", "only 'none' is allowed")
        stage(f"{k}.since", e.get("since"))

    tables = doc.get("tables")
    if not isinstance(tables, dict) or not tables:
        _fail("tables", "expected a non-empty mapping")
    for name, t in tables.items():
        k = f"tables.{name}"
        _mapping(k, t, {"scope", "since", "columns", "grants"})
        if t.get("scope") not in SCOPES:
            _fail(f"{k}.scope", f"unknown scope {t.get('scope')!r}")
        s = stage(f"{k}.since", t.get("since"))
        columns = set(_names(f"{k}.columns", t.get("columns")))
        if not columns:
            _fail(f"{k}.columns", "empty")
        for grantee, block in (t.get("grants") or {}).items():
            gk = f"{k}.grants.{grantee}"
            role(gk, grantee)
            if not isinstance(block, dict):
                _fail(gk, "expected a mapping")
            stage(f"{gk}.since", block.get("since", s), floor=s)
            for priv, val in block.items():
                if priv == "since":
                    continue
                pk = f"{gk}.{priv}"
                if priv in NEVER_GRANTED:
                    _fail(pk, "privilege is held by no role on any table (ADR-005 s2.8.8.4)")
                if priv not in SPEC_TABLE_PRIVS:
                    _fail(pk, "unknown privilege")
                if val == "table":
                    continue
                if not isinstance(val, dict):
                    _fail(pk, "expected 'table' or {columns: [...]}")
                _mapping(pk, val, {"columns"})
                if priv not in SPEC_COLUMN_PRIVS:
                    _fail(pk, "not a column privilege")
                cols = _names(f"{pk}.columns", val.get("columns"))
                if not cols:
                    _fail(f"{pk}.columns", "empty")
                for c in cols:
                    if c not in columns:
                        _fail(f"{pk}.columns.{c}", "column is not declared in the table's columns")

    for section, priv_name in (("types", "USAGE"), ("functions", "EXECUTE")):
        for name, o in (doc.get(section) or {}).items():
            k = f"{section}.{name}"
            allowed = {"owner", "since", "grants", "name_provisional"} | (
                {"args", "security_definer"} if section == "functions" else set())
            _mapping(k, o, allowed)
            if "name_provisional" in o and not re.fullmatch(r"O-[0-9]+", str(o["name_provisional"])):
                _fail(f"{k}.name_provisional", "expected an open-item ID such as O-1")
            role(f"{k}.owner", o.get("owner"))
            s = stage(f"{k}.since", o.get("since"))
            if section == "functions":
                if not isinstance(o.get("args"), str):
                    _fail(f"{k}.args", "expected a string")
                if not isinstance(o.get("security_definer"), bool):
                    _fail(f"{k}.security_definer", "expected true or false")
            for priv, grantees in (o.get("grants") or {}).items():
                if priv != priv_name:
                    _fail(f"{k}.grants.{priv}", "unknown privilege")
                for g in _names(f"{k}.grants.{priv}", grantees):
                    role(f"{k}.grants.{priv}", g)


def load_privilege_spec(path: Path = SPEC_PATH) -> dict:
    doc = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    _validate(doc)
    return doc


# ---------------------------------------------------------------- stages (s4.2)

def _stage_index(spec: dict) -> dict[str, int]:
    return {s: i for i, s in enumerate(spec["stages"])}


def stage_of_migration(spec: dict, migration_id: str) -> str:
    m = re.match(r"^([0-9]{3})_", migration_id)
    stage = f"M{m.group(1)}" if m else None
    if stage not in _stage_index(spec):
        raise ValueError(f"migration {migration_id!r} maps to no stage in the spec")
    return stage


def applied_stage(conn, spec: dict | None = None) -> str:
    """Highest stage recorded in the ledger, or the first stage (B0) when it is empty."""
    spec = spec if spec is not None else load_privilege_spec()
    idx = _stage_index(spec)
    rows = conn.execute("SELECT migration_id FROM nexus_meta.schema_migrations").fetchall()
    stages = [stage_of_migration(spec, r[0]) for r in rows]
    return max(stages, key=idx.__getitem__) if stages else spec["stages"][0]


def function_object(name: str, args: str) -> str:
    return f"{name}({args})"


def expected_acl(spec: dict, stage: str, *, ignore_since: bool = False) -> frozenset[AclEntry]:
    """Every YAML entry whose object and grant `since` are at or below `stage` (or all of them)."""
    idx = _stage_index(spec)
    if not ignore_since and stage not in idx:
        raise ValueError(f"unknown stage {stage!r}")

    def on(since: str) -> bool:
        return ignore_since or idx[since] <= idx[stage]

    out: set[AclEntry] = set()
    for name, d in (spec.get("databases") or {}).items():
        if on(d["since"]):
            for priv, grantees in (d.get("grants") or {}).items():
                out.update(AclEntry("database", name, None, g, priv, False, d["owner"]) for g in grantees)
    for name, sc in (spec.get("schemas") or {}).items():
        if on(sc["since"]):
            for priv, g in (sc.get("grants") or {}).items():
                if on(g.get("since", sc["since"])):
                    out.update(AclEntry("schema", name, None, r, priv, False, sc["owner"]) for r in g["roles"])
    for e in spec.get("default_acl") or []:
        if on(e["since"]):
            r = e["role"]
            out.add(AclEntry("default_acl", f"{r}/{e['kind']}/global", None, r, DEFAULT_ACL_PRIV[e["kind"]], False, r))
    for name, t in spec["tables"].items():
        if not on(t["since"]):
            continue
        for grantee, block in (t.get("grants") or {}).items():
            if not on(block.get("since", t["since"])):
                continue
            for priv, val in block.items():
                if priv == "since":
                    continue
                if val == "table":
                    out.add(AclEntry("table", name, None, grantee, priv, False, TABLE_OWNER))
                else:
                    out.update(AclEntry("column", name, c, grantee, priv, False, TABLE_OWNER) for c in val["columns"])
    for name, ty in (spec.get("types") or {}).items():
        if on(ty["since"]):
            for priv, grantees in (ty.get("grants") or {}).items():
                out.update(AclEntry("type", name, None, g, priv, False, ty["owner"]) for g in grantees)
    for name, f in (spec.get("functions") or {}).items():
        if on(f["since"]):
            obj = function_object(name, f["args"])
            for priv, grantees in (f.get("grants") or {}).items():
                out.update(AclEntry("function", obj, None, g, priv, False, f["owner"]) for g in grantees)
    return frozenset(out)


def spec_objects(spec: dict, stage: str, kind: str) -> dict[str, dict]:
    """YAML objects of one kind (schema, table, function, type) whose `since` is at or below `stage`."""
    idx = _stage_index(spec)
    section = {"schema": "schemas", "table": "tables", "function": "functions", "type": "types"}[kind]
    out = {}
    for name, o in (spec.get(section) or {}).items():
        if idx[o["since"]] <= idx[stage]:
            key = function_object(name, o["args"]) if kind == "function" else name
            out[key] = {"owner": TABLE_OWNER if kind == "table" else o["owner"],
                        "security_definer": o.get("security_definer")}
    return out


# ---------------------------------------------------------------- catalog snapshot (s4.2)

def _entries(rows, kind, keep_owner_self_entry=False):
    out = set()
    for obj, column, owner, grantee, grantor, priv, grantable in rows:
        if not keep_owner_self_entry and grantee == grantor == owner:
            continue  # implicit owner self-entry of an ordinary object; ownership is checked separately
        out.add(AclEntry(kind, obj, column, grantee, priv, grantable, grantor))
    return out


def actual_acl(conn) -> frozenset[AclEntry]:
    sch = list(SCHEMAS)
    acl_cols = f"{GRANTEE}, pg_get_userbyid(a.grantor)::text, a.privilege_type, a.is_grantable"
    out: set[AclEntry] = set()
    out |= _entries(conn.execute(
        f"SELECT d.datname::text, NULL::text, pg_get_userbyid(d.datdba)::text, {acl_cols} "
        "FROM pg_database d, aclexplode(coalesce(d.datacl, acldefault('d', d.datdba))) a "
        "WHERE d.datname = ANY(%s)", (list(DATABASES),)).fetchall(), "database")
    out |= _entries(conn.execute(
        f"SELECT n.nspname::text, NULL::text, pg_get_userbyid(n.nspowner)::text, {acl_cols} "
        "FROM pg_namespace n, aclexplode(coalesce(n.nspacl, acldefault('n', n.nspowner))) a "
        "WHERE n.nspname = ANY(%s)", (sch,)).fetchall(), "schema")
    out |= _entries(conn.execute(
        f"SELECT n.nspname || '.' || c.relname, NULL::text, pg_get_userbyid(c.relowner)::text, {acl_cols} "
        "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace, "
        "aclexplode(coalesce(c.relacl, acldefault((CASE WHEN c.relkind = 'S' THEN 's' ELSE 'r' END)::\"char\", "
        "c.relowner))) a WHERE n.nspname = ANY(%s) AND c.relkind = ANY(%s::\"char\"[])",
        (sch, list(RELKINDS_ACL))).fetchall(), "table")
    out |= _entries(conn.execute(
        f"SELECT n.nspname || '.' || c.relname, att.attname::text, pg_get_userbyid(c.relowner)::text, {acl_cols} "
        "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
        "JOIN pg_attribute att ON att.attrelid = c.oid, aclexplode(att.attacl) a "
        "WHERE n.nspname = ANY(%s) AND c.relkind = ANY(%s::\"char\"[]) "
        "AND att.attnum > 0 AND NOT att.attisdropped AND att.attacl IS NOT NULL",
        (sch, list(RELKINDS_ACL))).fetchall(), "column")
    out |= _entries(conn.execute(
        f"SELECT n.nspname || '.' || p.proname || '(' || oidvectortypes(p.proargtypes) || ')', NULL::text, "
        f"pg_get_userbyid(p.proowner)::text, {acl_cols} "
        "FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace, "
        "aclexplode(coalesce(p.proacl, acldefault('f', p.proowner))) a WHERE n.nspname = ANY(%s)",
        (sch,)).fetchall(), "function")
    out |= _entries(conn.execute(
        f"SELECT n.nspname || '.' || t.typname, NULL::text, pg_get_userbyid(t.typowner)::text, {acl_cols} "
        "FROM pg_type t JOIN pg_namespace n ON n.oid = t.typnamespace LEFT JOIN pg_class c ON c.oid = t.typrelid, "
        f"aclexplode(coalesce(t.typacl, acldefault('T', t.typowner))) a WHERE n.nspname = ANY(%s) AND {STANDALONE_TYPE}",
        (sch,)).fetchall(), "type")
    rows = conn.execute(
        "SELECT pg_get_userbyid(d.defaclrole)::text, d.defaclobjtype::text, "
        "CASE WHEN d.defaclnamespace = 0 THEN 'global' ELSE n.nspname::text END, "
        f"{acl_cols} FROM pg_default_acl d LEFT JOIN pg_namespace n ON n.oid = d.defaclnamespace, "
        "aclexplode(d.defaclacl) a").fetchall()
    for role, objtype, where, grantee, grantor, priv, grantable in rows:
        obj = f"{role}/{DEFACL_KIND.get(objtype, objtype)}/{where}"
        out.add(AclEntry("default_acl", obj, None, grantee, priv, grantable, grantor))  # self-entry kept
    return frozenset(out)


def diff(expected, actual) -> tuple[frozenset[AclEntry], frozenset[AclEntry]]:
    """(missing, unexpected): plain set differences on whole entries."""
    expected, actual = frozenset(expected), frozenset(actual)
    return expected - actual, actual - expected


def acl_mismatches(spec: dict, stage: str, actual) -> tuple[frozenset[AclEntry], frozenset[AclEntry]]:
    """(missing, unexpected) for the WHOLE expected state at `stage` against the whole actual ACL
    state: every grantee (any role, built-in pg_* roles included, PUBLIC) and every object kind."""
    return diff(expected_acl(spec, stage), actual)


# Relation kinds by pg_class.relkind. Composite types ('c') are listed as types; TOAST ('t') lives in
# pg_toast, never in the schemas in scope.
RELKIND_NAMES = {"r": "table", "p": "table", "v": "view", "m": "materialized_view", "f": "foreign_table",
                 "S": "sequence", "i": "index", "I": "index", "t": "toast_table"}
# Other schema-scoped catalogs: (catalog, name column, namespace column, inventory kind).
_NAMESPACED = (
    ("pg_operator", "oprname || '(' || coalesce(format_type(oprleft, NULL), 'NONE') || ',' || "
                    "coalesce(format_type(oprright, NULL), 'NONE') || ')'", "oprnamespace", "operator"),
    ("pg_collation", "collname", "collnamespace", "collation"),
    ("pg_conversion", "conname", "connamespace", "conversion"),
    ("pg_opclass", "opcname", "opcnamespace", "operator_class"),
    ("pg_opfamily", "opfname", "opfnamespace", "operator_family"),
    ("pg_ts_config", "cfgname", "cfgnamespace", "text_search_configuration"),
    ("pg_ts_dict", "dictname", "dictnamespace", "text_search_dictionary"),
    ("pg_ts_parser", "prsname", "prsnamespace", "text_search_parser"),
    ("pg_ts_template", "tmplname", "tmplnamespace", "text_search_template"),
    ("pg_statistic_ext", "stxname", "stxnamespace", "statistics"),
)


def inventory_mismatches(spec: dict, stage: str, inventory) -> tuple[set[InventoryItem], set[InventoryItem]]:
    """(missing, unexpected) between the catalog inventory of both schemas and the YAML at `stage`.

    Expected: one `table` per YAML table, one `function` and one `type` per YAML function and type.
    An `index` is allowed only on a YAML table. Anything else (views, materialized views, foreign
    tables, sequences, extensions, operators, collations, ... and any unlisted table, function or
    type in either schema) is unexpected.
    """
    tables = set(spec_objects(spec, stage, "table"))
    want = {InventoryItem("table", n) for n in tables}
    want |= {InventoryItem("function", n) for n in spec_objects(spec, stage, "function")}
    want |= {InventoryItem("type", n) for n in spec_objects(spec, stage, "type")}
    have = set(inventory)
    unexpected = {i for i in have - want if not (i.kind == "index" and i.parent in tables)}
    return want - have, unexpected


def object_inventory(conn) -> set[InventoryItem]:
    """Every schema-scoped object in nexus and nexus_meta, of every catalog that can hold one, plus
    every extension installed into either schema. Table row types and array types are left out
    (their shape is checked by test_type_exclusions_are_only_row_and_array_types)."""
    sch = list(SCHEMAS)
    out: set[InventoryItem] = set()
    for name, relkind, parent in conn.execute(
            "SELECT n.nspname || '.' || c.relname, c.relkind::text, "
            "  (SELECT pn.nspname || '.' || pc.relname FROM pg_index x JOIN pg_class pc ON pc.oid = x.indrelid "
            "   JOIN pg_namespace pn ON pn.oid = pc.relnamespace WHERE x.indexrelid = c.oid) "
            "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = ANY(%s) AND c.relkind <> 'c'", (sch,)).fetchall():
        kind = RELKIND_NAMES.get(relkind, f"relkind_{relkind}")
        out.add(InventoryItem(kind, name, parent if kind == "index" else None))
    out |= {InventoryItem("function", n) for (n,) in conn.execute(
        "SELECT n.nspname || '.' || p.proname || '(' || oidvectortypes(p.proargtypes) || ')' "
        "FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace WHERE n.nspname = ANY(%s)", (sch,)).fetchall()}
    out |= {InventoryItem("type", n) for (n,) in conn.execute(
        "SELECT n.nspname || '.' || t.typname FROM pg_type t JOIN pg_namespace n ON n.oid = t.typnamespace "
        "LEFT JOIN pg_class c ON c.oid = t.typrelid WHERE n.nspname = ANY(%s) "
        "AND NOT (t.typrelid <> 0 AND c.relkind <> 'c') "            # not a table/view/... row type
        "AND NOT (t.typcategory = 'A' AND t.typelem <> 0)", (sch,)).fetchall()}  # not an array type
    for catalog, name_expr, nsp_col, kind in _NAMESPACED:
        out |= {InventoryItem(kind, n) for (n,) in conn.execute(
            f"SELECT n.nspname || '.' || {name_expr} FROM pg_catalog.{catalog} o "
            f"JOIN pg_namespace n ON n.oid = o.{nsp_col} WHERE n.nspname = ANY(%s)", (sch,)).fetchall()}
    out |= {InventoryItem("extension", n) for (n,) in conn.execute(
        "SELECT e.extname::text FROM pg_extension e JOIN pg_namespace n ON n.oid = e.extnamespace "
        "WHERE n.nspname = ANY(%s)", (sch,)).fetchall()}
    return out


def catalog_objects(conn) -> list[CatalogObject]:
    """Every schema, relation (with columns), function and standalone type in scope, with its catalog owner."""
    sch = list(SCHEMAS)
    out = [CatalogObject("schema", n, o, oid) for n, o, oid in conn.execute(
        "SELECT nspname::text, pg_get_userbyid(nspowner)::text, oid FROM pg_namespace WHERE nspname = ANY(%s)",
        (sch,)).fetchall()]
    out += [CatalogObject("table", n, o, oid, tuple(cols)) for n, o, oid, cols in conn.execute(
        "SELECT n.nspname || '.' || c.relname, pg_get_userbyid(c.relowner)::text, c.oid, "
        "ARRAY(SELECT a.attname::text FROM pg_attribute a WHERE a.attrelid = c.oid AND a.attnum > 0 "
        "      AND NOT a.attisdropped ORDER BY a.attnum) "
        "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
        "WHERE n.nspname = ANY(%s) AND c.relkind = ANY(%s::\"char\"[])", (sch, list(RELKINDS_ACL))).fetchall()]
    out += [CatalogObject("function", n, o, oid, (), sd) for n, o, oid, sd in conn.execute(
        "SELECT n.nspname || '.' || p.proname || '(' || oidvectortypes(p.proargtypes) || ')', "
        "pg_get_userbyid(p.proowner)::text, p.oid, p.prosecdef "
        "FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace WHERE n.nspname = ANY(%s)",
        (sch,)).fetchall()]
    out += [CatalogObject("type", n, o, oid) for n, o, oid in conn.execute(
        "SELECT n.nspname || '.' || t.typname, pg_get_userbyid(t.typowner)::text, t.oid "
        "FROM pg_type t JOIN pg_namespace n ON n.oid = t.typnamespace LEFT JOIN pg_class c ON c.oid = t.typrelid "
        f"WHERE n.nspname = ANY(%s) AND {STANDALONE_TYPE}", (sch,)).fetchall()]
    return sorted(out, key=lambda o: (o.kind, o.name))


def catalog_owners(conn) -> dict[tuple[str, str], str]:
    owners = {("database", n): o for n, o in conn.execute(
        "SELECT datname::text, pg_get_userbyid(datdba)::text FROM pg_database WHERE datname = ANY(%s)",
        (list(DATABASES),)).fetchall()}
    owners.update({(o.kind, o.name): o.owner for o in catalog_objects(conn)})
    return owners


# ---------------------------------------------------------------- effective cross-check (s4.2)

def effective_from_catalog(objects, has_priv, expected, grantees):
    """Compare effective privileges with those implied by the expected direct entries.

    has_priv(grantee, obj, column_or_None, privilege) -> bool. An entry for the grantee or for
    PUBLIC implies the privilege; a table-level entry also implies the column privilege. Only
    the object's own catalog owner is skipped. Returns (mismatches, skipped (object, owner) pairs).
    """
    implied = {(e.grantee, e.kind, e.object, e.column, e.privilege) for e in expected}

    def want(g, kind, obj, col, priv):
        for who in (g, PUBLIC):
            if (who, kind, obj, col, priv) in implied:
                return True
            if kind == "column" and (who, "table", obj, None, priv) in implied:
                return True
        return False

    mismatches: set[Mismatch] = set()
    skipped: set[tuple[str, str]] = set()
    for o in objects:
        for g in grantees:
            if g == o.owner:
                skipped.add((o.name, g))
                continue
            for priv in EFFECTIVE_PRIVS[o.kind]:
                eff, exp = bool(has_priv(g, o, None, priv)), want(g, o.kind, o.name, None, priv)
                if eff != exp:
                    mismatches.add(Mismatch(g, o.kind, o.name, None, priv, eff, exp))
            if o.kind == "table":
                for col in o.columns:
                    for priv in COLUMN_PRIVS:
                        eff, exp = bool(has_priv(g, o, col, priv)), want(g, "column", o.name, col, priv)
                        if eff != exp:
                            mismatches.add(Mismatch(g, "column", o.name, col, priv, eff, exp))
    return mismatches, skipped


def _pg_role(g: str) -> str:
    return "public" if g == PUBLIC else g


def _has_privileges(conn, objects, grantees) -> dict[tuple, bool]:
    """Batch has_*_privilege results keyed by (grantee, oid, column, privilege)."""
    names = [_pg_role(g) for g in grantees]
    back = dict(zip(names, grantees))
    res: dict[tuple, bool] = {}
    by_kind = {k: [o.oid for o in objects if o.kind == k] for k in EFFECTIVE_PRIVS}
    fn = {"schema": "has_schema_privilege", "table": "has_table_privilege",
          "function": "has_function_privilege", "type": "has_type_privilege"}
    for kind, oids in by_kind.items():
        if not oids:
            continue
        for g, oid, priv, ok in conn.execute(
                f"SELECT gg.g, oo.o, pp.p, {fn[kind]}(gg.g::name, oo.o, pp.p) "
                "FROM unnest(%s::text[]) AS gg(g), unnest(%s::int8[]::oid[]) AS oo(o), unnest(%s::text[]) AS pp(p)",
                (names, oids, list(EFFECTIVE_PRIVS[kind]))).fetchall():
            res[(back[g], oid, None, priv)] = ok
    if by_kind["table"]:
        for g, oid, col, priv, ok in conn.execute(
                "SELECT gg.g, a.attrelid, a.attname::text, pp.p, has_column_privilege(gg.g::name, a.attrelid, a.attnum, pp.p) "
                "FROM unnest(%s::text[]) AS gg(g), pg_attribute a, unnest(%s::text[]) AS pp(p) "
                "WHERE a.attrelid = ANY(%s::int8[]::oid[]) AND a.attnum > 0 AND NOT a.attisdropped",
                (names, list(COLUMN_PRIVS), by_kind["table"])).fetchall():
            res[(back[g], oid, col, priv)] = ok
    return res


def effective_mismatches(conn, spec: dict, stage: str, *, grantees=None, objects=None):
    """Effective cross-check at `stage` for every role plus PUBLIC (or a subset) and every object in
    scope (or the named subset). Returns (mismatches, skipped (object, catalog owner) pairs)."""
    grantees = list(grantees) if grantees is not None else list(spec["roles"]) + [PUBLIC]
    objs = catalog_objects(conn)
    if objects is not None:
        wanted = set(objects)
        objs = [o for o in objs if o.name in wanted]
    res = _has_privileges(conn, objs, grantees)
    return effective_from_catalog(objs, lambda g, o, col, p: res[(g, o.oid, col, p)],
                                  expected_acl(spec, stage), grantees)


def ownership_mismatches(conn, spec: dict, stage: str) -> list[tuple[str, str | None, str | None]]:
    """(object, expected owner, catalog owner) for every disagreement. Both schemas and every relation
    in them (tables, indexes, the ledger) belong to nexus_migrator; functions and standalone types to
    the owner their YAML entry names at `stage`. A YAML object at `stage` that is absent is reported
    with catalog owner None; a catalog function or type absent from the YAML, with expected owner None."""
    out = []
    sch = list(SCHEMAS)
    nsp = dict(conn.execute(
        "SELECT nspname::text, pg_get_userbyid(nspowner)::text FROM pg_namespace WHERE nspname = ANY(%s)",
        (sch,)).fetchall())
    for name, o in spec_objects(spec, stage, "schema").items():
        if nsp.get(name) != o["owner"]:
            out.append((name, o["owner"], nsp.get(name)))
    rels = dict(conn.execute(
        "SELECT n.nspname || '.' || c.relname, pg_get_userbyid(c.relowner)::text "
        "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
        "WHERE n.nspname = ANY(%s) AND c.relkind = ANY(%s::\"char\"[])", (sch, list(RELKINDS_OWNED))).fetchall())
    for name, owner in sorted(rels.items()):
        if owner != TABLE_OWNER:
            out.append((name, TABLE_OWNER, owner))
    for name in spec_objects(spec, stage, "table"):
        if name not in rels:
            out.append((name, TABLE_OWNER, None))
    cat = catalog_objects(conn)
    for kind in ("function", "type"):
        want = {n: o["owner"] for n, o in spec_objects(spec, stage, kind).items()}
        have = {o.name: o.owner for o in cat if o.kind == kind}
        for name in sorted(set(want) | set(have)):
            if want.get(name) != have.get(name):
                out.append((name, want.get(name), have.get(name)))
    return out


# ---------------------------------------------------------------- completeness lock (s4.4)

def provisional_objects(spec: dict) -> set[str]:
    """ACL object keys of functions and types whose name or signature no approved document fixes."""
    out = {function_object(n, f["args"]) for n, f in (spec.get("functions") or {}).items() if "name_provisional" in f}
    out |= {n for n, t in (spec.get("types") or {}).items() if "name_provisional" in t}
    return out


def entry_stages(spec: dict) -> dict[AclEntry, str]:
    """The first stage at which each entry of the final expected state is in force."""
    out: dict[AclEntry, str] = {}
    for s in spec["stages"]:
        for e in expected_acl(spec, s):
            out.setdefault(e, s)
    return out


def grants_before_guards(spec: dict) -> list[tuple[str, str | None, str | None]]:
    """(table, grantee, since) for every table grant block in force at or before the stage at which
    the last guard trigger function (`nexus.guard_*`) exists. Fails closed when there are no guards."""
    idx = _stage_index(spec)
    guards = [f["since"] for n, f in (spec.get("functions") or {}).items() if n.startswith("nexus.guard_")]
    if not guards:
        return [("<no guard functions>", None, None)]
    guard_stage = max(guards, key=idx.__getitem__)
    out = []
    for name, t in sorted(spec["tables"].items()):
        for grantee, block in sorted((t.get("grants") or {}).items()):
            since = block.get("since", t["since"])
            if idx[since] <= idx[guard_stage]:
                out.append((name, grantee, since))
    return out


def _object_lines(spec: dict, provisional: set[str]) -> list[str]:
    """One line per approved object, with or without grants: owner, definer flag, scope, columns, stage."""
    out = [f"object|database|{n}|{d['owner']}|since={d['since']}" for n, d in (spec.get("databases") or {}).items()]
    out += [f"object|schema|{n}|{s['owner']}|since={s['since']}" for n, s in (spec.get("schemas") or {}).items()]
    out += [f"object|table|{n}|{TABLE_OWNER}|scope={t['scope']}|since={t['since']}|columns={','.join(t['columns'])}"
            for n, t in spec["tables"].items()]
    for n, f in (spec.get("functions") or {}).items():
        obj = function_object(n, f["args"])
        if obj not in provisional:
            out.append(f"object|function|{obj}|{f['owner']}|definer={f['security_definer']}|since={f['since']}")
    out += [f"object|type|{n}|{t['owner']}|since={t['since']}" for n, t in (spec.get("types") or {}).items()
            if n not in provisional]
    return sorted(out)


def final_lock_material(spec: dict) -> str:
    """Canonical text hashed into spec/privileges.final.sha256.

    1. `stages|B0,M010,...`: the stage order.
    2. One `acl|kind|object|column|grantee|privilege|grantable|grantor|since=S` line per entry of
       expected_acl(spec, "M080") (None rendered as empty), sorted, where S is the first stage at
       which the entry is in force; EXCEPT entries on objects marked `name_provisional`.
    3. One `object|...` line per approved database, schema, table, function and type, whether or
       not it has grants (see _object_lines): owner, SECURITY DEFINER flag, table scope and ordered
       columns, and `since`. Sorted.
    4. For each `name_provisional` function or type, one name-free line keeps its owner, definer flag
       (functions; empty for types), grants and stage:
       `contract|kind|owner|security_definer|privilege=grantees (or none)|grantable=False|since=S`
       (grantees sorted, comma-separated); only the name and signature are left out. Sorted.
    5. One `count|grantee|table|n` line per (role or PUBLIC, YAML table), tables sorted, grantees in
       spec order then PUBLIC, n = table- plus column-level entries.
    LF line ends, trailing LF.
    """
    provisional = provisional_objects(spec)
    stage_of = entry_stages(spec)
    entries = frozenset(e for e in expected_acl(spec, FINAL_STAGE) if e.object not in provisional)
    lines = [f"stages|{','.join(spec['stages'])}"]
    lines += sorted("acl|" + "|".join("" if v is None else str(v) for v in e) + f"|since={stage_of[e]}"
                    for e in entries)
    lines += _object_lines(spec, provisional)
    contracts = []
    for kind, section in (("function", "functions"), ("type", "types")):
        for o in (spec.get(section) or {}).values():
            if "name_provisional" in o:
                grants = ";".join(f"{p}={','.join(sorted(g))}" for p, g in sorted((o.get("grants") or {}).items()))
                definer = o.get("security_definer", "") if kind == "function" else ""
                # grantable is always False: the loader rejects grant options anywhere.
                contracts.append(f"contract|{kind}|{o['owner']}|{definer}|{grants or 'none'}|grantable=False"
                                 f"|since={o['since']}")
    lines += sorted(contracts)
    for table in sorted(spec["tables"]):
        for g in list(spec["roles"]) + [PUBLIC]:
            n = sum(1 for e in entries if e.kind in ("table", "column") and e.object == table and e.grantee == g)
            lines.append(f"count|{g}|{table}|{n}")
    return "\n".join(lines) + "\n"


def final_lock_digest(spec: dict) -> str:
    return hashlib.sha256(final_lock_material(spec).encode("utf-8")).hexdigest()
