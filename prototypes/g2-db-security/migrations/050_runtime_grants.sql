-- M050: table privileges of nexus_app and nexus_outbox_relay, exactly ADR-005 s2.8.8.4 (spec/privileges.yaml).
-- Runs as nexus_migrator, in one transaction. nexus_mailer gets no table privilege. Every table here that
-- needs a guard has one since M030, and every policy exists since M040.

-- ---------------------------------------------------------------- nexus_app

GRANT SELECT (id, slug, name, status, plan, settings),
      INSERT (id, slug, name, status, settings, created_at, updated_at),
      UPDATE (name, settings, updated_at)
  ON nexus.tenants TO nexus_app;

GRANT SELECT (id, email, display_name, avatar_url, status, email_verified_at, last_login_at),
      INSERT (id, email, display_name, status, created_at),
      UPDATE (display_name, avatar_url, email_verified_at, last_login_at)
  ON nexus.users TO nexus_app;

GRANT SELECT (id, user_id, kind, secret_hash, last_used_at),
      INSERT (id, user_id, kind, secret_hash, created_at),
      UPDATE (secret_hash, last_used_at)
  ON nexus.user_credentials TO nexus_app;

GRANT SELECT (id, user_id, token_hash, created_at, last_seen_at, idle_expires_at, absolute_expires_at,
              auth_methods, auth_tenant_id, user_agent, ip, revoked_at),
      INSERT (id, user_id, token_hash, created_at, last_seen_at, idle_expires_at, absolute_expires_at,
              auth_methods, auth_tenant_id, user_agent, ip),
      UPDATE (last_seen_at, idle_expires_at, revoked_at)
  ON nexus.sessions TO nexus_app;
GRANT DELETE ON nexus.sessions TO nexus_app;

-- s2.8.8.2: no access to token_hash and no UPDATE of consumed_at; auth_consume_token (M070) does both.
GRANT SELECT (id, user_id, purpose, expires_at, consumed_at, superseded_at),
      INSERT (id, user_id, purpose, outbox_event_id, key_id, created_at, expires_at),
      UPDATE (superseded_at)
  ON nexus.auth_tokens TO nexus_app;
GRANT DELETE ON nexus.auth_tokens TO nexus_app;

GRANT INSERT ON nexus.outbox_events TO nexus_app;
GRANT SELECT, INSERT, UPDATE ON nexus.tenant_memberships TO nexus_app;
GRANT SELECT, INSERT, UPDATE ON nexus.invitations TO nexus_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON nexus.tasks TO nexus_app;

-- ---------------------------------------------------------------- nexus_outbox_relay

-- Every column except payload (D5).
GRANT SELECT (id, tenant_id, event_type, created_at, dispatched_at, attempts, last_error, dispatch_generation,
              mail_lease_generation, mail_lease_until, mail_lease_holder, mail_send_generations,
              mail_completed_at, mail_outcome, mail_provider_message_id, mail_completed_generation),
      UPDATE (dispatched_at, dispatch_generation, attempts, last_error)
  ON nexus.outbox_events TO nexus_outbox_relay;
GRANT DELETE ON nexus.outbox_events TO nexus_outbox_relay;
