"""Live function bodies and attributes against the migration files (read only)."""
import re, sys
sys.path.insert(0, sys.argv[1])
import ro, g2db
c,_ = ro.connect()
txt = {p.name: p.read_text(encoding="utf-8").replace("\r\n","\n") for p in (g2db.ROOT/"migrations").glob("*.sql")}
file_src = {}
for n, t in txt.items():
    for m in re.finditer(r"CREATE FUNCTION nexus\.(\w+)\((.*?)\)\s+RETURNS\s+(.*?)\s+LANGUAGE\s+(\w+)(.*?)\bAS \$(\w+)\$(.*?)\$\6\$;", t, re.S):
        file_src[m[1]] = (n, m[7], m[3], m[5], m[2])
live = {r[0]: r[1:] for r in c.execute("SELECT proname::text, prosrc, provolatile::text, proretset, prosecdef, proconfig, pronargdefaults, proargnames, pg_get_function_result(oid), xmin::text, prorows, proisstrict, proparallel::text FROM pg_proc WHERE pronamespace='nexus'::regnamespace").fetchall()}
print("functions in files", len(file_src), "live", len(live), "name sets equal", set(file_src)==set(live))
for n in sorted(live):
    f = file_src[n]; l = live[n]
    print(n, f[0], "body identical:", f[1]==l[0], "| file opts:", " ".join(f[3].split()), "| live:", l[1:])
led = {r[0]: int(r[1]) for r in c.execute("SELECT migration_id, xmin::text FROM nexus_meta.schema_migrations")}
hi = led["080_verify"]
print("\ncatalog rows changed after the last migration (xmin >", hi, "):")
for cat, idexpr in [("pg_namespace","nspname"),("pg_proc","oid::regprocedure"),("pg_class","oid::regclass"),("pg_attribute","attrelid::regclass||'.'||attname"),("pg_type","oid::regtype"),("pg_trigger","tgname"),("pg_policy","polname"),("pg_constraint","conname"),("pg_attrdef","adrelid::regclass||'.'||adnum"),("pg_default_acl","oid"),("pg_auth_members","roleid::regrole"),("pg_db_role_setting","setrole::regrole"),("pg_database","datname"),("pg_shdepend","classid::regclass||' '||objid||' '||deptype"),("pg_index","indexrelid::regclass")]:
    rows = c.execute(f"SELECT {idexpr}::text, xmin::text::int8 FROM {cat} WHERE xmin::text::int8 > {hi} AND xmin::text::int8 < 4000000000 ORDER BY 2,1").fetchall()
    from collections import Counter
    print(" ", cat, len(rows), rows[:12] if len(rows)<=45 else Counter(x[1] for x in rows).most_common(6))
print("next xid", c.execute("SELECT pg_snapshot_xmax(pg_current_snapshot())::text").fetchone())
print("data rows visible", [(t, c.execute(f"SELECT count(*) FROM nexus.{t}").fetchone()[0]) for t in ("users","tenants","user_credentials","sessions","auth_tokens","outbox_events","tenant_memberships","invitations","tasks")])
c.rollback(); c.close()
