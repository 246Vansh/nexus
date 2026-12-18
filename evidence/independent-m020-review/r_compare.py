"""D2b reviewer: independent comparison of the live catalog at stage M020 with my own expected state.
Expected state: typed by hand from plan s3.1-3.4, 4.2, 4.3 and ADR-005; the YAML (filtered by `since`) is checked against it.
tests/privspec.py is not used. Read only. snapshot() = raw facts, compare() = both directions."""
import sys, json, hashlib
import r_common as R
import yaml
A, RL, M, G = "nexus_app", "nexus_outbox_relay", "nexus_mailer", "nexus_migrator"
OWN = ["nexus_invitation_lookup", "nexus_mail_prepare_owner", "nexus_mail_token_owner", "nexus_mail_complete_owner", "nexus_token_consume_owner"]
LOGIN = [A, RL, M, G]; NINE = LOGIN + OWN
TZ, NN, NOW = "timestamp with time zone", True, "now()"
L = "nexus_meta.schema_migrations"
def col(s):
    out = []
    for x in s.split(";"):
        p = [y.strip() for y in x.split("|")]
        out.append((p[0], {"tz": TZ}.get(p[1], p[1]), "NN" in p[2:], next((y[2:] for y in p[2:] if y.startswith("D:")), None)))
    return out
COLS = {
 "nexus.tenants": "id|uuid|NN; slug|text|NN; name|text|NN; status|text|NN; plan|text; settings|jsonb|NN|D:'{}'::jsonb; created_at|tz|NN|D:now(); updated_at|tz|NN",
 "nexus.users": "id|uuid|NN; email|text|NN; display_name|text|NN; avatar_url|text; status|text|NN; email_verified_at|tz; last_login_at|tz; created_at|tz|NN|D:now()",
 "nexus.user_credentials": "id|uuid|NN; user_id|uuid|NN; kind|text|NN; secret_hash|text; identity_provider_id|uuid; subject|text; created_at|tz|NN|D:now(); last_used_at|tz",
 "nexus.sessions": "id|uuid|NN; user_id|uuid|NN; token_hash|bytea|NN; created_at|tz|NN|D:now(); last_seen_at|tz|NN; idle_expires_at|tz|NN; absolute_expires_at|tz|NN; auth_methods|text[]|NN; auth_tenant_id|uuid; user_agent|text; ip|inet; revoked_at|tz",
 "nexus.auth_tokens": "id|uuid|NN; user_id|uuid|NN; purpose|text|NN; outbox_event_id|uuid|NN; token_hash|bytea; key_id|text|NN; created_at|tz|NN|D:now(); expires_at|tz|NN; sent_at|tz; consumed_at|tz; superseded_at|tz",
 "nexus.outbox_events": "id|uuid|NN; tenant_id|uuid; event_type|text|NN; payload|jsonb|NN; created_at|tz|NN|D:now(); dispatched_at|tz; attempts|integer|NN|D:0; last_error|text; dispatch_generation|bigint|NN|D:0; mail_lease_generation|bigint|NN|D:0; mail_lease_until|tz; mail_lease_holder|text; mail_send_generations|bigint[]|NN|D:'{}'::bigint[]; mail_completed_at|tz; mail_outcome|text; mail_provider_message_id|text; mail_completed_generation|bigint",
 "nexus.tenant_memberships": "id|uuid|NN; tenant_id|uuid|NN; user_id|uuid|NN; role|text|NN; status|text|NN; joined_at|tz|NN",
 "nexus.invitations": "id|uuid|NN; tenant_id|uuid|NN; email|text|NN; role|text|NN; token_hash|bytea; current_send_event_id|uuid; token_key_id|text; token_expires_at|tz; invited_by_user_id|uuid|NN; expires_at|tz|NN; accepted_at|tz; revoked_at|tz",
 "nexus.tasks": "id|uuid|NN; tenant_id|uuid|NN; title|text|NN; created_at|tz|NN|D:now()",
 L: "migration_id|text|NN; checksum|bytea|NN; applied_at|tz|NN|D:clock_timestamp(); applied_by|text|NN|D:CURRENT_USER"}
