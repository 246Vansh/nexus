"""Positive control, read only. tests/privspec.py is here the code UNDER REVIEW (not used for SR-1).
Its two SQL readers are pointed at pg_catalog/information_schema, which really contain views and grants to pg_* roles,
to see whether they return them. Then the real nexus result, with one such item renamed into nexus, goes through the comparison."""
import sys; sys.path.insert(0, sys.argv[1])
import ro, privspec, g2db, yaml
from collections import Counter
c,_=ro.connect()
Y = yaml.safe_load((g2db.ROOT/"spec"/"privileges.yaml").read_text(encoding="utf-8"))
real_inv, real_acl = privspec.object_inventory(c), privspec.actual_acl(c)
print("inventory, live nexus+nexus_meta at M080:", privspec.inventory_mismatches(Y, "M080", real_inv))
print("ACL, live at M080:", privspec.acl_mismatches(Y, "M080", real_acl))
saved = privspec.SCHEMAS
privspec.SCHEMAS = ("pg_catalog", "information_schema")
inv, acl = privspec.object_inventory(c), privspec.actual_acl(c)
privspec.SCHEMAS = saved
print("reader on system schemas, kinds:", Counter(i.kind for i in inv))
pg = [e for e in acl if e.grantee.startswith("pg_") and e.kind in ("table", "column", "function")]
print("grants to pg_* roles returned:", Counter((e.kind, e.grantee) for e in pg))
t = next(e for e in pg if e.kind == "table"); v = next(i for i in inv if i.kind == "view")
print("sample:", t, v)
c.execute("SELECT 1")
cat = c.execute("SELECT count(*) FROM pg_class WHERE relkind='v' AND relnamespace IN ('pg_catalog'::regnamespace,'information_schema'::regnamespace)").fetchone()[0]
print("views in catalog", cat, "views returned", sum(i.kind == "view" for i in inv))
print("comparison with a view in nexus:", privspec.inventory_mismatches(Y, "M080", real_inv | {v._replace(name="nexus.zz") if hasattr(v, "_replace") else __import__("dataclasses").replace(v, name="nexus.zz")}))
c.rollback()
# role attribute lock probe (the earlier probe had a wrong data shape)
import copy
b = privspec.final_lock_material(copy.deepcopy(Y))
print("roles shape:", type(Y["roles"]).__name__, "| removing one role changes the lock:", end=" ")
d = copy.deepcopy(Y); d["roles"].pop()
try: print(privspec.final_lock_material(d) != b)
except Exception as e: print("raises", type(e).__name__, str(e)[:100])
