"""Database-free probes. Imports scripts/apply.py (static checks only; migrate is never called) and, for the lock
probes only, tests/privspec.py as the code UNDER REVIEW (not as a comparison tool)."""
import sys, copy, pathlib, inspect
import psycopg
def refuse(*a, **k): raise RuntimeError("no database in this script")
psycopg.connect = refuse; psycopg.Connection.connect = refuse
R = pathlib.Path.cwd(); sys.path[:0] = [str(R/"tests"), str(R/"scripts")]
import apply, privspec, yaml
G = "GRANT CREATE ON SCHEMA nexus TO nexus_mail_prepare_owner;\n"; RV = "REVOKE CREATE ON SCHEMA nexus FROM nexus_mail_prepare_owner;\n"
cases = {
 "control: permanent CREATE grant": G,
 "control: owner transfer outside bracket": "ALTER FUNCTION nexus.f(uuid) OWNER TO nexus_app;\n",
 "L-3 OWNER TO then more text": "ALTER TABLE nexus.t OWNER TO nexus_app, SET (fillfactor=70);\n",
 "L-3 CREATE SCHEMA AUTHORIZATION": "CREATE SCHEMA zz AUTHORIZATION nexus_mail_prepare_owner;\n",
 "L-3 SET ROLE then CREATE": "SET ROLE nexus_mail_prepare_owner;\nCREATE TYPE nexus.t AS (a int);\nRESET ROLE;\n",
 "L-7 long s in SELECT/SET": "ſET ROLE nexus_mail_prepare_owner;\n",
 "L-7 Kelvin sign in TO name": "GRANT CREATE ON SCHEMA nexus TO nexus_toKen_consume_owner;\n",
 "L-7 reassign with long s": "REAſſIGN OWNED BY nexus_migrator TO nexus_app;\n",
 "SR-3 WITH GRANT OPTION": "GRANT SELECT ON nexus.users TO nexus_app WITH GRANT OPTION;\n",
 "SR-3 USAGE on nexus_meta": "GRANT USAGE ON SCHEMA nexus_meta TO nexus_app;\n",
 "SR-3 SELECT on ledger": "GRANT SELECT ON nexus_meta.schema_migrations TO nexus_app;\n",
 "SR-3 PUBLIC grant": "GRANT SELECT ON nexus.users TO PUBLIC;\n",
 "SR-3 predefined role grant on table": "GRANT SELECT ON nexus.users TO pg_monitor;\n",
 "SR-3 default privileges to PUBLIC": "ALTER DEFAULT PRIVILEGES GRANT EXECUTE ON FUNCTIONS TO PUBLIC;\n",
 "SR-3 disable RLS": "ALTER TABLE nexus.tasks DISABLE ROW LEVEL SECURITY;\n",
 "SR-3 definer function by migrator": "CREATE FUNCTION nexus.zz() RETURNS void LANGUAGE sql SECURITY DEFINER AS 'SELECT';\nGRANT EXECUTE ON FUNCTION nexus.zz() TO nexus_app;\n",
 "SR-3 view over tokens": "CREATE VIEW nexus.zz AS SELECT * FROM nexus.auth_tokens;\nGRANT SELECT ON nexus.zz TO nexus_app;\n",
 "dynamic CREATE grant in DO": "DO $$ BEGIN EXECUTE 'GRANT CREATE ON SCHEMA nexus TO nexus_app'; END $$;\n",
}
print("== static checks of apply.py (accepted means: only the CREATE gate or the oracle can stop it)")
for n, t in cases.items():
    try:
        apply.check_no_transaction_control(t); apply.check_owner_transfers(t); r = "ACCEPTED"
    except apply.MigrationError as e: r = "rejected: " + str(e)
    print(f"  {n}: {r}")
print("\n== transaction control probes")
for t in ["COMMIT;\n", "/**/COMMIT;\n", "SELECT 1; commit ;\n", "ROLLBACK AND CHAIN;\n", "END;\n", "ABORT;\n", "PREPARE TRANSACTION 'x';\n", "SELECT 'a\\'; COMMIT; --';\n", "SELECT E'a\\'; COMMIT; --';\n", "BEGIN;\n", "SAVEPOINT a;\n", "START TRANSACTION;\n"]:
    try: apply.check_no_transaction_control(t); r = "ACCEPTED"
    except apply.MigrationError as e: r = "rejected: " + str(e)
    print(f"  {t!r}: {r}")
print("\n== lock probes: does the lock material change?")
d0 = yaml.safe_load((R/"spec"/"privileges.yaml").read_text(encoding="utf-8"))
base = privspec.final_lock_material(copy.deepcopy(d0))
def ch(name, f):
    d = copy.deepcopy(d0)
    try: f(d); m = privspec.final_lock_material(d)
    except Exception as e: print(f"  {name}: raises {type(e).__name__}: {str(e)[:120]}"); return
    print(f"  {name}: {'CHANGES' if m != base else 'NO CHANGE'}")
fn = "nexus.auth_consume_token"; pf = "nexus.invitation_lookup"
ch("table scope", lambda d: d["tables"]["nexus.tasks"].update(scope="global"))
ch("table since", lambda d: d["tables"]["nexus.tasks"].update(since="M030"))
ch("column added", lambda d: d["tables"]["nexus.tasks"]["columns"].append("zz"))
ch("grant since", lambda d: d["tables"]["nexus.tasks"]["grants"]["nexus_app"].update(since="M060"))
ch("function owner", lambda d: d["functions"][fn].update(owner="nexus_migrator"))
ch("function definer", lambda d: d["functions"][fn].update(security_definer=False))
ch("function args", lambda d: d["functions"][fn].update(args="text"))
ch("function since", lambda d: d["functions"][fn].update(since="M080"))
ch("function grantee", lambda d: d["functions"][fn]["grants"].update(EXECUTE=["nexus_mailer"]))
ch("provisional function args (L-6)", lambda d: d["functions"][pf].update(args="bytea, text"))
ch("provisional function since", lambda d: d["functions"][pf].update(since="M060"))
ch("provisional function owner", lambda d: d["functions"][pf].update(owner="nexus_migrator"))
ch("provisional function definer", lambda d: d["functions"][pf].update(security_definer=False))
ch("type owner", lambda d: d["types"]["nexus.mail_prepare_result"].update(owner="nexus_migrator"))
ch("role attribute", lambda d: d["roles"]["nexus_app"].update({k: (not v) for k, v in d["roles"]["nexus_app"].items() if isinstance(v, bool)}))
ch("default ACL entry removed", lambda d: d["default_acl"].pop())
ch("database owner", lambda d: d["databases"]["nexus_g2"].update(owner="nexus_migrator"))
ch("schema owner", lambda d: d["schemas"]["nexus_meta"].update(owner="nexus_app"))