COLS = {t: col(s) for t, s in COLS.items()}; TABLES = set(COLS)
IN = lambda c, *v: f"CHECK (({c} = ANY (ARRAY[" + ", ".join(f"'{x}'::text" for x in v) + "])))"
FK = lambda c, t: f"FOREIGN KEY ({c}) REFERENCES nexus.{t}(id)"
PK, UTI = "PRIMARY KEY (id)", "UNIQUE (tenant_id, id)"
H32 = "CHECK ((octet_length(token_hash) = 32))"; ROLEC = IN("role", "owner", "admin", "member", "guest")
CONS = {
 "nexus.tenants": [PK, "UNIQUE (slug)", "CHECK ((slug ~ '^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$'::text))", IN("status", "active", "suspended", "pending_deletion")],
 "nexus.users": [PK, "UNIQUE (email)", "CHECK ((email = lower(email)))", IN("status", "active", "disabled")],
 "nexus.user_credentials": [PK, FK("user_id", "users"), IN("kind", "password", "totp", "webauthn", "oidc", "saml"), "UNIQUE (identity_provider_id, subject)"],
 "nexus.sessions": [PK, FK("user_id", "users"), "UNIQUE (token_hash)"],
 "nexus.auth_tokens": [PK, FK("user_id", "users"), IN("purpose", "email_verification", "password_reset"), "UNIQUE (outbox_event_id)", "UNIQUE (token_hash)", H32],
 "nexus.outbox_events": [PK, "CHECK ((attempts >= 0))", IN("mail_outcome", "sent", "skipped", "cancelled"), "CHECK ((cardinality(mail_send_generations) <= 8))", "CHECK ((mail_provider_message_id ~ '^[\\x21-\\x7E]{1,255}$'::text))"],
 "nexus.tenant_memberships": [PK, UTI, "UNIQUE (tenant_id, user_id)", FK("tenant_id", "tenants"), FK("user_id", "users"), ROLEC, IN("status", "active", "deactivated")],
 "nexus.invitations": [PK, UTI, "UNIQUE (token_hash)", FK("tenant_id", "tenants"), FK("invited_by_user_id", "users"), ROLEC, H32],
 "nexus.tasks": [PK, UTI, FK("tenant_id", "tenants")],
 L: ["PRIMARY KEY (migration_id)", "CHECK ((migration_id ~ '^[0-9]{3}_[a-z0-9_]+$'::text))", "CHECK ((octet_length(checksum) = 32))"]}
IDX = {("nexus.user_credentials", True, "(user_id) WHERE (kind = 'password'::text)"), ("nexus.sessions", False, "(user_id)"),
       ("nexus.outbox_events", False, "(created_at) WHERE (dispatched_at IS NULL)"),
       ("nexus.invitations", True, "(tenant_id, lower(email)) WHERE ((accepted_at IS NULL) AND (revoked_at IS NULL))")}
