-- M080: read-only assertions (parent plan s2). Fails, and so rolls back, if a guard trigger is not ENABLE
-- ALWAYS or not last, if row-level security is not enabled and forced, or if the SECURITY DEFINER functions, with
-- their owners, settings and EXECUTE grantees, are not the reviewed allow-list.

DO $verify$
BEGIN
  IF (SELECT count(*)
        FROM (VALUES ('outbox_events'), ('auth_tokens'), ('invitations'), ('users'), ('tenants'),
                     ('user_credentials'), ('sessions')) g (tab)
        JOIN pg_class c ON c.relname = g.tab AND c.relnamespace = 'nexus'::regnamespace
        JOIN pg_trigger t ON t.tgrelid = c.oid AND t.tgname = 'zz_guard_' || g.tab
       WHERE t.tgenabled = 'A' AND t.tgtype = 31 AND t.tgqual IS NULL AND t.tgattr = ''::int2vector AND NOT t.tgisinternal
         AND t.tgfoid = to_regprocedure('nexus.guard_' || g.tab || '()')) <> 7 THEN
    RAISE EXCEPTION 'verify: a guard trigger is missing, altered or not ENABLE ALWAYS';
  END IF;

  IF EXISTS (
    SELECT 1 FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid
     WHERE c.relnamespace = 'nexus'::regnamespace AND NOT t.tgisinternal
       AND t.tgname > 'zz_guard_' || c.relname) THEN
    RAISE EXCEPTION 'verify: a trigger sorts after a guard trigger';
  END IF;

  IF (SELECT count(*) FROM pg_class c
       WHERE c.relnamespace = 'nexus'::regnamespace AND c.relrowsecurity AND c.relforcerowsecurity
         AND c.relname IN ('outbox_events', 'tenant_memberships', 'invitations', 'tasks')) <> 4 THEN
    RAISE EXCEPTION 'verify: row-level security is not enabled and forced';
  END IF;

  IF (SELECT array_agg(concat_ws(' ', p.oid::regprocedure, pg_get_userbyid(p.proowner), p.proconfig,
                (SELECT string_agg(coalesce(r.rolname, 'PUBLIC'), ',' ORDER BY r.rolname)
                   FROM aclexplode(coalesce(p.proacl, acldefault('f', p.proowner))) a
                   LEFT JOIN pg_roles r ON r.oid = a.grantee
                  WHERE a.grantee <> p.proowner)) ORDER BY p.proname)
        FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
       WHERE p.prosecdef AND n.nspname NOT IN ('pg_catalog', 'information_schema'))
     IS DISTINCT FROM ARRAY[
       'nexus.auth_consume_token(text,bytea) nexus_token_consume_owner {"search_path=pg_catalog, pg_temp"} nexus_app',
       'nexus.invitation_lookup(bytea) nexus_invitation_lookup {"search_path=pg_catalog, pg_temp"} nexus_app',
       'nexus.mail_mark_sent(uuid,bigint,text) nexus_mail_complete_owner {"search_path=pg_catalog, pg_temp"} nexus_mailer',
       'nexus.mail_prepare(uuid,bigint,text) nexus_mail_prepare_owner {"search_path=pg_catalog, pg_temp"} nexus_mailer',
       'nexus.mail_record_token(uuid,bigint,bytea,text) nexus_mail_token_owner {"search_path=pg_catalog, pg_temp"} nexus_mailer'] THEN
    RAISE EXCEPTION 'verify: SECURITY DEFINER functions differ from the allow-list';
  END IF;
END
$verify$;
