"""Independent two-way comparison: ADR-005 matrix (transcribed by hand here) == YAML == live catalog (M080).
Does not import tests/privspec.py or any earlier review script. Read only."""
import sys, json, hashlib
from collections import Counter
sys.path.insert(0, sys.argv[1])
import ro, g2db, yaml
c, who = ro.connect()
print("connection:", who)
def q(s, *a): return [tuple(r) for r in c.execute(s, *a).fetchall()]
Y = yaml.safe_load((g2db.ROOT/"spec"/"privileges.yaml").read_text(encoding="utf-8"))
ST = {s: i for i, s in enumerate(Y["stages"])}
DIFFS = 0
def cmp(name, exp, act):
    global DIFFS
    exp, act = set(exp), set(act)
    m, u = exp-act, act-exp
    DIFFS += len(m)+len(u)
    print(f"[{'OK ' if not m and not u else 'DIFF'}] {name}: expected {len(exp)}, actual {len(act)}, missing {len(m)}, unexpected {len(u)}")
    for t, s in (("missing", m), ("unexpected", u)):
        for x in sorted(s, key=str)[:60]: print("      ", t, x)

# ------------------------------------------------------------------ ADR-005 s2.8.8.4 / .1 / .2 / s2.4, by hand
A, R, M, G = "nexus_app", "nexus_outbox_relay", "nexus_mailer", "nexus_migrator"
IL, PO, TO, CO, KO = "nexus_invitation_lookup", "nexus_mail_prepare_owner", "nexus_mail_token_owner", "nexus_mail_complete_owner", "nexus_token_consume_owner"
NINE = [A, R, M, G, IL, PO, TO, CO, KO]; OWNERS = [IL, PO, TO, CO, KO]; LOGIN = [A, R, M, G]
SESS = "id user_id token_hash created_at last_seen_at idle_expires_at absolute_expires_at auth_methods auth_tenant_id user_agent ip revoked_at"
OB = ("id tenant_id event_type payload created_at dispatched_at attempts last_error dispatch_generation mail_lease_generation "
      "mail_lease_until mail_lease_holder mail_send_generations mail_completed_at mail_outcome mail_provider_message_id mail_completed_generation")
minus = lambda s, x: " ".join(w for w in s.split() if w != x)
ADR = {  # (table, role): {priv: columns or None for table level}
 ("tenants", A): dict(SELECT="id slug name status plan settings", INSERT="id slug name status settings created_at updated_at", UPDATE="name settings updated_at"),
 ("tenants", PO): dict(SELECT="id name"),
 ("users", A): dict(SELECT="id email display_name avatar_url status email_verified_at last_login_at", INSERT="id email display_name status created_at", UPDATE="display_name avatar_url email_verified_at last_login_at"),
 ("users", PO): dict(SELECT="id email display_name"),
 ("user_credentials", A): dict(SELECT="id user_id kind secret_hash last_used_at", INSERT="id user_id kind secret_hash created_at", UPDATE="secret_hash last_used_at"),
 ("sessions", A): dict(SELECT=SESS, INSERT=minus(SESS, "revoked_at"), UPDATE="last_seen_at idle_expires_at revoked_at", DELETE=None),
 ("auth_tokens", A): dict(SELECT="id user_id purpose expires_at consumed_at superseded_at", INSERT="id user_id purpose outbox_event_id key_id created_at expires_at", UPDATE="superseded_at", DELETE=None),
 ("auth_tokens", PO): dict(SELECT="id user_id purpose outbox_event_id key_id expires_at consumed_at superseded_at"),
 ("auth_tokens", TO): dict(SELECT="id purpose outbox_event_id token_hash key_id expires_at consumed_at superseded_at", UPDATE="token_hash"),
 ("auth_tokens", CO): dict(SELECT="outbox_event_id sent_at", UPDATE="sent_at"),
 ("auth_tokens", KO): dict(SELECT="id user_id purpose token_hash expires_at consumed_at superseded_at", UPDATE="consumed_at superseded_at"),
 ("outbox_events", A): dict(INSERT=None),
 ("outbox_events", R): dict(SELECT=minus(OB, "payload"), UPDATE="dispatched_at dispatch_generation attempts last_error", DELETE=None),
 ("outbox_events", PO): dict(SELECT="id event_type created_at dispatched_at dispatch_generation mail_lease_generation mail_lease_until mail_completed_at", UPDATE="mail_lease_generation mail_lease_until mail_lease_holder mail_completed_at mail_outcome mail_completed_generation"),
 ("outbox_events", TO): dict(SELECT="id event_type mail_lease_generation mail_lease_until mail_completed_at mail_send_generations", UPDATE="mail_send_generations"),
 ("outbox_events", CO): dict(SELECT="id event_type mail_send_generations mail_completed_at mail_outcome mail_provider_message_id", UPDATE="mail_completed_at mail_outcome mail_provider_message_id mail_completed_generation"),
 ("tenant_memberships", A): dict(SELECT=None, INSERT=None, UPDATE=None),
 ("invitations", A): dict(SELECT=None, INSERT=None, UPDATE=None),
 ("invitations", PO): dict(SELECT="id tenant_id email role invited_by_user_id current_send_event_id token_key_id token_expires_at expires_at accepted_at revoked_at"),
 ("invitations", TO): dict(SELECT="id current_send_event_id token_hash token_key_id token_expires_at expires_at accepted_at revoked_at", UPDATE="token_hash"),
 ("invitations", IL): dict(SELECT="id tenant_id email role token_hash expires_at accepted_at revoked_at"),  # ADR: "minimal columns"; list = YAML T-6 interpretation
 ("tasks", A): dict(SELECT=None, INSERT=None, UPDATE=None, DELETE=None),
}
adr_t, adr_c = set(), set()
for (t, r), ps in ADR.items():
    for p, cols in ps.items():
        if cols is None: adr_t.add((f"nexus.{t}", r, p))
        else: adr_c |= {(f"nexus.{t}", col, r, p) for col in cols.split()}