iso, sp, lt, st = "default_transaction_isolation=read committed", "search_path=nexus", "lock_timeout=2s", "statement_timeout=10s"
S2 = "('nexus','nexus_meta')"
GR = "CASE a.grantee WHEN 0 THEN 'PUBLIC' ELSE pg_get_userbyid(a.grantee)::text END, a.privilege_type, a.is_grantable, pg_get_userbyid(a.grantor)::text"
SQL = {
 "relations": f"SELECT n.nspname||'.'||c.relname, c.relkind::text, pg_get_userbyid(c.relowner)::text, c.relpersistence::text, c.reloptions::text FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname !~ '^pg_' AND n.nspname<>'information_schema' AND c.relkind NOT IN ('i','I')",
 "index_owners": f"SELECT c.oid::regclass::text, i.indrelid::regclass::text, pg_get_userbyid(c.relowner)::text FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname !~ '^pg_' AND n.nspname<>'information_schema'",
 "functions": "SELECT n.nspname||'.'||p.proname||'('||oidvectortypes(p.proargtypes)||')' FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname !~ '^pg_' AND n.nspname<>'information_schema'",
 "definer_anywhere": "SELECT oid::regprocedure::text FROM pg_proc WHERE prosecdef",
 "types": "SELECT n.nspname||'.'||t.typname, CASE WHEN c.relkind IS NOT NULL AND c.relkind<>'c' THEN 'row' WHEN EXISTS (SELECT 1 FROM pg_type e WHERE e.typarray=t.oid) THEN 'array' ELSE 'standalone' END, pg_get_userbyid(t.typowner)::text, t.typacl::text FROM pg_type t JOIN pg_namespace n ON n.oid=t.typnamespace LEFT JOIN pg_class c ON c.oid=t.typrelid WHERE n.nspname !~ '^pg_' AND n.nspname<>'information_schema'",
 "schemas": "SELECT nspname::text, pg_get_userbyid(nspowner)::text FROM pg_namespace WHERE nspname !~ '^pg_(toast_)?temp_'",
 "databases": "SELECT datname::text, pg_get_userbyid(datdba)::text, datallowconn, datistemplate, datconnlimit FROM pg_database",
 "columns": f"SELECT c.oid::regclass::text, a.attnum, a.attname::text, format_type(a.atttypid,a.atttypmod), a.attnotnull, pg_get_expr(d.adbin,d.adrelid), a.attidentity::text, a.attgenerated::text FROM pg_class c JOIN pg_attribute a ON a.attrelid=c.oid AND a.attnum>0 LEFT JOIN pg_attrdef d ON d.adrelid=c.oid AND d.adnum=a.attnum WHERE c.relnamespace::regnamespace::text IN {S2} AND c.relkind='r'",
 "constraints": "SELECT conrelid::regclass::text, contype::text, pg_get_constraintdef(oid), convalidated, condeferrable FROM pg_constraint WHERE connamespace::regnamespace::text !~ '^(pg_|information_schema)'",
 "plain_indexes": f"SELECT i.indrelid::regclass::text, i.indisunique, regexp_replace(pg_get_indexdef(i.indexrelid),'^.* USING btree ',''), i.indisvalid FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid WHERE c.relnamespace::regnamespace::text IN {S2} AND NOT EXISTS (SELECT 1 FROM pg_constraint k WHERE k.conindid=i.indexrelid AND k.contype IN ('p','u'))",
 "acl_database": f"SELECT d.datname::text, {GR} FROM pg_database d, aclexplode(COALESCE(d.datacl,acldefault('d',d.datdba))) a",
 "acl_schema": f"SELECT n.nspname::text, {GR} FROM pg_namespace n, aclexplode(COALESCE(n.nspacl,acldefault('n',n.nspowner))) a WHERE n.nspname IN ('nexus','nexus_meta','public')",
 "acl_relation": f"SELECT n.nspname||'.'||c.relname, {GR} FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace, aclexplode(COALESCE(c.relacl,acldefault('r',c.relowner))) a WHERE n.nspname IN ('nexus','nexus_meta','public') AND c.relkind IN ('r','p','v','m','f','S')",
 "acl_column": f"SELECT n.nspname||'.'||c.relname, t.attname::text, {GR} FROM pg_attribute t JOIN pg_class c ON c.oid=t.attrelid JOIN pg_namespace n ON n.oid=c.relnamespace, aclexplode(t.attacl) a WHERE n.nspname IN ('nexus','nexus_meta','public')",
 "acl_function": f"SELECT p.oid::regprocedure::text, {GR} FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace, aclexplode(COALESCE(p.proacl,acldefault('f',p.proowner))) a WHERE n.nspname IN ('nexus','nexus_meta','public')",
 "acl_default": f"SELECT pg_get_userbyid(d.defaclrole)::text, d.defaclnamespace::int8, d.defaclobjtype::text, {GR} FROM pg_default_acl d, aclexplode(d.defaclacl) a",
 "default_rows": "SELECT pg_get_userbyid(defaclrole)::text, defaclnamespace::int8, defaclobjtype::text FROM pg_default_acl",
 "acl_parameter": "SELECT parname, paracl::text FROM pg_parameter_acl",
 "acl_language": "SELECT lanname::text, lanacl::text FROM pg_language WHERE lanacl IS NOT NULL",
 "acl_tablespace": "SELECT spcname::text, spcacl::text FROM pg_tablespace WHERE spcacl IS NOT NULL",
 "system_acl_changed": "SELECT c.oid::regclass::text, c.relacl::text FROM pg_class c LEFT JOIN pg_init_privs i ON i.classoid='pg_class'::regclass AND i.objoid=c.oid AND i.objsubid=0 WHERE c.relnamespace='pg_catalog'::regnamespace AND c.relacl IS DISTINCT FROM i.initprivs UNION ALL SELECT c.oid::regclass::text, c.relacl::text FROM pg_class c WHERE c.relnamespace='information_schema'::regnamespace AND c.relacl::text NOT IN ('{postgres=arwdDxtm/postgres,=r/postgres}') UNION ALL SELECT p.oid::regprocedure::text, p.proacl::text FROM pg_proc p LEFT JOIN pg_init_privs i ON i.classoid='pg_proc'::regclass AND i.objoid=p.oid WHERE p.pronamespace IN ('pg_catalog'::regnamespace,'information_schema'::regnamespace) AND p.proacl IS DISTINCT FROM i.initprivs",
 "roles": "SELECT rolname::text, rolsuper, rolinherit, rolcreaterole, rolcreatedb, rolcanlogin, rolreplication, rolbypassrls, rolconnlimit, rolvaliduntil::text FROM pg_roles",
 "memberships": "SELECT roleid::regrole::text, member::regrole::text, admin_option, inherit_option, set_option, grantor::regrole::text FROM pg_auth_members",
 "settings": "SELECT CASE setrole WHEN 0 THEN '*' ELSE setrole::regrole::text END, COALESCE((SELECT datname::text FROM pg_database WHERE oid=setdatabase),'*'), unnest(setconfig) FROM pg_db_role_setting",
 "rls_on": "SELECT oid::regclass::text, relrowsecurity, relforcerowsecurity FROM pg_class WHERE relrowsecurity OR relforcerowsecurity",
 "policies": "SELECT polrelid::regclass::text, polname::text FROM pg_policy",
 "user_triggers": "SELECT tgrelid::regclass::text, tgname::text FROM pg_trigger WHERE NOT tgisinternal",
 "fk_triggers": "SELECT tgrelid::regclass::text, tgfoid::regproc::text, tgenabled::text, count(*) FROM pg_trigger WHERE tgisinternal GROUP BY 1,2,3",
 "other_objects": "SELECT 'rule '||rulename FROM pg_rules WHERE schemaname !~ '^(pg_|information_schema)' UNION ALL SELECT 'evt '||evtname FROM pg_event_trigger UNION ALL SELECT 'fdw '||fdwname FROM pg_foreign_data_wrapper UNION ALL SELECT 'srv '||srvname FROM pg_foreign_server UNION ALL SELECT 'pub '||pubname FROM pg_publication UNION ALL SELECT 'lo '||oid FROM pg_largeobject_metadata UNION ALL SELECT 'ext '||extname FROM pg_extension WHERE extname<>'plpgsql' UNION ALL SELECT 'op '||oprname FROM pg_operator WHERE oid>=16384 UNION ALL SELECT 'coll '||collname FROM pg_collation WHERE oid>=16384 UNION ALL SELECT 'conv '||conname FROM pg_conversion WHERE oid>=16384 UNION ALL SELECT 'opc '||opcname FROM pg_opclass WHERE oid>=16384 UNION ALL SELECT 'opf '||opfname FROM pg_opfamily WHERE oid>=16384 UNION ALL SELECT 'ts '||cfgname FROM pg_ts_config WHERE oid>=16384 UNION ALL SELECT 'tsd '||dictname FROM pg_ts_dict WHERE oid>=16384 UNION ALL SELECT 'stx '||stxname FROM pg_statistic_ext UNION ALL SELECT 'cast '||oid FROM pg_cast WHERE oid>=16384 UNION ALL SELECT 'lang '||lanname FROM pg_language WHERE oid>=16384",
 "ledger": f"SELECT migration_id, encode(checksum,'hex'), applied_by FROM {L}",
}
ROLES = "(SELECT rolname::text r FROM pg_roles UNION ALL SELECT 'public')"
RELS = f"(SELECT c.oid, n.nspname||'.'||c.relname o FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname IN {S2} AND c.relkind IN ('r','p','v','m','f','S'))"
EFF = {
 "eff_table": f"SELECT o, r, p, has_table_privilege(r::name, oid, p) FROM {RELS} t, {ROLES} x, unnest(ARRAY['SELECT','INSERT','UPDATE','DELETE','TRUNCATE','REFERENCES','TRIGGER','MAINTAIN']) p",
 "eff_column": f"SELECT o||'.'||a.attname, r, p, has_column_privilege(r::name, t.oid, a.attnum, p) FROM {RELS} t JOIN pg_attribute a ON a.attrelid=t.oid AND a.attnum>0, {ROLES} x, unnest(ARRAY['SELECT','INSERT','UPDATE','REFERENCES']) p",
 "eff_schema": f"SELECT s, r, p, has_schema_privilege(r::name, s, p) FROM unnest(ARRAY['nexus','nexus_meta','public']) s, {ROLES} x, unnest(ARRAY['USAGE','CREATE']) p",
 "eff_database": f"SELECT d.datname::text, r, p, has_database_privilege(r::name, d.oid, p) FROM pg_database d, {ROLES} x, unnest(ARRAY['CONNECT','CREATE','TEMPORARY']) p",
 "eff_type": f"SELECT n.nspname||'.'||t.typname, r, 'USAGE', has_type_privilege(r::name, t.oid, 'USAGE') FROM pg_type t JOIN pg_namespace n ON n.oid=t.typnamespace, {ROLES} x WHERE n.nspname IN {S2}",
 "eff_role": "SELECT a.rolname::text, b.rolname::text, m, pg_has_role(a.oid,b.oid,m) FROM pg_roles a, pg_roles b, unnest(ARRAY['MEMBER','USAGE','SET','MEMBER WITH ADMIN OPTION']) m WHERE NOT a.rolsuper AND a.oid<>b.oid AND (a.rolname ~ '^nexus_' OR b.rolname ~ '^nexus_' OR b.rolsuper)",
}
def snapshot(c):
    s = {k: sorted(([list(r) for r in c.execute(q).fetchall()]), key=str) for k, q in SQL.items()}
    for k, q in EFF.items():
        rows = c.execute(q).fetchall(); s[k] = sorted([list(r[:3]) for r in rows if r[3]]); s[k+"_checks"] = len(rows)
    return s
