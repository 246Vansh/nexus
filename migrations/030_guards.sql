-- M030: guard triggers (parent plan s3.3; ADR-005 s2.8.5.5, s2.8.6.2, s2.8.8.1-s2.8.8.3). Runs as
-- nexus_migrator, in one transaction, with search_path = pg_catalog, pg_temp.
-- Guards run with the caller's rights and read only OLD, NEW, TG_OP and current_user. Violations raise
-- P0001 with the message guard:<table>:<rule> and no values. They apply to every role, owners included.
-- In the functions below, unqualified operators and functions resolve in pg_catalog (pinned search_path).
-- OQ-30 placeholders (000_constants.md): delivery window 24 h, token retention 7 d.

CREATE FUNCTION nexus.guard_outbox_events() RETURNS trigger
  LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp
AS $guard$
BEGIN
  IF TG_OP = 'INSERT' THEN
    IF NEW.dispatched_at IS NOT NULL
       OR NEW.dispatch_generation IS DISTINCT FROM 0
       OR NEW.mail_lease_generation IS DISTINCT FROM 0
       OR NEW.mail_lease_until IS NOT NULL
       OR NEW.mail_lease_holder IS NOT NULL
       OR NEW.mail_send_generations IS DISTINCT FROM '{}'::bigint[]
       OR NEW.mail_completed_at IS NOT NULL
       OR NEW.mail_outcome IS NOT NULL
       OR NEW.mail_provider_message_id IS NOT NULL
       OR NEW.mail_completed_generation IS NOT NULL THEN
      RAISE EXCEPTION 'guard:outbox_events:insert_initial_state';
    END IF;
    RETURN NEW;
  END IF;

  IF TG_OP = 'DELETE' THEN
    IF OLD.event_type IN ('email_verification', 'password_reset', 'tenant_invitation')
       AND OLD.mail_completed_at IS NULL
       AND OLD.created_at + interval '24 hours' > clock_timestamp() THEN
      RAISE EXCEPTION 'guard:outbox_events:delete_pending_email';
    END IF;
    RETURN OLD;
  END IF;

  IF NEW.id IS DISTINCT FROM OLD.id
     OR NEW.tenant_id IS DISTINCT FROM OLD.tenant_id
     OR NEW.event_type IS DISTINCT FROM OLD.event_type
     OR NEW.payload IS DISTINCT FROM OLD.payload
     OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
    RAISE EXCEPTION 'guard:outbox_events:identity_immutable';
  END IF;
  IF NEW.dispatch_generation IS DISTINCT FROM OLD.dispatch_generation
     AND NEW.dispatch_generation IS DISTINCT FROM OLD.dispatch_generation + 1 THEN
    RAISE EXCEPTION 'guard:outbox_events:dispatch_generation_step';
  END IF;
  IF OLD.mail_completed_at IS NOT NULL THEN
    IF NEW.mail_completed_at IS DISTINCT FROM OLD.mail_completed_at
       OR NEW.mail_outcome IS DISTINCT FROM OLD.mail_outcome
       OR NEW.mail_provider_message_id IS DISTINCT FROM OLD.mail_provider_message_id
       OR NEW.mail_completed_generation IS DISTINCT FROM OLD.mail_completed_generation THEN
      RAISE EXCEPTION 'guard:outbox_events:completion_write_once';
    END IF;
    IF NEW.mail_lease_generation IS DISTINCT FROM OLD.mail_lease_generation
       OR NEW.mail_lease_until IS DISTINCT FROM OLD.mail_lease_until
       OR NEW.mail_lease_holder IS DISTINCT FROM OLD.mail_lease_holder THEN
      RAISE EXCEPTION 'guard:outbox_events:lease_frozen';
    END IF;
  END IF;
  -- s2.8.5.2: mail_lease_* columns change only as a +1 claim.
  IF (NEW.mail_lease_generation IS DISTINCT FROM OLD.mail_lease_generation
      OR NEW.mail_lease_until IS DISTINCT FROM OLD.mail_lease_until
      OR NEW.mail_lease_holder IS DISTINCT FROM OLD.mail_lease_holder)
     AND NEW.mail_lease_generation IS DISTINCT FROM OLD.mail_lease_generation + 1 THEN
    RAISE EXCEPTION 'guard:outbox_events:lease_generation_step';
  END IF;
  -- Append-only: the old array is a prefix of the new one.
  IF NEW.mail_send_generations IS DISTINCT FROM OLD.mail_send_generations
     AND NEW.mail_send_generations[1:cardinality(OLD.mail_send_generations)]
         IS DISTINCT FROM OLD.mail_send_generations THEN
    RAISE EXCEPTION 'guard:outbox_events:send_generations_append_only';
  END IF;
  RETURN NEW;