FN = {"nexus.mail_prepare(uuid, bigint, text)": (PO, True, M), "nexus.mail_record_token(uuid, bigint, bytea, text)": (TO, True, M),
      "nexus.mail_mark_sent(uuid, bigint, text)": (CO, True, M), "nexus.invitation_lookup(bytea)": (IL, True, A),
      "nexus.auth_consume_token(text, bytea)": (KO, True, A)}
FN |= {f"nexus.guard_{t}()": (G, False, None) for t in "outbox_events auth_tokens invitations users tenants user_credentials sessions".split()}
TY = {"nexus.mail_prepare_result": PO, "nexus.invitation_lookup_result": IL}
TAB = {f"nexus.{t}" for t in "tenants users user_credentials sessions auth_tokens outbox_events tenant_memberships invitations tasks".split()} | {"nexus_meta.schema_migrations"}

# ------------------------------------------------------------------ YAML, derived again here
y_t, y_c = set(), set()
for t, d in Y["tables"].items():
    for r, b in d["grants"].items():
        for p, v in b.items():
            if p == "since": continue
            if v == "table": y_t.add((t, r, p))
            else: y_c |= {(t, col, r, p) for col in v["columns"]}
print("\n== 1. ADR (by hand) against YAML")
cmp("table-level grants", adr_t, y_t); cmp("column-level grants", adr_c, y_c)
cmp("tables", TAB, Y["tables"])
cmp("functions (owner, definer, grantees)", {(n, o, s, (g,) if g else ()) for n, (o, s, g) in FN.items()},
    {(f"{n}({f['args']})", f["owner"], f["security_definer"], tuple(f["grants"].get("EXECUTE", []))) for n, f in Y["functions"].items()})
cmp("types", TY.items(), {(n, t["owner"]) for n, t in Y["types"].items()})
cmp("schema USAGE", {("nexus", r) for r in NINE if r != G}, {(s, r) for s, d in Y["schemas"].items() for r in d["grants"].get("USAGE", {}).get("roles", [])})
cmp("database CONNECT", set(LOGIN), Y["databases"]["nexus_g2"]["grants"]["CONNECT"])