def digest(s): return hashlib.sha256(json.dumps(s, sort_keys=True).encode()).hexdigest()
def drop_self(rows, owner):  # owner's implicit entry (grantee = grantor = owner, no grant option)
    return [r for r in rows if not (r[-4] == r[-1] == owner(r[0]) and r[-2] is False)]
def compare(s, out=print):
    n = [0]; hits = []
    def cmp(name, exp, act):
        f = lambda z: {tuple(x) if isinstance(x, (list, tuple)) else (x,) for x in z}
        e, a = f(exp), f(act); m, u = e-a, a-e; n[0] += len(m)+len(u)
        out(f"[{'DIFF' if m or u else 'OK  '}] {name}: expected {len(e)}, actual {len(a)}, missing {len(m)}, unexpected {len(u)}")
        for t, z in (("missing", m), ("unexpected", u)):
            for x in sorted(z, key=str): hits.append((name, t, x))
            for x in sorted(z, key=str)[:12]: out(f"         {t}: {x}")
            if len(z) > 12: out(f"         ... {len(z)-12} more {t}")
    no = lambda rows: list(rows)
    out("-- YAML at `since` <= M020 against my typed expectation")
    Y = yaml.safe_load((R.H/"spec"/"privileges.yaml").read_text(encoding="utf-8")); at = lambda x: x in ("B0", "M010", "M020")
    cmp("yaml tables and columns", [(t, i, c[0]) for t, cs in COLS.items() for i, c in enumerate(cs, 1)], [(t, i, c) for t, d in Y["tables"].items() if at(d["since"]) for i, c in enumerate(d["columns"], 1)])
    cmp("yaml table grants in force", [], [(t, r) for t, d in Y["tables"].items() for r, b in d["grants"].items() if at(b["since"])])
    cmp("yaml functions and types in force", [], [k for z in ("functions", "types") for k, d in Y[z].items() if at(d["since"])])
    cmp("yaml schema USAGE in force", [("nexus", r) for r in NINE if r != G], [(k, r) for k, d in Y["schemas"].items() for p, b in d["grants"].items() if at(b["since"]) for r in b["roles"]])
    cmp("yaml default ACLs in force", [(r, k) for r in [G]+OWN for k in ("function", "type")], [(d["role"], d["kind"]) for d in Y["default_acl"] if at(d["since"])])
    out("-- inventory and ownership")
    cmp("relations (kind, owner, persistence, options)", [(t, "r", G, "p", None) for t in TABLES], s["relations"])
    cmp("indexes off the expected tables or not owned by the migrator", [], [r for r in s["index_owners"] if r[1] not in TABLES or r[2] != G])
    cmp("functions and procedures", [], s["functions"]); cmp("SECURITY DEFINER functions in the database", [], s["definer_anywhere"])
    cmp("types (class, owner, raw ACL NULL)", [(t.split(".")[0]+"."+p+t.split(".")[1], k, G, None) for t in TABLES for p, k in (("", "row"), ("_", "array"))], s["types"])
    cmp("schemas (owner)", [("nexus", G), ("nexus_meta", G), ("public", "pg_database_owner"), ("pg_catalog", "postgres"), ("information_schema", "postgres"), ("pg_toast", "postgres")], s["schemas"])
    cmp("databases (owner, allowconn, template, limit)", [("nexus_g2", "postgres", True, False, -1), ("postgres", "postgres", True, False, -1), ("template1", "postgres", True, True, -1), ("template0", "postgres", False, True, -1)], s["databases"])
    cmp("other objects (rules, event triggers, FDW, publications, operators ...)", [], s["other_objects"])
    out("-- columns, constraints, indexes")
    cmp("columns (position, name, type, not null, default, identity, generated)", [(t, i, *c, "", "") for t, cs in COLS.items() for i, c in enumerate(cs, 1)], s["columns"])
    k = {"P": "p", "U": "u", "C": "c", "F": "f"}
    cmp("constraints (type, definition, validated, deferrable)", [(t, k[d[0]], d, True, False) for t, ds in CONS.items() for d in ds] + [(t, "n", f"NOT NULL {c[0]}", True, False) for t, cs in COLS.items() for c in cs if c[2]], s["constraints"])
    cmp("indexes without a constraint", [(*x, True) for x in IDX], s["plain_indexes"])
    cmp("index count", [(sum(d[0] in "PU" for ds in CONS.values() for d in ds) + len(IDX),)], [(len(s["index_owners"]),)])
    out("-- ACLs: grantee, privilege, grant option, grantor (owner's implicit entry left out, NULL read as the built-in default)")
    dbo = {r[0]: r[1] for r in s["databases"]}; nso = {r[0]: r[1] for r in s["schemas"]}; ro = {r[0]: r[2] for r in s["relations"]}
    cmp("database", [("nexus_g2", r, "CONNECT", False, "postgres") for r in LOGIN], drop_self(s["acl_database"], dbo.get))
    cmp("schema", [("nexus", r, "USAGE", False, G) for r in NINE if r != G], drop_self(s["acl_schema"], nso.get))
    cmp("relation", [], drop_self(s["acl_relation"], ro.get)); cmp("column", [], s["acl_column"]); cmp("function", [], s["acl_function"])
    cmp("PUBLIC anywhere above", [], [r for z in ("acl_database", "acl_schema", "acl_relation", "acl_column", "acl_function") for r in s[z] if "PUBLIC" in r])
    cmp("grant options anywhere", [], [r for z in s if z.startswith("acl_") and z not in ("acl_parameter", "acl_language", "acl_tablespace") for r in s[z] if r[-2]])
    dk = [(r, 0, o) for r in [G]+OWN for o in ("f", "T")]
    cmp("default privilege rows", dk, s["default_rows"]); cmp("default privilege entries", [(*x, x[0], {"f": "EXECUTE", "T": "USAGE"}[x[2]], False, x[0]) for x in dk], s["acl_default"])
    cmp("parameter, language, tablespace ACLs", [], s["acl_parameter"]+s["acl_language"]+s["acl_tablespace"])
    cmp("system objects whose ACL differs from initdb", [], s["system_acl_changed"])
    out("-- roles")
    cmp("nexus and other non-built-in roles", [(r, False, r not in OWN, False, False, r in LOGIN, False, False, -1, None) for r in NINE] + [("postgres", True, True, True, True, True, True, True, -1, None)], [r for r in s["roles"] if not r[0].startswith("pg_")])
    cmp("built-in roles with any attribute", [], [r for r in s["roles"] if r[0].startswith("pg_") and (r[1] or any(r[3:8]))])
    cmp("memberships (admin, inherit, set, grantor)", [(o, G, False, False, True, "postgres") for o in OWN] + [(r, "pg_monitor", False, True, True, "postgres") for r in ("pg_read_all_settings", "pg_read_all_stats", "pg_stat_scan_tables")], s["memberships"])
    cmp("role and database settings", [(r, "nexus_g2", x) for r in LOGIN for x in (iso, sp)] + [(r, "nexus_g2", x) for r in (RL, M) for x in (lt, st)] + [("*", "nexus_g2", "idle_in_transaction_session_timeout=30s")], s["settings"])
    out("-- RLS, policies, triggers, ledger")
    cmp("tables with RLS", [], s["rls_on"]); cmp("policies", [], s["policies"]); cmp("user triggers", [], s["user_triggers"])
    fk = [(t, d.split("nexus.")[1].split("(")[0]) for t, ds in CONS.items() for d in ds if d[0] == "F"]; ft = {}
    for t, p in fk:
        for x, f in ((t, "RI_FKey_check_ins"), (t, "RI_FKey_check_upd"), ("nexus."+p, "RI_FKey_noaction_del"), ("nexus."+p, "RI_FKey_noaction_upd")): ft[(x, f)] = ft.get((x, f), 0)+1
    norm = [[r[0], r[1].replace("pg_catalog.", "").strip('"'), r[2], r[3]] for r in s["fk_triggers"]]
    cmp(f"internal foreign-key triggers ({sum(ft.values())} in all)", [(*k2, "O", v) for k2, v in ft.items()], norm)
    cmp("ledger rows (id, SHA-256 of the file, applied_by)", [(p.stem, hashlib.sha256(p.read_bytes().decode().replace("\r\n", "\n").encode()).hexdigest(), G) for p in (R.H/"migrations").glob("*.sql")], s["ledger"])
    out("-- effective privileges, every role in pg_roles plus PUBLIC")
    rs = [r[0] for r in s["roles"]]; su = [r[0] for r in s["roles"] if r[1]]; top = su+[G]
    TP = "SELECT INSERT UPDATE DELETE TRUNCATE REFERENCES TRIGGER MAINTAIN".split(); CP = "SELECT INSERT UPDATE REFERENCES".split()
    PRE = {("pg_read_all_data", "SELECT"), ("pg_maintain", "MAINTAIN")} | {("pg_write_all_data", p) for p in ("INSERT", "UPDATE", "DELETE")}
    cs = [f"{t}.{x[0]}" for t, v in COLS.items() for x in v]
    chk = lambda z: f"({s[z+'_checks']} checks)"
    cmp("tables "+chk("eff_table"), [(t, r, p) for t in TABLES for r in top for p in TP] + [(t, r, p) for t in TABLES for r, p in PRE], s["eff_table"])
    cmp("columns "+chk("eff_column"), [(t, r, p) for t in cs for r in top for p in CP] + [(t, r, p) for t in cs for r, p in PRE if p in CP], s["eff_column"])
    cmp("schemas "+chk("eff_schema"), [(z, r, p) for z in ("nexus", "nexus_meta", "public") for r in su for p in ("USAGE", "CREATE")] + [(z, G, p) for z in ("nexus", "nexus_meta") for p in ("USAGE", "CREATE")] + [("nexus", r, "USAGE") for r in NINE] + [(z, r, "USAGE") for z in ("nexus", "nexus_meta", "public") for r in ("pg_read_all_data", "pg_write_all_data")] + [("public", "pg_database_owner", p) for p in ("USAGE", "CREATE")], s["eff_schema"])
    cmp("databases "+chk("eff_database"), [(d, r, p) for d in dbo for r in su for p in ("CONNECT", "CREATE", "TEMPORARY")] + [("nexus_g2", r, "CONNECT") for r in LOGIN], s["eff_database"])
    cmp("row and array types, built-in PUBLIC USAGE "+chk("eff_type"), [(t.split(".")[0]+"."+p+t.split(".")[1], r, "USAGE") for t in TABLES for p in ("", "_") for r in rs+["public"]], s["eff_type"])
    cmp("role reach "+chk("eff_role"), [(G, o, m) for o in OWN for m in ("MEMBER", "SET")], s["eff_role"])
    out(f"TOTAL DIFFERENCES: {n[0]}")
    return hits
if __name__ == "__main__":
    c = R.ro()
    print("cluster:", c.execute("SELECT version(), pg_postmaster_start_time()::text, pg_snapshot_xmax(pg_current_snapshot())::text").fetchone())
    s = snapshot(c)
    print("ledger:", c.execute(f"SELECT migration_id, applied_at::text, xmin::text FROM {L} ORDER BY 1").fetchall())
    print("ledger row xids against row-provenance of nexus objects:", c.execute("SELECT (SELECT array_agg(DISTINCT xmin::text) FROM pg_class WHERE relnamespace='nexus'::regnamespace), (SELECT array_agg(DISTINCT xmin::text) FROM pg_default_acl), (SELECT xmin::text FROM pg_namespace WHERE nspname='nexus')").fetchone())
    c.rollback(); c.close()
    compare(s); print("snapshot sha256:", digest(s))
    if len(sys.argv) > 1: open(sys.argv[1], "w", encoding="utf-8").write(json.dumps(s, indent=1, sort_keys=True))
