-- M040: row-level security (parent plan s2; ADR-005 s2.3, s2.4, s2.8.1, s2.8.8.1). Runs as nexus_migrator,
-- in one transaction, with search_path = pg_catalog, pg_temp.
-- No policy on auth_tokens, users, tenants, user_credentials or sessions: column grants govern those (s2.8.8.1).
-- NULLIF turns "never set" (NULL) and "set by an earlier transaction" ('') into NULL, so a missing context
-- matches no row (s2.3). FORCE applies the policies to the owner too.

ALTER TABLE nexus.tenant_memberships ENABLE ROW LEVEL SECURITY, FORCE ROW LEVEL SECURITY;
ALTER TABLE nexus.invitations        ENABLE ROW LEVEL SECURITY, FORCE ROW LEVEL SECURITY;
ALTER TABLE nexus.tasks              ENABLE ROW LEVEL SECURITY, FORCE ROW LEVEL SECURITY;
ALTER TABLE nexus.outbox_events      ENABLE ROW LEVEL SECURITY, FORCE ROW LEVEL SECURITY;

-- ---------------------------------------------------------------- tenant-owned tables

-- For every role (no TO clause): data migrations run tenant by tenant as nexus_migrator (s2.1.1).
CREATE POLICY tenant_isolation ON nexus.tenant_memberships
  USING      (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
  WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
CREATE POLICY tenant_isolation ON nexus.invitations
  USING      (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
  WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
CREATE POLICY tenant_isolation ON nexus.tasks
  USING      (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
  WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);

-- myTenants: a user reads their own memberships in every tenant, without a tenant context.
CREATE POLICY member_self_read ON nexus.tenant_memberships
  FOR SELECT TO nexus_app
  USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);

CREATE POLICY invitation_lookup ON nexus.invitations
  FOR SELECT TO nexus_invitation_lookup
  USING (true);
CREATE POLICY mail_owner_read ON nexus.invitations
  FOR SELECT TO nexus_mail_prepare_owner, nexus_mail_token_owner
  USING (current_send_event_id IS NOT NULL);
CREATE POLICY mail_token_update ON nexus.invitations
  FOR UPDATE TO nexus_mail_token_owner
  USING      (current_send_event_id IS NOT NULL)
  WITH CHECK (current_send_event_id IS NOT NULL);

-- ---------------------------------------------------------------- outbox_events

-- Insert only, for the current tenant context (or no tenant without one), in the initial state (I2).
CREATE POLICY app_insert ON nexus.outbox_events
  FOR INSERT TO nexus_app
  WITH CHECK (
    tenant_id IS NOT DISTINCT FROM NULLIF(current_setting('app.tenant_id', true), '')::uuid
    AND dispatched_at IS NULL
    AND dispatch_generation = 0
    AND mail_lease_generation = 0
    AND mail_lease_until IS NULL
    AND mail_completed_at IS NULL
  );
CREATE POLICY relay_all ON nexus.outbox_events
  FOR ALL TO nexus_outbox_relay
  USING (true);
CREATE POLICY mail_owner_read ON nexus.outbox_events
  FOR SELECT TO nexus_mail_prepare_owner, nexus_mail_token_owner, nexus_mail_complete_owner
  USING (event_type IN ('email_verification', 'password_reset', 'tenant_invitation'));
CREATE POLICY mail_owner_update ON nexus.outbox_events
  FOR UPDATE TO nexus_mail_prepare_owner, nexus_mail_token_owner, nexus_mail_complete_owner
  USING      (event_type IN ('email_verification', 'password_reset', 'tenant_invitation'))
  WITH CHECK (event_type IN ('email_verification', 'password_reset', 'tenant_invitation'));