print("\n== 2. Object inventory, both schemas (and public)")
cmp("relations that can hold data", {(t, "r") for t in Y["tables"]}, q("SELECT n.nspname||'.'||c.relname, c.relkind::text FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname !~ '^pg_' AND n.nspname<>'information_schema' AND c.relkind NOT IN ('i','I','c')"))
cmp("indexes: parents outside the YAML tables", [], q("SELECT i.indexrelid::regclass::text, i.indrelid::regclass::text FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname !~ '^pg_' AND n.nspname<>'information_schema' AND NOT i.indrelid::regclass::text = ANY(%s)", (sorted(Y["tables"]),)))
cmp("functions and procedures", {(f"{n}({f['args']})", "f") for n, f in Y["functions"].items()}, q("SELECT n.nspname||'.'||p.proname||'('||oidvectortypes(p.proargtypes)||')', p.prokind::text FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname !~ '^pg_' AND n.nspname<>'information_schema'"))
cmp("types other than row types and arrays", Y["types"], [x[0] for x in q("SELECT n.nspname||'.'||t.typname FROM pg_type t JOIN pg_namespace n ON n.oid=t.typnamespace LEFT JOIN pg_class c ON c.oid=t.typrelid WHERE n.nspname !~ '^pg_' AND n.nspname<>'information_schema' AND NOT (t.typtype='c' AND c.relkind<>'c') AND NOT EXISTS (SELECT 1 FROM pg_type e WHERE e.typarray=t.oid)")])
cmp("schemas", {"nexus", "nexus_meta", "public", "information_schema", "pg_catalog", "pg_toast"}, [x[0] for x in q("SELECT nspname::text FROM pg_namespace WHERE nspname !~ '^pg_(toast_)?temp_'")])
cmp("columns, name and order", {(t, i+1, n) for t, d in Y["tables"].items() for i, n in enumerate(d["columns"])}, q("SELECT c.oid::regclass::text, a.attnum, a.attname::text FROM pg_attribute a JOIN pg_class c ON c.oid=a.attrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname IN ('nexus','nexus_meta') AND c.relkind='r' AND a.attnum>0"))
cmp("sequences, identity, generated, nextval", [], q("SELECT c.relname::text FROM pg_class c WHERE relkind='S' AND relnamespace::regnamespace::text !~ '^pg_' UNION ALL SELECT a.attname::text FROM pg_attribute a WHERE (attidentity<>'' OR attgenerated<>'') UNION ALL SELECT pg_get_expr(adbin,adrelid) FROM pg_attrdef WHERE pg_get_expr(adbin,adrelid) ILIKE '%%nextval%%'"))
for k, s in (("extensions other than plpgsql", "SELECT extname::text FROM pg_extension WHERE extname<>'plpgsql'"), ("event triggers", "SELECT evtname::text FROM pg_event_trigger"), ("FDWs", "SELECT fdwname::text FROM pg_foreign_data_wrapper"), ("publications", "SELECT pubname::text FROM pg_publication"), ("large objects", "SELECT oid::text FROM pg_largeobject_metadata"), ("rules", "SELECT rulename::text FROM pg_rules WHERE schemaname !~ '^pg_' AND schemaname<>'information_schema'"), ("parameter ACLs", "SELECT parname FROM pg_parameter_acl"), ("triggers or policies on the ledger", "SELECT tgname::text FROM pg_trigger WHERE tgrelid='nexus_meta.schema_migrations'::regclass UNION ALL SELECT polname::text FROM pg_policy WHERE polrelid='nexus_meta.schema_migrations'::regclass")):
    cmp(k, [], q(s))

