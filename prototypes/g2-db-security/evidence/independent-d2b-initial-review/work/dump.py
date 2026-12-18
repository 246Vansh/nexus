"""Raw catalog dump (read only). Output: JSON, one key per query."""
import json, sys, datetime
sys.path.insert(0, sys.argv[1])
import ro
c, who = ro.connect()
ACL = "CASE a.grantee WHEN 0 THEN 'PUBLIC' ELSE pg_get_userbyid(a.grantee)::text END, pg_get_userbyid(a.grantor)::text, a.privilege_type, a.is_grantable"
NS = "('nexus','nexus_meta','public')"
Q = {
"now": "SELECT now()::text, pg_postmaster_start_time()::text, current_database()::text",
"roles": "SELECT rolname::text, rolsuper, rolinherit, rolcreaterole, rolcreatedb, rolcanlogin, rolreplication, rolbypassrls, rolconnlimit, rolvaliduntil::text, oid::int8 FROM pg_roles ORDER BY 1",
"members": "SELECT r.rolname::text, m.rolname::text, g.rolname::text, am.admin_option, am.inherit_option, am.set_option, am.xmin::text FROM pg_auth_members am JOIN pg_roles r ON r.oid=am.roleid JOIN pg_roles m ON m.oid=am.member LEFT JOIN pg_roles g ON g.oid=am.grantor ORDER BY 1,2,3",
"role_settings": "SELECT COALESCE(r.rolname::text,'<all roles>'), COALESCE(d.datname::text,'<all databases>'), s.setconfig, s.xmin::text FROM pg_db_role_setting s LEFT JOIN pg_roles r ON r.oid=s.setrole LEFT JOIN pg_database d ON d.oid=s.setdatabase ORDER BY 1,2",
"databases": "SELECT datname::text, pg_get_userbyid(datdba)::text, datallowconn, datistemplate, datacl::text, xmin::text FROM pg_database ORDER BY 1",
"database_acl": f"SELECT d.datname::text, {ACL} FROM pg_database d, aclexplode(COALESCE(d.datacl, acldefault('d', d.datdba))) a ORDER BY 1,2,3,4",
"schemas": "SELECT n.nspname::text, pg_get_userbyid(n.nspowner)::text, n.nspacl::text, n.xmin::text FROM pg_namespace n ORDER BY 1",
"schema_acl": f"SELECT n.nspname::text, {ACL} FROM pg_namespace n, aclexplode(COALESCE(n.nspacl, acldefault('n', n.nspowner))) a ORDER BY 1,2,3,4",
"relations": f"SELECT n.nspname::text, c.relname::text, c.relkind::text, pg_get_userbyid(c.relowner)::text, c.relacl::text, c.relrowsecurity, c.relforcerowsecurity, c.relpersistence::text, c.reltoastrelid<>0, (SELECT i.indrelid::regclass::text FROM pg_index i WHERE i.indexrelid=c.oid), c.reloptions, c.xmin::text FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname IN {NS} ORDER BY 1,2",
"relation_acl": f"SELECT n.nspname||'.'||c.relname, c.relkind::text, {ACL} FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace, aclexplode(COALESCE(c.relacl, acldefault((CASE c.relkind WHEN 'S' THEN 's' ELSE 'r' END)::\"char\", c.relowner))) a WHERE n.nspname IN {NS} AND c.relkind NOT IN ('i','I','c','t') ORDER BY 1,3,4,5",
"columns": f"SELECT n.nspname||'.'||c.relname, at.attnum, at.attname::text, format_type(at.atttypid, at.atttypmod), at.attnotnull, pg_get_expr(ad.adbin, ad.adrelid), at.attidentity::text, at.attgenerated::text, at.attacl::text, at.attisdropped, at.xmin::text FROM pg_attribute at JOIN pg_class c ON c.oid=at.attrelid JOIN pg_namespace n ON n.oid=c.relnamespace LEFT JOIN pg_attrdef ad ON ad.adrelid=c.oid AND ad.adnum=at.attnum WHERE n.nspname IN {NS} AND c.relkind IN ('r','p','v','m','f') AND at.attnum>0 ORDER BY 1,2",
"column_acl": f"SELECT n.nspname||'.'||c.relname, at.attname::text, {ACL} FROM pg_attribute at JOIN pg_class c ON c.oid=at.attrelid JOIN pg_namespace n ON n.oid=c.relnamespace, aclexplode(at.attacl) a WHERE n.nspname IN {NS} ORDER BY 1,2,3,5",
"system_attacl": f"SELECT c.relname::text, at.attname::text, at.attacl::text FROM pg_attribute at JOIN pg_class c ON c.oid=at.attrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname IN {NS} AND at.attnum<0 AND at.attacl IS NOT NULL",
"functions": f"SELECT n.nspname||'.'||p.proname||'('||oidvectortypes(p.proargtypes)||')', pg_get_userbyid(p.proowner)::text, p.prosecdef, p.prokind::text, l.lanname::text, p.proconfig, p.proacl::text, p.proleakproof, p.xmin::text FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace JOIN pg_language l ON l.oid=p.prolang WHERE n.nspname IN {NS} ORDER BY 1",
"function_acl": f"SELECT n.nspname||'.'||p.proname||'('||oidvectortypes(p.proargtypes)||')', {ACL} FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace, aclexplode(COALESCE(p.proacl, acldefault('f', p.proowner))) a WHERE n.nspname IN {NS} ORDER BY 1,2,3,4",
"secdef_everywhere": "SELECT p.oid::regprocedure::text, n.nspname::text, pg_get_userbyid(p.proowner)::text FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE p.prosecdef ORDER BY 1",
"types": f"SELECT n.nspname||'.'||t.typname, t.typtype::text, t.typcategory::text, c.relkind::text, (SELECT e.oid::regtype::text FROM pg_type e WHERE e.typarray=t.oid), pg_get_userbyid(t.typowner)::text, t.typacl::text, t.xmin::text FROM pg_type t JOIN pg_namespace n ON n.oid=t.typnamespace LEFT JOIN pg_class c ON c.oid=t.typrelid WHERE n.nspname IN {NS} ORDER BY 1",
"type_acl": f"SELECT n.nspname||'.'||t.typname, {ACL} FROM pg_type t JOIN pg_namespace n ON n.oid=t.typnamespace, aclexplode(COALESCE(t.typacl, acldefault('T', t.typowner))) a WHERE n.nspname IN {NS} ORDER BY 1,2,3,4",
"default_acl": f"SELECT pg_get_userbyid(d.defaclrole)::text, d.defaclnamespace::int8, COALESCE(n.nspname::text,''), d.defaclobjtype::text, d.defaclacl::text, d.xmin::text FROM pg_default_acl d LEFT JOIN pg_namespace n ON n.oid=d.defaclnamespace ORDER BY 1,2,4",
"default_acl_entries": f"SELECT pg_get_userbyid(d.defaclrole)::text, d.defaclnamespace::int8, d.defaclobjtype::text, {ACL} FROM pg_default_acl d, aclexplode(d.defaclacl) a ORDER BY 1,2,3,4",
"parameter_acl": "SELECT parname, paracl::text FROM pg_parameter_acl ORDER BY 1",
"constraints": f"SELECT conrelid::regclass::text, conname::text, contype::text, pg_get_constraintdef(k.oid), condeferrable, convalidated, k.xmin::text FROM pg_constraint k JOIN pg_namespace n ON n.oid=k.connamespace WHERE n.nspname IN {NS} ORDER BY 1,2",
"indexes": f"SELECT i.indexrelid::regclass::text, i.indrelid::regclass::text, pg_get_indexdef(i.indexrelid), i.indisvalid, i.xmin::text FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname IN {NS} ORDER BY 1",
"triggers": "SELECT tgrelid::regclass::text, tgname::text, tgfoid::regprocedure::text, tgenabled::text, pg_get_triggerdef(oid) FROM pg_trigger WHERE NOT tgisinternal ORDER BY 1,2",
"policies": "SELECT polrelid::regclass::text, polname::text, polcmd::text, polpermissive, ARRAY(SELECT CASE x WHEN 0 THEN 'PUBLIC' ELSE pg_get_userbyid(x)::text END FROM unnest(polroles) x), pg_get_expr(polqual,polrelid), pg_get_expr(polwithcheck,polrelid) FROM pg_policy ORDER BY 1,2",
"rules": f"SELECT r.ev_class::regclass::text, r.rulename::text FROM pg_rewrite r JOIN pg_class c ON c.oid=r.ev_class JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname IN {NS}",
"event_triggers": "SELECT evtname::text FROM pg_event_trigger",
"extensions": "SELECT e.extname::text, n.nspname::text, pg_get_userbyid(e.extowner)::text FROM pg_extension e JOIN pg_namespace n ON n.oid=e.extnamespace",
"languages": "SELECT lanname::text, pg_get_userbyid(lanowner)::text, lanpltrusted, lanacl::text FROM pg_language ORDER BY 1",
"fdw_servers": "SELECT fdwname::text FROM pg_foreign_data_wrapper UNION ALL SELECT srvname::text FROM pg_foreign_server",
"publications": "SELECT pubname::text FROM pg_publication",
"tablespaces": "SELECT spcname::text, pg_get_userbyid(spcowner)::text, spcacl::text FROM pg_tablespace ORDER BY 1",
"large_objects": "SELECT oid::int8, pg_get_userbyid(lomowner)::text, lomacl::text FROM pg_largeobject_metadata",
"namespaced_misc": " UNION ALL ".join(f"SELECT '{cat}', o.{nm}::text FROM {cat} o JOIN pg_namespace n ON n.oid=o.{ns} WHERE n.nspname IN {NS}" for cat,nm,ns in [
  ("pg_operator","oprname","oprnamespace"),("pg_collation","collname","collnamespace"),("pg_conversion","conname","connamespace"),("pg_opclass","opcname","opcnamespace"),("pg_opfamily","opfname","opfnamespace"),("pg_ts_config","cfgname","cfgnamespace"),("pg_ts_dict","dictname","dictnamespace"),("pg_ts_parser","prsname","prsnamespace"),("pg_ts_template","tmplname","tmplnamespace"),("pg_statistic_ext","stxname","stxnamespace")]),
# every object of every catalog, in this database and shared, that names a nexus_* role as owner (o), in an ACL (a), in pg_init_privs (i) or in a policy (r)
"shdepend": "SELECT CASE s.dbid WHEN 0 THEN '<shared>' ELSE COALESCE((SELECT datname::text FROM pg_database WHERE oid=s.dbid),'?') END, s.classid::regclass::text, CASE WHEN s.dbid IN (0,(SELECT oid FROM pg_database WHERE datname=current_database())) THEN (pg_identify_object(s.classid,s.objid,s.objsubid)).identity ELSE s.objid::text END, s.deptype::text, r.rolname::text FROM pg_shdepend s JOIN pg_roles r ON s.refclassid='pg_authid'::regclass AND r.oid=s.refobjid ORDER BY 1,2,3,4,5",
# system objects whose ACL differs from what initdb recorded
"system_acl_drift": """
 SELECT 'class', c.oid::regclass::text, c.relacl::text, i.initprivs::text FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace LEFT JOIN pg_init_privs i ON i.classoid='pg_class'::regclass AND i.objoid=c.oid AND i.objsubid=0 WHERE n.nspname NOT IN ('nexus','nexus_meta') AND c.relacl IS DISTINCT FROM i.initprivs
 UNION ALL SELECT 'proc', p.oid::regprocedure::text, p.proacl::text, i.initprivs::text FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace LEFT JOIN pg_init_privs i ON i.classoid='pg_proc'::regclass AND i.objoid=p.oid WHERE n.nspname NOT IN ('nexus','nexus_meta') AND p.proacl IS DISTINCT FROM i.initprivs
 UNION ALL SELECT 'type', t.oid::regtype::text, t.typacl::text, i.initprivs::text FROM pg_type t JOIN pg_namespace n ON n.oid=t.typnamespace LEFT JOIN pg_init_privs i ON i.classoid='pg_type'::regclass AND i.objoid=t.oid WHERE n.nspname NOT IN ('nexus','nexus_meta') AND t.typacl IS DISTINCT FROM i.initprivs
 UNION ALL SELECT 'schema', n.nspname::text, n.nspacl::text, i.initprivs::text FROM pg_namespace n LEFT JOIN pg_init_privs i ON i.classoid='pg_namespace'::regclass AND i.objoid=n.oid WHERE n.nspname NOT IN ('nexus','nexus_meta') AND n.nspacl IS DISTINCT FROM i.initprivs
 UNION ALL SELECT 'language', l.lanname::text, l.lanacl::text, i.initprivs::text FROM pg_language l LEFT JOIN pg_init_privs i ON i.classoid='pg_language'::regclass AND i.objoid=l.oid WHERE l.lanacl IS DISTINCT FROM i.initprivs
 UNION ALL SELECT 'attribute', a.attrelid::regclass::text||'.'||a.attname, a.attacl::text, i.initprivs::text FROM pg_attribute a JOIN pg_class c ON c.oid=a.attrelid JOIN pg_namespace n ON n.oid=c.relnamespace LEFT JOIN pg_init_privs i ON i.classoid='pg_class'::regclass AND i.objoid=a.attrelid AND i.objsubid=a.attnum WHERE n.nspname NOT IN ('nexus','nexus_meta') AND a.attacl IS DISTINCT FROM i.initprivs
 ORDER BY 1,2""",
"ledger": "SELECT migration_id, encode(checksum,'hex'), applied_at::text, applied_by, xmin::text FROM nexus_meta.schema_migrations ORDER BY 1",
"settings": "SELECT name, setting, source FROM pg_settings WHERE name IN ('password_encryption','log_connections','log_disconnections','log_statement','log_min_error_statement','lock_timeout','statement_timeout','idle_in_transaction_session_timeout','standard_conforming_strings','row_security','event_triggers','session_preload_libraries','shared_preload_libraries','ssl','listen_addresses') ORDER BY 1",
"sessions": "SELECT usename::text, application_name, state, count(*) FROM pg_stat_activity WHERE datname IS NOT NULL GROUP BY 1,2,3",
}
out = {"_who": [str(x) for x in who]}
for k, q in Q.items():
    try:
        out[k] = [list(r) for r in c.execute(q).fetchall()]
    except Exception as e:
        out[k] = {"error": f"{type(e).__name__} {getattr(e,'sqlstate',None)}"}
    c.rollback()
c.close()
json.dump(out, open(sys.argv[2], "w"), indent=1, default=str)
print(out["_who"]); print({k: (len(v) if isinstance(v, list) else v) for k, v in out.items()})
