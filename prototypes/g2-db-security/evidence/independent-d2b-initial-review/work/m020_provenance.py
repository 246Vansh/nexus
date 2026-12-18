"""Which catalog rows seen now (M080) are the very rows that existed at M020? Uses xmin: a catalog row's xmin is the
transaction that last wrote it; the ledger row of a migration has the xid of that migration's only transaction. Read only."""
import sys
from collections import Counter, defaultdict
sys.path.insert(0, sys.argv[1])
import ro, g2db, yaml
c, _ = ro.connect()
def q(s, *a): return [tuple(r) for r in c.execute(s, *a).fetchall()]
Y = yaml.safe_load((g2db.ROOT/"spec"/"privileges.yaml").read_text(encoding="utf-8"))
led = [(int(x), "M"+m[:3]) for m, x in q("SELECT migration_id, xmin::text FROM nexus_meta.schema_migrations ORDER BY 1")]
print("ledger xids:", led)
first = led[0][0]
def stage(x):
    x = int(x)
    for xid, s in led:
        if x == xid: return s
    return "B0 or earlier" if x < first else "after M080" if x > led[-1][0] else "between migrations?"
print("\n-- last writer of each catalog row, by stage")
for name, sql in {
 "pg_auth_members (5 nexus rows)": "SELECT xmin::text FROM pg_auth_members WHERE member='nexus_migrator'::regrole",
 "pg_database ACL and owner (4)": "SELECT xmin::text FROM pg_database",
 "pg_db_role_setting (5)": "SELECT xmin::text FROM pg_db_role_setting",
 "pg_namespace nexus_meta": "SELECT xmin::text FROM pg_namespace WHERE nspname='nexus_meta'",
 "pg_namespace public": "SELECT xmin::text FROM pg_namespace WHERE nspname='public'",
 "pg_namespace nexus": "SELECT xmin::text FROM pg_namespace WHERE nspname='nexus'",
 "pg_default_acl (12)": "SELECT xmin::text FROM pg_default_acl",
 "pg_type row and array types, nexus": "SELECT t.xmin::text FROM pg_type t LEFT JOIN pg_class k ON k.oid=t.typrelid LEFT JOIN pg_type e ON e.typarray=t.oid LEFT JOIN pg_class k2 ON k2.oid=e.typrelid WHERE t.typnamespace='nexus'::regnamespace AND COALESCE(k.relkind,k2.relkind)='r'",
 "pg_type nexus_meta": "SELECT xmin::text FROM pg_type WHERE typnamespace='nexus_meta'::regnamespace",
 "pg_class tables nexus (owner, relacl)": "SELECT xmin::text FROM pg_class WHERE relnamespace='nexus'::regnamespace AND relkind='r'",
 "pg_class ledger": "SELECT xmin::text FROM pg_class WHERE oid='nexus_meta.schema_migrations'::regclass",
 "pg_attribute user columns, nexus tables": "SELECT a.xmin::text FROM pg_attribute a JOIN pg_class k ON k.oid=a.attrelid WHERE k.relnamespace='nexus'::regnamespace AND k.relkind='r' AND attnum>0",
 "pg_attribute user columns, ledger": "SELECT xmin::text FROM pg_attribute WHERE attrelid='nexus_meta.schema_migrations'::regclass AND attnum>0",
 "pg_constraint nexus": "SELECT xmin::text FROM pg_constraint WHERE connamespace='nexus'::regnamespace",
 "pg_index nexus": "SELECT i.xmin::text FROM pg_index i JOIN pg_class k ON k.oid=i.indexrelid WHERE k.relnamespace='nexus'::regnamespace",
 "pg_attrdef nexus": "SELECT d.xmin::text FROM pg_attrdef d JOIN pg_class k ON k.oid=d.adrelid WHERE k.relnamespace='nexus'::regnamespace",
 "pg_proc": "SELECT xmin::text FROM pg_proc WHERE pronamespace='nexus'::regnamespace",
}.items():
    print(f"  {name}: {dict(Counter(stage(r[0]) for r in q(sql)))}")
print("\n-- pg_shdepend owner rows (deptype o), by stage of creation")
for r in q("SELECT s.classid::regclass::text, (pg_identify_object(s.classid,s.objid,s.objsubid)).identity, s.refobjid::regrole::text, s.xmin::text FROM pg_shdepend s WHERE s.dbid=(SELECT oid FROM pg_database WHERE datname=current_database()) AND deptype='o' AND refobjid::regrole::text ~ '^nexus_' ORDER BY s.xmin::text::int8, 1, 2"):
    print("  ", stage(r[3]), r[:3])