print("\n== 3. Ownership and SECURITY DEFINER")
cmp("databases", {(n, d["owner"]) for n, d in Y["databases"].items()}, q("SELECT datname::text, pg_get_userbyid(datdba)::text FROM pg_database"))
cmp("schemas", {(n, d["owner"]) for n, d in Y["schemas"].items()}, q("SELECT nspname::text, pg_get_userbyid(nspowner)::text FROM pg_namespace WHERE nspname IN ('nexus','nexus_meta')"))
cmp("relations and indexes not owned by the migrator", {(n, o) for n, o in TY.items()}, q("SELECT c.oid::regclass::text, pg_get_userbyid(c.relowner)::text FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname IN ('nexus','nexus_meta') AND c.relowner<>'nexus_migrator'::regrole"))
cmp("functions (owner, definer)", {(f"{n}({f['args']})", f["owner"], f["security_definer"]) for n, f in Y["functions"].items()}, q("SELECT n.nspname||'.'||p.proname||'('||oidvectortypes(p.proargtypes)||')', pg_get_userbyid(p.proowner)::text, p.prosecdef FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname IN ('nexus','nexus_meta')"))
cmp("SECURITY DEFINER functions in the whole database", {n for n, v in FN.items() if v[1]}, [x[0] for x in q("SELECT n.nspname||'.'||p.proname||'('||oidvectortypes(p.proargtypes)||')' FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE p.prosecdef")])
cmp("standalone types and their arrays (owner)", {(n, o) for n, o in TY.items()} | {(n.replace("nexus.", "nexus._"), o) for n, o in TY.items()}, q("SELECT n.nspname||'.'||t.typname, pg_get_userbyid(t.typowner)::text FROM pg_type t JOIN pg_namespace n ON n.oid=t.typnamespace WHERE n.nspname IN ('nexus','nexus_meta') AND t.typowner<>'nexus_migrator'::regrole"))

print("\n== 4. Raw ACLs: (object, grantee, privilege, grant option, grantor), NULL read through acldefault, owner self-entries listed apart")
GR = "CASE a.grantee WHEN 0 THEN 'PUBLIC' ELSE pg_get_userbyid(a.grantee)::text END, a.privilege_type, a.is_grantable, pg_get_userbyid(a.grantor)::text"
def raw(kind, sql, exp, owners):
    rows = q(sql)
    self_, rest = [], []
    for r in rows:
        key, g, p, o, by = r[:-4], r[-4], r[-3], r[-2], r[-1]
        (self_ if g == by == owners(key) else rest).append(r)
    cmp(kind, exp, rest)
    print(f"        owner self-entries: {len(self_)}; with grant option {sum(1 for r in self_ if r[-2])}")