END
$guard$;

CREATE FUNCTION nexus.guard_auth_tokens() RETURNS trigger
  LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp
AS $guard$
BEGIN
  IF TG_OP = 'INSERT' THEN
    IF NEW.token_hash IS NOT NULL OR NEW.sent_at IS NOT NULL
       OR NEW.consumed_at IS NOT NULL OR NEW.superseded_at IS NOT NULL THEN
      RAISE EXCEPTION 'guard:auth_tokens:insert_initial_state';
    END IF;
    IF (NEW.expires_at > NEW.created_at) IS NOT TRUE THEN
      RAISE EXCEPTION 'guard:auth_tokens:insert_expiry';
    END IF;
    RETURN NEW;
  END IF;

  IF TG_OP = 'DELETE' THEN
    -- LEAST ignores NULLs: the earliest moment at which the token stopped being usable. 7 days, written in
    -- hours: adding days uses the session's time zone, which the caller can choose so that it runs backwards.
    IF LEAST(OLD.expires_at, OLD.consumed_at, OLD.superseded_at) + interval '168 hours' > clock_timestamp() THEN
      RAISE EXCEPTION 'guard:auth_tokens:delete_retention';
    END IF;
    RETURN OLD;
  END IF;

  IF NEW.id IS DISTINCT FROM OLD.id
     OR NEW.user_id IS DISTINCT FROM OLD.user_id
     OR NEW.purpose IS DISTINCT FROM OLD.purpose
     OR NEW.outbox_event_id IS DISTINCT FROM OLD.outbox_event_id
     OR NEW.key_id IS DISTINCT FROM OLD.key_id
     OR NEW.created_at IS DISTINCT FROM OLD.created_at
     OR NEW.expires_at IS DISTINCT FROM OLD.expires_at THEN
    RAISE EXCEPTION 'guard:auth_tokens:identity_immutable';
  END IF;
  IF OLD.token_hash IS NOT NULL AND NEW.token_hash IS DISTINCT FROM OLD.token_hash THEN
    RAISE EXCEPTION 'guard:auth_tokens:token_hash_write_once';
  END IF;
  IF OLD.sent_at IS NOT NULL AND NEW.sent_at IS DISTINCT FROM OLD.sent_at THEN
    RAISE EXCEPTION 'guard:auth_tokens:sent_at_write_once';
  END IF;
  IF OLD.consumed_at IS NOT NULL AND NEW.consumed_at IS DISTINCT FROM OLD.consumed_at THEN
    RAISE EXCEPTION 'guard:auth_tokens:consumed_at_write_once';
  END IF;
  IF OLD.superseded_at IS NOT NULL AND NEW.superseded_at IS DISTINCT FROM OLD.superseded_at THEN
    RAISE EXCEPTION 'guard:auth_tokens:superseded_at_write_once';
  END IF;
  -- The retention period runs from these times, so a caller must not back-date them (D3). Compared with the
  -- transaction start: now() and clock_timestamp() both pass.
  IF OLD.consumed_at IS NULL AND NEW.consumed_at < transaction_timestamp() THEN
    RAISE EXCEPTION 'guard:auth_tokens:consumed_at_backdated';
  END IF;
  IF OLD.superseded_at IS NULL AND NEW.superseded_at < transaction_timestamp() THEN
    RAISE EXCEPTION 'guard:auth_tokens:superseded_at_backdated';
  END IF;
  RETURN NEW;
END
$guard$;

CREATE FUNCTION nexus.guard_invitations() RETURNS trigger
  LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp
AS $guard$
DECLARE
  mail_owner boolean := current_user IN
    ('nexus_mail_prepare_owner', 'nexus_mail_token_owner', 'nexus_mail_complete_owner');