print("\n-- pg_shdepend ACL rows (deptype a): first transaction that gave the role any privilege on the object (kept since)")
got = {}
for cls, ns, obj, col, role, x in q("""SELECT s.classid::regclass::text, 'nexus', CASE s.classid WHEN 'pg_class'::regclass THEN s.objid::regclass::text WHEN 'pg_namespace'::regclass THEN s.objid::regnamespace::text WHEN 'pg_proc'::regclass THEN s.objid::regproc::text END,
   (SELECT attname::text FROM pg_attribute a WHERE s.classid='pg_class'::regclass AND a.attrelid=s.objid AND a.attnum=s.objsubid AND s.objsubid<>0), s.refobjid::regrole::text, s.xmin::text
   FROM pg_shdepend s WHERE s.dbid=(SELECT oid FROM pg_database WHERE datname=current_database()) AND s.deptype='a'"""):
    got[(cls, obj, col, role)] = stage(x)
want = {}
for t, d in Y["tables"].items():
    for r, b in d["grants"].items():
        for p, v in b.items():
            if p == "since": continue
            for col in ([None] if v == "table" else v["columns"]): want[("pg_class", t, col, r)] = b["since"]
for r in Y["schemas"]["nexus"]["grants"]["USAGE"]["roles"]: want[("pg_namespace", "nexus", None, r)] = Y["schemas"]["nexus"]["grants"]["USAGE"]["since"]
for n, f in Y["functions"].items():
    for r in f["grants"].get("EXECUTE", []): want[("pg_proc", n, None, r)] = f["since"]
print("   live rows:", len(got), dict(Counter((k[0], v) for k, v in got.items())))
print("   YAML rows:", len(want))
print("   (object, column, role) -> stage identical to the YAML `since`:", got == want, "| differing:", [(k, got.get(k), want.get(k)) for k in set(got)|set(want) if got.get(k) != want.get(k)][:20])
print("   rows at or before M020 on tables, columns or functions:", [k for k, v in got.items() if k[0] != "pg_namespace" and v in ("B0 or earlier", "M010", "M020")])
print("\n-- M020 table definitions (rows last written by M020) as the catalog shows them")
for t, in q("SELECT oid::regclass::text FROM pg_class WHERE relnamespace='nexus'::regnamespace AND relkind='r' ORDER BY 1"):
    print(t)
    print("   cols:", "; ".join(f"{a} {b}{' NN' if n else ''}{' DEFAULT '+d if d else ''}" for a, b, n, d in q("SELECT attname::text, format_type(atttypid,atttypmod), attnotnull, pg_get_expr(adbin,adrelid) FROM pg_attribute LEFT JOIN pg_attrdef ON adrelid=attrelid AND adnum=attnum WHERE attrelid=%s::regclass AND attnum>0 ORDER BY attnum", (t,))))
    print("   cons:", "; ".join(x for x, in q("SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conrelid=%s::regclass AND contype<>'n' ORDER BY contype, 1", (t,))))
    print("   other idx:", "; ".join(x for x, in q("SELECT pg_get_indexdef(indexrelid) FROM pg_index WHERE indrelid=%s::regclass AND NOT EXISTS (SELECT 1 FROM pg_constraint k WHERE k.conindid=indexrelid AND k.contype IN ('p','u')) ORDER BY 1", (t,))))
print("\n-- pg_settings UPDATE for PUBLIC is an initdb grant:", q("SELECT relacl::text, (SELECT initprivs::text FROM pg_init_privs WHERE classoid='pg_class'::regclass AND objoid='pg_catalog.pg_settings'::regclass AND objsubid=0) FROM pg_class WHERE oid='pg_catalog.pg_settings'::regclass"))
print("-- pg_catalog objects whose ACL differs from pg_init_privs:", q("SELECT k.oid::regclass::text FROM pg_class k LEFT JOIN pg_init_privs i ON i.classoid='pg_class'::regclass AND i.objoid=k.oid AND i.objsubid=0 WHERE k.relnamespace='pg_catalog'::regnamespace AND k.relacl IS DISTINCT FROM i.initprivs UNION ALL SELECT p.oid::regprocedure::text FROM pg_proc p LEFT JOIN pg_init_privs i ON i.classoid='pg_proc'::regclass AND i.objoid=p.oid WHERE p.pronamespace IN ('pg_catalog'::regnamespace,'information_schema'::regnamespace) AND p.proacl IS DISTINCT FROM i.initprivs"))
print("-- information_schema relations: ACLs other than owner all and PUBLIC SELECT:", q("SELECT k.oid::regclass::text, k.relacl::text FROM pg_class k WHERE k.relnamespace='information_schema'::regnamespace AND k.relacl::text IS DISTINCT FROM '{postgres=arwdDxtm/postgres,=r/postgres}' AND k.relacl IS NOT NULL"))
c.rollback(); c.close()