dbo = dict(q("SELECT datname::text, pg_get_userbyid(datdba)::text FROM pg_database"))
raw("database ACLs (all 4)", f"SELECT d.datname::text, {GR} FROM pg_database d, aclexplode(COALESCE(d.datacl, acldefault('d',d.datdba))) a", {("nexus_g2", r, "CONNECT", False, "postgres") for r in LOGIN}, lambda k: dbo[k[0]])
nso = dict(q("SELECT nspname::text, pg_get_userbyid(nspowner)::text FROM pg_namespace"))
raw("schema ACLs (nexus, nexus_meta, public)", f"SELECT n.nspname::text, {GR} FROM pg_namespace n, aclexplode(COALESCE(n.nspacl, acldefault('n',n.nspowner))) a WHERE n.nspname IN ('nexus','nexus_meta','public')", {("nexus", r, "USAGE", False, G) for r in NINE if r != G}, lambda k: nso[k[0]])
raw("table ACLs", f"SELECT n.nspname||'.'||c.relname, {GR} FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace, aclexplode(COALESCE(c.relacl, acldefault('r',c.relowner))) a WHERE n.nspname IN ('nexus','nexus_meta','public') AND c.relkind IN ('r','p','v','m','f','S')", {(t, r, p, False, G) for t, r, p in y_t}, lambda k: G)
raw("column ACLs (attnum of any sign)", f"SELECT n.nspname||'.'||c.relname, at.attname::text, {GR} FROM pg_attribute at JOIN pg_class c ON c.oid=at.attrelid JOIN pg_namespace n ON n.oid=c.relnamespace, aclexplode(at.attacl) a WHERE n.nspname IN ('nexus','nexus_meta','public')", {(t, col, r, p, False, G) for t, col, r, p in y_c}, lambda k: G)
fo = {n: v[0] for n, v in FN.items()}
raw("function ACLs", f"SELECT n.nspname||'.'||p.proname||'('||oidvectortypes(p.proargtypes)||')', {GR} FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace, aclexplode(COALESCE(p.proacl, acldefault('f',p.proowner))) a WHERE n.nspname IN ('nexus','nexus_meta','public')", {(n, g, "EXECUTE", False, o) for n, (o, s, g) in FN.items() if g}, lambda k: fo.get(k[0]))
raw("standalone type ACLs", f"SELECT n.nspname||'.'||t.typname, {GR} FROM pg_type t JOIN pg_namespace n ON n.oid=t.typnamespace LEFT JOIN pg_class c ON c.oid=t.typrelid, aclexplode(COALESCE(t.typacl, acldefault('T',t.typowner))) a WHERE n.nspname IN ('nexus','nexus_meta','public') AND NOT (t.typtype='c' AND c.relkind<>'c') AND t.typcategory<>'A'", [], lambda k: TY.get(k[0]))
rt = q("SELECT n.nspname||'.'||t.typname, t.typacl::text FROM pg_type t JOIN pg_namespace n ON n.oid=t.typnamespace LEFT JOIN pg_class c ON c.oid=t.typrelid WHERE n.nspname IN ('nexus','nexus_meta') AND ((t.typtype='c' AND c.relkind<>'c') OR t.typcategory='A')")
print(f"        row types and array types: {len(rt)}, typacl NULL (built-in PUBLIC USAGE): {sum(1 for r in rt if r[1] is None)}")
cmp("default ACLs, all rows", {(d["role"], 0, {"function": "f", "type": "T"}[d["kind"]], d["role"], {"function": "EXECUTE", "type": "USAGE"}[d["kind"]], False, d["role"]) for d in Y["default_acl"]}, q(f"SELECT pg_get_userbyid(d.defaclrole)::text, d.defaclnamespace::int8, d.defaclobjtype::text, {GR} FROM pg_default_acl d, aclexplode(d.defaclacl) a"))
cmp("default ACL rows with an empty ACL", [], q("SELECT pg_get_userbyid(defaclrole)::text FROM pg_default_acl WHERE cardinality(defaclacl)=0"))
cmp("any ACL in pg_catalog or information_schema naming a nexus role or a non-initdb grantee", [], q("SELECT s.classid::regclass::text, s.objid::text, s.refobjid::regrole::text FROM pg_shdepend s WHERE s.refclassid='pg_authid'::regclass AND s.deptype IN ('a','i') AND s.refobjid::regrole::text ~ '^nexus_' AND NOT (s.classid='pg_database'::regclass OR s.objid IN (SELECT oid FROM pg_class WHERE relnamespace IN ('nexus'::regnamespace) UNION ALL SELECT oid FROM pg_proc WHERE pronamespace='nexus'::regnamespace UNION ALL SELECT 'nexus'::regnamespace::oid))"))
cmp("PUBLIC grants beyond initdb in system schemas", [], q("""
 SELECT c.oid::regclass::text, a.privilege_type FROM pg_class c CROSS JOIN LATERAL aclexplode(c.relacl) a WHERE c.relnamespace IN ('pg_catalog'::regnamespace,'information_schema'::regnamespace,'pg_toast'::regnamespace) AND a.grantee=0 AND a.privilege_type NOT IN ('SELECT')
 UNION ALL SELECT x.oid::regclass::text, 'catalog column '||a.privilege_type FROM pg_class x JOIN pg_attribute t ON t.attrelid=x.oid CROSS JOIN LATERAL aclexplode(t.attacl) a WHERE x.relnamespace IN ('pg_catalog'::regnamespace,'information_schema'::regnamespace) AND a.grantee=0 AND a.privilege_type<>'SELECT'"""))