BEGIN
  IF TG_OP = 'INSERT' THEN
    IF NEW.token_hash IS NOT NULL THEN
      RAISE EXCEPTION 'guard:invitations:insert_initial_state';
    END IF;
    RETURN NEW;
  END IF;

  IF TG_OP = 'DELETE' THEN
    RETURN OLD;  -- granted to no runtime role; a tenant purge is a maintenance operation (s2.8.6.2)
  END IF;

  -- s2.8.5.3: the recipient and the tenant are fixed for every role.
  IF NEW.id IS DISTINCT FROM OLD.id
     OR NEW.tenant_id IS DISTINCT FROM OLD.tenant_id
     OR NEW.email IS DISTINCT FROM OLD.email THEN
    RAISE EXCEPTION 'guard:invitations:identity_immutable';
  END IF;
  IF OLD.token_hash IS NOT NULL AND NEW.token_hash IS NOT NULL
     AND NEW.token_hash IS DISTINCT FROM OLD.token_hash THEN
    RAISE EXCEPTION 'guard:invitations:token_hash_replace';
  END IF;
  IF OLD.token_hash IS NOT NULL AND NEW.token_hash IS NULL AND mail_owner THEN
    RAISE EXCEPTION 'guard:invitations:token_hash_clear';
  END IF;
  IF OLD.token_hash IS NULL AND NEW.token_hash IS NOT NULL AND current_user <> 'nexus_mail_token_owner' THEN
    RAISE EXCEPTION 'guard:invitations:token_hash_set';
  END IF;
  IF NEW.current_send_event_id IS DISTINCT FROM OLD.current_send_event_id
     OR NEW.token_key_id IS DISTINCT FROM OLD.token_key_id
     OR NEW.token_expires_at IS DISTINCT FROM OLD.token_expires_at THEN
    IF mail_owner THEN
      RAISE EXCEPTION 'guard:invitations:send_fields_mail_owner';
    END IF;
    -- "Only together": a new send has a new event ID and all three fields. Its key or expiry may equal
    -- the previous one, so a trigger cannot require all three values to differ.
    IF NEW.current_send_event_id IS NOT DISTINCT FROM OLD.current_send_event_id
       OR num_nonnulls(NEW.current_send_event_id, NEW.token_key_id, NEW.token_expires_at) NOT IN (0, 3) THEN
      RAISE EXCEPTION 'guard:invitations:send_fields_together';
    END IF;
    IF NEW.token_hash IS NOT NULL THEN  -- s2.8.2 e: the previous link ends with the previous send
      RAISE EXCEPTION 'guard:invitations:send_fields_keep_hash';
    END IF;
  END IF;
  -- s2.8.6.4, requirement 3: invalidation is monotonic.
  IF OLD.accepted_at IS NOT NULL AND NEW.accepted_at IS DISTINCT FROM OLD.accepted_at THEN
    RAISE EXCEPTION 'guard:invitations:accepted_at_write_once';
  END IF;
  IF OLD.revoked_at IS NOT NULL AND NEW.revoked_at IS DISTINCT FROM OLD.revoked_at THEN
    RAISE EXCEPTION 'guard:invitations:revoked_at_write_once';
  END IF;
  RETURN NEW;
END
$guard$;

CREATE FUNCTION nexus.guard_users() RETURNS trigger
  LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp
AS $guard$
BEGIN
  IF TG_OP = 'INSERT' THEN
    IF NEW.email_verified_at IS NOT NULL OR NEW.last_login_at IS NOT NULL
       OR NEW.status IS DISTINCT FROM 'active' THEN
      RAISE EXCEPTION 'guard:users:insert_initial_state';
    END IF;
    RETURN NEW;
  END IF;

  IF TG_OP = 'DELETE' THEN
    RETURN OLD;  -- granted to no runtime role (s2.8.8.3)
  END IF;

  IF OLD.email_verified_at IS NOT NULL AND NEW.email_verified_at IS DISTINCT FROM OLD.email_verified_at THEN
    RAISE EXCEPTION 'guard:users:email_verified_at_write_once';
  END IF;
  RETURN NEW;
END
$guard$;

CREATE FUNCTION nexus.guard_tenants() RETURNS trigger
  LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp
AS $guard$
BEGIN
  IF TG_OP = 'INSERT' THEN
    IF NEW.status IS DISTINCT FROM 'active' OR NEW.plan IS NOT NULL THEN
      RAISE EXCEPTION 'guard:tenants:insert_initial_state';
    END IF;
    RETURN NEW;
  END IF;

  IF TG_OP = 'DELETE' THEN
    RETURN OLD;  -- granted to no runtime role (s2.8.8.3)
  END IF;
  RETURN NEW;  -- slug, status and plan are protected by the column grants (s2.8.8.3)
END
$guard$;

CREATE FUNCTION nexus.guard_user_credentials() RETURNS trigger
  LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp
AS $guard$
BEGIN
  IF TG_OP = 'INSERT' THEN
    IF NEW.kind IS DISTINCT FROM 'password' THEN
      RAISE EXCEPTION 'guard:user_credentials:insert_kind';
    END IF;
    RETURN NEW;
  END IF;

  IF TG_OP = 'DELETE' THEN
    RETURN OLD;  -- granted to no runtime role (s2.8.8.3)
  END IF;

  IF NEW.id IS DISTINCT FROM OLD.id
     OR NEW.user_id IS DISTINCT FROM OLD.user_id
     OR NEW.kind IS DISTINCT FROM OLD.kind
     OR NEW.identity_provider_id IS DISTINCT FROM OLD.identity_provider_id
     OR NEW.subject IS DISTINCT FROM OLD.subject THEN
    RAISE EXCEPTION 'guard:user_credentials:identity_immutable';
  END IF;
  RETURN NEW;
