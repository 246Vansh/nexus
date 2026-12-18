"""Read-only catalog snapshot as nexus_migrator (no passwords, no row contents). Adapted from the final
reviewer's snap.py. Usage: python evidence/task2-acceptance/09-snapshot.py <output file>"""
import hashlib, sys
sys.path.insert(0, "tests")
import g2db
NS = "('nexus','nexus_meta','public')"
Q = {
 "server": "SELECT pg_postmaster_start_time()::text, current_setting('server_version')",
 "roles": "SELECT rolname,rolsuper,rolinherit,rolcreaterole,rolcreatedb,rolcanlogin,rolreplication,rolbypassrls,rolconnlimit,rolvaliduntil::text FROM pg_roles ORDER BY 1",
 "setting": "SELECT setdatabase,setrole::regrole::text,setconfig FROM pg_db_role_setting ORDER BY 1,2",
 "members": "SELECT roleid::regrole::text,member::regrole::text,grantor::regrole::text,admin_option,inherit_option,set_option FROM pg_auth_members ORDER BY 1,2,3",
 "db": "SELECT datname,datdba::regrole::text,datacl::text FROM pg_database ORDER BY 1",
 "ns": "SELECT nspname,nspowner::regrole::text,nspacl::text FROM pg_namespace WHERE nspname !~ '^pg_(toast_)?temp' ORDER BY 1",
 "class": f"SELECT c.oid,c.oid::regclass::text,relkind,relowner::regrole::text,relacl::text,relrowsecurity,relforcerowsecurity,relhasrules,reloptions FROM pg_class c JOIN pg_namespace n ON n.oid=relnamespace WHERE nspname IN {NS} ORDER BY 2",
 "attr": f"SELECT attrelid::regclass::text,attnum,attname,atttypid::regtype::text,attnotnull,attacl::text FROM pg_attribute a JOIN pg_class c ON c.oid=attrelid JOIN pg_namespace n ON n.oid=relnamespace WHERE nspname IN {NS} ORDER BY 1,2",
 "proc": "SELECT p.oid,p.oid::regprocedure::text,proowner::regrole::text,proacl::text,prosecdef,proconfig,md5(prosrc) FROM pg_proc p JOIN pg_namespace n ON n.oid=pronamespace WHERE nspname NOT IN ('pg_catalog','information_schema') ORDER BY 2",
 "type": "SELECT t.oid,t.oid::regtype::text,typowner::regrole::text,typacl::text FROM pg_type t JOIN pg_namespace n ON n.oid=typnamespace WHERE nspname NOT IN ('pg_catalog','information_schema','pg_toast') ORDER BY 2",
 "trig": "SELECT tgrelid::regclass::text,tgname,tgenabled,tgtype,tgfoid::regproc::text FROM pg_trigger WHERE NOT tgisinternal ORDER BY 1,2",
 "pol": "SELECT polrelid::regclass::text,polname,polcmd,polpermissive,polroles::regrole[]::text,pg_get_expr(polqual,polrelid),pg_get_expr(polwithcheck,polrelid) FROM pg_policy ORDER BY 1,2",
 "con": "SELECT conrelid::regclass::text,conname,pg_get_constraintdef(oid) FROM pg_constraint WHERE connamespace::regnamespace::text IN ('nexus','nexus_meta') ORDER BY 1,2",
 "idx": "SELECT indexdef FROM pg_indexes WHERE schemaname LIKE 'nexus%' ORDER BY 1",
 "defacl": "SELECT defaclrole::regrole::text,defaclnamespace,defaclobjtype,defaclacl::text FROM pg_default_acl ORDER BY 1,2,3",
 "evt": "SELECT evtname FROM pg_event_trigger ORDER BY 1", "ext": "SELECT extname FROM pg_extension ORDER BY 1",
 "lo": "SELECT count(*) FROM pg_largeobject_metadata",
 "ledger": "SELECT migration_id,encode(checksum,'hex'),applied_at::text,applied_by FROM nexus_meta.schema_migrations ORDER BY 1",
 # pages, not rows: forced RLS hides rows from the owner; TRUNCATE leaves 0 bytes
 "bytes": "SELECT relname, pg_relation_size(oid) FROM pg_class WHERE relnamespace='nexus'::regnamespace AND relkind='r' ORDER BY 1",
}
c = g2db.migrator_conn(); c.rollback(); c.read_only = True
out = [f"{k}|{r!r}" for k, q in Q.items() for r in c.execute(q)]
c.rollback(); c.close()
txt = "\n".join(out) + "\n"
open(sys.argv[1], "w", encoding="utf-8", newline="\n").write(txt)
print(len(out), "lines, sha256", hashlib.sha256(txt.encode()).hexdigest())