print("\n== 5. Roles, memberships, settings")
cmp("role attributes (super, inherit, createrole, createdb, login, replication, bypassrls)", {(r, False, r not in OWNERS, False, False, r in LOGIN, False, False) for r in NINE}, q("SELECT rolname::text, rolsuper, rolinherit, rolcreaterole, rolcreatedb, rolcanlogin, rolreplication, rolbypassrls FROM pg_roles WHERE rolname !~ '^pg_' AND rolname<>'postgres'"))
cmp("login or privileged built-in roles", {("postgres",)}, q("SELECT rolname::text FROM pg_roles WHERE (rolname ~ '^pg_' OR rolname='postgres') AND (rolcanlogin OR rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb OR rolreplication)"))
cmp("memberships (role, member, admin, inherit, set, grantor)", {(o, G, False, False, True, "postgres") for o in OWNERS} | {(r, "pg_monitor", False, True, True, "postgres") for r in ("pg_read_all_settings", "pg_read_all_stats", "pg_stat_scan_tables")}, q("SELECT roleid::regrole::text, member::regrole::text, admin_option, inherit_option, set_option, grantor::regrole::text FROM pg_auth_members"))
iso, sp = "default_transaction_isolation=read committed", "search_path=nexus"
cmp("settings, every pg_db_role_setting row", {(A, "nexus_g2", frozenset([iso, sp])), (G, "nexus_g2", frozenset([iso, sp])), (R, "nexus_g2", frozenset([iso, sp, "lock_timeout=2s", "statement_timeout=10s"])), (M, "nexus_g2", frozenset([iso, sp, "lock_timeout=2s", "statement_timeout=10s"])), ("*", "nexus_g2", frozenset(["idle_in_transaction_session_timeout=30s"]))},
    [(a, b, frozenset(s)) for a, b, s in q("SELECT CASE setrole WHEN 0 THEN '*' ELSE setrole::regrole::text END, COALESCE((SELECT datname::text FROM pg_database WHERE oid=setdatabase),'*'), setconfig FROM pg_db_role_setting")])

print("\n== 6. Effective privileges, every role in pg_roles plus PUBLIC, both directions")
roles = [r[0] for r in q("SELECT rolname::text FROM pg_roles ORDER BY 1")] + ["public"]
sup = {r[0] for r in q("SELECT rolname::text FROM pg_roles WHERE rolsuper")}
PRE = {"pg_read_all_data": {"SELECT"}, "pg_write_all_data": {"INSERT", "UPDATE", "DELETE"}, "pg_maintain": {"MAINTAIN"}}
n = 0; exp, act = set(), set()
TP = "SELECT INSERT UPDATE DELETE TRUNCATE REFERENCES TRIGGER MAINTAIN".split(); CP = "SELECT INSERT UPDATE REFERENCES".split()
for t, r, p, ok in q("SELECT t, r, p, has_table_privilege(r::name, t, p) FROM unnest(%s::text[]) t, unnest(%s::text[]) r, unnest(%s::text[]) p", (sorted(Y["tables"]), roles, TP)):
    n += 1
    if ok: act.add(("table", t, r, p))
    if r in sup or r == G or (t, r, p) in y_t or p in PRE.get(r, ()): exp.add(("table", t, r, p))
cmp(f"tables ({n} checks)", exp, act)
n = 0; exp, act = set(), set()
for t, col, r, p, ok in q("SELECT c.oid::regclass::text, at.attname::text, r, p, has_column_privilege(r::name, c.oid, at.attnum, p) FROM pg_class c JOIN pg_attribute at ON at.attrelid=c.oid AND at.attnum>0, unnest(%s::text[]) r, unnest(%s::text[]) p WHERE c.relnamespace IN ('nexus'::regnamespace,'nexus_meta'::regnamespace) AND c.relkind='r'", (roles, CP)):
    n += 1
    if ok: act.add((t, col, r, p))
    if r in sup or r == G or (t, r, p) in y_t or (t, col, r, p) in y_c or p in PRE.get(r, ()): exp.add((t, col, r, p))
cmp(f"columns ({n} checks)", exp, act)
n = 0; exp, act = set(), set()
for s, r, p, ok in q("SELECT s, r, p, has_schema_privilege(r::name, s, p) FROM unnest(ARRAY['nexus','nexus_meta','public']) s, unnest(%s::text[]) r, unnest(ARRAY['USAGE','CREATE']) p", (roles,)):
    n += 1
    if ok: act.add((s, r, p))
    if r in sup or (r == G and s != "public") or (s == "nexus" and p == "USAGE" and r in NINE) or (p == "USAGE" and r in ("pg_read_all_data", "pg_write_all_data")) or (s == "public" and r == "pg_database_owner"): exp.add((s, r, p))