END
$guard$;

CREATE FUNCTION nexus.guard_sessions() RETURNS trigger
  LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp
AS $guard$
BEGIN
  IF TG_OP = 'INSERT' THEN
    IF NEW.revoked_at IS NOT NULL THEN
      RAISE EXCEPTION 'guard:sessions:insert_initial_state';
    END IF;
    RETURN NEW;
  END IF;

  IF TG_OP = 'DELETE' THEN
    IF OLD.revoked_at IS NULL
       AND LEAST(OLD.idle_expires_at, OLD.absolute_expires_at) > clock_timestamp() THEN
      RAISE EXCEPTION 'guard:sessions:delete_live';
    END IF;
    RETURN OLD;
  END IF;

  IF NEW.id IS DISTINCT FROM OLD.id
     OR NEW.user_id IS DISTINCT FROM OLD.user_id
     OR NEW.token_hash IS DISTINCT FROM OLD.token_hash
     OR NEW.absolute_expires_at IS DISTINCT FROM OLD.absolute_expires_at
     OR NEW.auth_methods IS DISTINCT FROM OLD.auth_methods
     OR NEW.auth_tenant_id IS DISTINCT FROM OLD.auth_tenant_id THEN
    RAISE EXCEPTION 'guard:sessions:identity_immutable';
  END IF;
  IF OLD.revoked_at IS NOT NULL AND NEW.revoked_at IS DISTINCT FROM OLD.revoked_at THEN
    RAISE EXCEPTION 'guard:sessions:revoked_at_write_once';
  END IF;
  RETURN NEW;
END
$guard$;

-- M010's default privileges already withhold EXECUTE from PUBLIC; stated again per function (s2.8.6.2).
REVOKE EXECUTE ON FUNCTION
  nexus.guard_outbox_events(), nexus.guard_auth_tokens(), nexus.guard_invitations(), nexus.guard_users(),
  nexus.guard_tenants(), nexus.guard_user_credentials(), nexus.guard_sessions()
FROM PUBLIC;

-- zz_ sorts last among BEFORE row triggers, so nothing changes NEW after the check (D2).
-- ENABLE ALWAYS: fires under session_replication_role = replica too (D1).
CREATE TRIGGER zz_guard_outbox_events BEFORE INSERT OR UPDATE OR DELETE ON nexus.outbox_events
  FOR EACH ROW EXECUTE FUNCTION nexus.guard_outbox_events();
ALTER TABLE nexus.outbox_events ENABLE ALWAYS TRIGGER zz_guard_outbox_events;

CREATE TRIGGER zz_guard_auth_tokens BEFORE INSERT OR UPDATE OR DELETE ON nexus.auth_tokens
  FOR EACH ROW EXECUTE FUNCTION nexus.guard_auth_tokens();
ALTER TABLE nexus.auth_tokens ENABLE ALWAYS TRIGGER zz_guard_auth_tokens;

CREATE TRIGGER zz_guard_invitations BEFORE INSERT OR UPDATE OR DELETE ON nexus.invitations
  FOR EACH ROW EXECUTE FUNCTION nexus.guard_invitations();
ALTER TABLE nexus.invitations ENABLE ALWAYS TRIGGER zz_guard_invitations;

CREATE TRIGGER zz_guard_users BEFORE INSERT OR UPDATE OR DELETE ON nexus.users
  FOR EACH ROW EXECUTE FUNCTION nexus.guard_users();
ALTER TABLE nexus.users ENABLE ALWAYS TRIGGER zz_guard_users;

CREATE TRIGGER zz_guard_tenants BEFORE INSERT OR UPDATE OR DELETE ON nexus.tenants
  FOR EACH ROW EXECUTE FUNCTION nexus.guard_tenants();
ALTER TABLE nexus.tenants ENABLE ALWAYS TRIGGER zz_guard_tenants;

CREATE TRIGGER zz_guard_user_credentials BEFORE INSERT OR UPDATE OR DELETE ON nexus.user_credentials
  FOR EACH ROW EXECUTE FUNCTION nexus.guard_user_credentials();
ALTER TABLE nexus.user_credentials ENABLE ALWAYS TRIGGER zz_guard_user_credentials;

CREATE TRIGGER zz_guard_sessions BEFORE INSERT OR UPDATE OR DELETE ON nexus.sessions
  FOR EACH ROW EXECUTE FUNCTION nexus.guard_sessions();
ALTER TABLE nexus.sessions ENABLE ALWAYS TRIGGER zz_guard_sessions;