cmp(f"schemas ({n} checks)", exp, act)
n = 0; exp, act = set(), set()
for d, r, p, ok in q("SELECT d.datname::text, r, p, has_database_privilege(r::name, d.oid, p) FROM pg_database d, unnest(%s::text[]) r, unnest(ARRAY['CONNECT','TEMPORARY','CREATE']) p", (roles,)):
    n += 1
    if ok: act.add((d, r, p))
    if r in sup or (d == "nexus_g2" and p == "CONNECT" and r in LOGIN): exp.add((d, r, p))
cmp(f"databases ({n} checks)", exp, act)
n = 0; exp, act = set(), set()
for f, r, ok in q("SELECT n.nspname||'.'||p.proname||'('||oidvectortypes(p.proargtypes)||')', r, has_function_privilege(r::name, p.oid, 'EXECUTE') FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace, unnest(%s::text[]) r WHERE n.nspname IN ('nexus','nexus_meta')", (roles,)):
    n += 1
    if ok: act.add((f, r))
    if r in sup or r in (FN[f][0], FN[f][2]): exp.add((f, r))
cmp(f"functions ({n} checks)", exp, act)
n = 0; exp, act = set(), set()
for t, r, ok in q("SELECT t, r, has_type_privilege(r::name, t, 'USAGE') FROM unnest(%s::text[]) t, unnest(%s::text[]) r", (sorted(TY), roles)):
    n += 1
    if ok: act.add((t, r))
    if r in sup or r == TY[t]: exp.add((t, r))
cmp(f"standalone types ({n} checks)", exp, act)
n = 0; act = set()
for a, b, m, ok in q("SELECT a.rolname::text, b.rolname::text, m, pg_has_role(a.oid,b.oid,m) FROM pg_roles a, pg_roles b, unnest(ARRAY['MEMBER','USAGE','SET','MEMBER WITH ADMIN OPTION']) m WHERE NOT a.rolsuper AND a.oid<>b.oid AND (a.rolname ~ '^nexus_' OR b.rolname ~ '^nexus_' OR b.rolsuper)"):
    n += 1
    if ok: act.add((a, b, m))
cmp(f"role reach: MEMBER, USAGE, SET, ADMIN ({n} checks)", {(G, o, m) for o in OWNERS for m in ("MEMBER", "SET")}, act)
bad = q("SELECT r, name FROM unnest(%s::text[]) r, unnest(ARRAY['session_replication_role','log_statement','row_security','session_preload_libraries']) name WHERE name<>'row_security' AND has_parameter_privilege(r::name, name, 'SET')", (NINE + ["public"],))
cmp("SET on superuser-only parameters", [], bad)

print("\n== 7. Ledger against files")
files = {}
for p in sorted((g2db.ROOT/"migrations").glob("*.sql")):
    files[p.stem] = hashlib.sha256(p.read_bytes().decode("utf-8").replace("\r\n", "\n").replace("\r", "\n").encode()).hexdigest()
cmp("rows (id, sha256, applied_by)", {(i, h, G) for i, h in files.items()}, q("SELECT migration_id, encode(checksum,'hex'), applied_by FROM nexus_meta.schema_migrations"))
o = q("SELECT migration_id FROM nexus_meta.schema_migrations ORDER BY applied_at"); print("       applied_at order equals id order:", o == sorted(o))
print("       ledger columns:", q("SELECT a.attname::text, format_type(atttypid,atttypmod), attnotnull, pg_get_expr(adbin,adrelid) FROM pg_attribute a LEFT JOIN pg_attrdef d ON adrelid=attrelid AND adnum=attnum WHERE attrelid='nexus_meta.schema_migrations'::regclass AND attnum>0 ORDER BY attnum"))
print("       ledger constraints:", q("SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conrelid='nexus_meta.schema_migrations'::regclass ORDER BY 1"))
print("\nTOTAL DIFFERENCES:", DIFFS)
c.rollback(); c.close()
