-- M060: the three mail functions (parent plan s3.2; ADR-005 s2.8.3-s2.8.5, s2.8.8.1). Runs as nexus_migrator,
-- in one transaction, with search_path = pg_catalog, pg_temp.
-- Each function: SECURITY DEFINER with its own owner, pinned search_path, schema-qualified tables, no dynamic
-- SQL, no call to a user-defined function. Its first data statement locks or conditionally updates the event
-- row, and every lease decision uses that locked row (s2.8.6.4). If an UPDATE waits for a row lock whose
-- holder then changes nothing, its WHERE clause is not evaluated again: where time matters after such a wait,
-- the row is locked by a statement of its own and the clock is read by the next one. A locking SELECT is not
-- enough: its output is computed before the wait. mail_prepare's claim is the exception. Its time conditions
-- may be as old as its lock wait (at most lock_timeout), which can only shorten the lease it grants or accept
-- an event at the very end of its delivery window.
-- Call form: SELECT * FROM nexus.<fn>(...). (f(...)).* would run a function once per output column.
-- OQ-30 placeholders (000_constants.md): lease 30 s, delivery window 24 h, at most 8 send generations.

CREATE TYPE nexus.mail_prepare_result AS (
  status                  text,              -- prepared | skip | busy; the other fields only with prepared
  lease_generation        bigint,
  lease_seconds_remaining double precision,
  purpose                 text,
  recipient_email         text,
  recipient_display_name  text,
  tenant_id               uuid,
  user_id                 uuid,
  subject_id              uuid,
  key_id                  text,
  expires_at              timestamptz,
  tenant_name             text,
  inviter_display_name    text,
  invited_role            text
);
REVOKE USAGE ON TYPE nexus.mail_prepare_result FROM PUBLIC;

-- ---------------------------------------------------------------- mail_prepare

CREATE FUNCTION nexus.mail_prepare(p_event_id uuid, p_dispatch_generation bigint, p_worker_id text)
  RETURNS nexus.mail_prepare_result
  LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $fn$
DECLARE
  r             nexus.mail_prepare_result;
  v_lease_until timestamptz;
  v_valid       boolean;
BEGIN
  r.status := 'skip';
  IF p_event_id IS NULL OR p_dispatch_generation IS NULL OR p_worker_id IS NULL THEN
    RETURN r;
  END IF;

  -- The authorization predicate and the claim in one statement (s2.8.4.3).
  UPDATE nexus.outbox_events e
     SET mail_lease_generation = e.mail_lease_generation + 1,
         mail_lease_until      = clock_timestamp() + interval '30 seconds',
         mail_lease_holder     = p_worker_id
   WHERE e.id = p_event_id
     AND e.event_type IN ('email_verification', 'password_reset', 'tenant_invitation')
     AND e.dispatched_at IS NOT NULL
     AND e.dispatch_generation = p_dispatch_generation
     AND e.mail_completed_at IS NULL
     AND e.created_at > clock_timestamp() - interval '24 hours'
     AND (e.mail_lease_until IS NULL OR e.mail_lease_until <= clock_timestamp())
  RETURNING e.mail_lease_generation, e.mail_lease_until, e.event_type
       INTO r.lease_generation, v_lease_until, r.purpose;

  IF NOT FOUND THEN
    -- busy only for a caller that names the current dispatch of an event someone else holds.
    IF EXISTS (
      SELECT 1 FROM nexus.outbox_events e
       WHERE e.id = p_event_id
         AND e.event_type IN ('email_verification', 'password_reset', 'tenant_invitation')
         AND e.dispatched_at IS NOT NULL
         AND e.dispatch_generation = p_dispatch_generation
         AND e.mail_completed_at IS NULL
         AND e.created_at > clock_timestamp() - interval '24 hours'
         AND e.mail_lease_until > clock_timestamp()
    ) THEN
      r.status := 'busy';
    END IF;
    RETURN r;
  END IF;

  -- The linked record, found by the event only. The recipient comes from it, never from the event.
  IF r.purpose = 'tenant_invitation' THEN
    -- user_id stays NULL: it is an input of the token derivation and must not change between retries, but
    -- the invitee may register in between.
    SELECT i.id, i.tenant_id, i.email, i.role, i.token_key_id, i.token_expires_at, t.name, u.display_name,
           i.accepted_at IS NULL AND i.revoked_at IS NULL
             AND i.expires_at > clock_timestamp() AND i.token_expires_at > clock_timestamp()
      INTO r.subject_id, r.tenant_id, r.recipient_email, r.invited_role, r.key_id, r.expires_at,
           r.tenant_name, r.inviter_display_name, v_valid
      FROM nexus.invitations i
      JOIN nexus.tenants t ON t.id = i.tenant_id
      JOIN nexus.users u ON u.id = i.invited_by_user_id
     WHERE i.current_send_event_id = p_event_id;
  ELSE
    SELECT a.id, a.user_id, u.email, u.display_name, a.key_id, a.expires_at,
           a.purpose = r.purpose AND a.consumed_at IS NULL AND a.superseded_at IS NULL
             AND a.expires_at > clock_timestamp()
      INTO r.subject_id, r.user_id, r.recipient_email, r.recipient_display_name, r.key_id, r.expires_at, v_valid
      FROM nexus.auth_tokens a
      JOIN nexus.users u ON u.id = a.user_id
     WHERE a.outbox_event_id = p_event_id;
  END IF;

  IF v_valid IS NOT TRUE THEN
    -- Consumed, superseded, expired, revoked, accepted, resent (no longer linked) or never linked: close it.
    UPDATE nexus.outbox_events e
       SET mail_completed_at = clock_timestamp(), mail_outcome = 'skipped',
           mail_completed_generation = r.lease_generation
     WHERE e.id = p_event_id;
    r := NULL;
    r.status := 'skip';
    RETURN r;
  END IF;

  r.status := 'prepared';
  r.lease_seconds_remaining := extract(epoch FROM v_lease_until - clock_timestamp());
  RETURN r;
END
$fn$;

-- ---------------------------------------------------------------- mail_record_token

CREATE FUNCTION nexus.mail_record_token(p_event_id uuid, p_lease_generation bigint, p_token_hash bytea, p_key_id text)
  RETURNS text
  LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $fn$
DECLARE
  v_purpose     text;
  v_lease_until timestamptz;
  v_sends       bigint[];
  v_stored      bytea;
  v_key_id      text;
  v_valid       boolean;
BEGIN
  IF p_event_id IS NULL OR p_lease_generation IS NULL OR p_token_hash IS NULL OR p_key_id IS NULL THEN
    RETURN 'stale';
  END IF;

  -- Fencing: only the current, live lease of an incomplete event. The row lock is held to the end.
  SELECT e.event_type, e.mail_lease_until, e.mail_send_generations
    INTO v_purpose, v_lease_until, v_sends
    FROM nexus.outbox_events e
   WHERE e.id = p_event_id
     AND e.event_type IN ('email_verification', 'password_reset', 'tenant_invitation')
     AND e.mail_lease_generation = p_lease_generation
     AND e.mail_lease_until > clock_timestamp()
     AND e.mail_completed_at IS NULL
     FOR UPDATE;
  IF NOT FOUND THEN
    RETURN 'stale';
  END IF;
  IF octet_length(p_token_hash) <> 32 THEN
    RETURN 'mismatch';
  END IF;
  IF p_lease_generation <> ALL (v_sends) AND cardinality(v_sends) >= 8 THEN
    RETURN 'skip';  -- attempt limit reached: nothing is stored and nothing may be sent
  END IF;

  -- Lock the record, then read its current version and the clock (see the file header).
  IF v_purpose = 'tenant_invitation' THEN
    PERFORM 1 FROM nexus.invitations i WHERE i.current_send_event_id = p_event_id FOR UPDATE;
    SELECT i.token_hash, i.token_key_id,
           i.accepted_at IS NULL AND i.revoked_at IS NULL
             AND i.expires_at > clock_timestamp() AND i.token_expires_at > clock_timestamp()
      INTO v_stored, v_key_id, v_valid
      FROM nexus.invitations i
     WHERE i.current_send_event_id = p_event_id;
  ELSE
    PERFORM 1 FROM nexus.auth_tokens a WHERE a.outbox_event_id = p_event_id FOR UPDATE;
    SELECT a.token_hash, a.key_id,
           a.purpose = v_purpose AND a.consumed_at IS NULL AND a.superseded_at IS NULL
             AND a.expires_at > clock_timestamp()
      INTO v_stored, v_key_id, v_valid
      FROM nexus.auth_tokens a
     WHERE a.outbox_event_id = p_event_id;
  END IF;
  IF v_lease_until <= clock_timestamp() THEN
    RETURN 'stale';  -- the lease ran out while waiting for the record
  ELSIF v_valid IS NOT TRUE THEN
    RETURN 'skip';  -- no linked record, or it is no longer valid
  ELSIF v_key_id IS DISTINCT FROM p_key_id
     OR (v_stored IS NOT NULL AND v_stored IS DISTINCT FROM p_token_hash) THEN
    RETURN 'mismatch';
  END IF;

  IF v_stored IS NULL THEN
    IF v_purpose = 'tenant_invitation' THEN
      UPDATE nexus.invitations i SET token_hash = p_token_hash
       WHERE i.current_send_event_id = p_event_id AND i.token_hash IS NULL;
    ELSE
      UPDATE nexus.auth_tokens a SET token_hash = p_token_hash
       WHERE a.outbox_event_id = p_event_id AND a.token_hash IS NULL;
    END IF;
  END IF;

  IF p_lease_generation <> ALL (v_sends) THEN
    UPDATE nexus.outbox_events e
       SET mail_send_generations = array_append(e.mail_send_generations, p_lease_generation)
     WHERE e.id = p_event_id;
  END IF;
  RETURN 'send';
END
$fn$;

-- ---------------------------------------------------------------- mail_mark_sent

CREATE FUNCTION nexus.mail_mark_sent(p_event_id uuid, p_lease_generation bigint, p_provider_message_id text)
  RETURNS text
  LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $fn$
DECLARE
  v_outcome text;
  v_message text;
BEGIN
  IF p_event_id IS NULL OR p_lease_generation IS NULL OR p_provider_message_id IS NULL
     OR p_provider_message_id !~ '^[\x21-\x7E]{1,255}$' THEN
    RETURN 'rejected';
  END IF;

  -- Only a generation that received send may report; the lease need not be live (s2.8.5.2).
  UPDATE nexus.outbox_events e
     SET mail_completed_at = clock_timestamp(), mail_outcome = 'sent',
         mail_provider_message_id = p_provider_message_id, mail_completed_generation = p_lease_generation
   WHERE e.id = p_event_id
     AND e.event_type IN ('email_verification', 'password_reset', 'tenant_invitation')
     AND e.mail_completed_at IS NULL
     AND p_lease_generation = ANY (e.mail_send_generations);
  IF FOUND THEN
    UPDATE nexus.auth_tokens a
       SET sent_at = clock_timestamp()
     WHERE a.outbox_event_id = p_event_id AND a.sent_at IS NULL;
    RETURN 'recorded';
  END IF;

  SELECT e.mail_outcome, e.mail_provider_message_id
    INTO v_outcome, v_message
    FROM nexus.outbox_events e
   WHERE e.id = p_event_id
     AND e.event_type IN ('email_verification', 'password_reset', 'tenant_invitation')
     AND e.mail_completed_at IS NOT NULL
     AND p_lease_generation = ANY (e.mail_send_generations);
  IF NOT FOUND THEN
    RETURN 'rejected';
  ELSIF v_outcome = 'sent' AND v_message = p_provider_message_id THEN
    RETURN 'already_recorded';
  END IF;
  RETURN 'already_recorded_other';
END
$fn$;

-- ---------------------------------------------------------------- privileges and ownership

REVOKE EXECUTE ON FUNCTION nexus.mail_prepare(uuid, bigint, text),
  nexus.mail_record_token(uuid, bigint, bytea, text), nexus.mail_mark_sent(uuid, bigint, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION nexus.mail_prepare(uuid, bigint, text),
  nexus.mail_record_token(uuid, bigint, bytea, text), nexus.mail_mark_sent(uuid, bigint, text) TO nexus_mailer;

-- Column lists: ADR-005 s2.8.8.1.
GRANT SELECT (id, event_type, created_at, dispatched_at, dispatch_generation, mail_lease_generation,
              mail_lease_until, mail_completed_at),
      UPDATE (mail_lease_generation, mail_lease_until, mail_lease_holder, mail_completed_at, mail_outcome,
              mail_completed_generation)
  ON nexus.outbox_events TO nexus_mail_prepare_owner;
GRANT SELECT (id, user_id, purpose, outbox_event_id, key_id, expires_at, consumed_at, superseded_at)
  ON nexus.auth_tokens TO nexus_mail_prepare_owner;
GRANT SELECT (id, tenant_id, email, role, invited_by_user_id, current_send_event_id, token_key_id,
              token_expires_at, expires_at, accepted_at, revoked_at)
  ON nexus.invitations TO nexus_mail_prepare_owner;
GRANT SELECT (id, email, display_name) ON nexus.users TO nexus_mail_prepare_owner;
GRANT SELECT (id, name) ON nexus.tenants TO nexus_mail_prepare_owner;

GRANT SELECT (id, event_type, mail_lease_generation, mail_lease_until, mail_completed_at, mail_send_generations),
      UPDATE (mail_send_generations)
  ON nexus.outbox_events TO nexus_mail_token_owner;
GRANT SELECT (id, purpose, outbox_event_id, token_hash, key_id, expires_at, consumed_at, superseded_at),
      UPDATE (token_hash)
  ON nexus.auth_tokens TO nexus_mail_token_owner;
GRANT SELECT (id, current_send_event_id, token_hash, token_key_id, token_expires_at, expires_at, accepted_at,
              revoked_at),
      UPDATE (token_hash)
  ON nexus.invitations TO nexus_mail_token_owner;

GRANT SELECT (id, event_type, mail_send_generations, mail_completed_at, mail_outcome, mail_provider_message_id),
      UPDATE (mail_completed_at, mail_outcome, mail_provider_message_id, mail_completed_generation)
  ON nexus.outbox_events TO nexus_mail_complete_owner;
GRANT SELECT (outbox_event_id, sent_at), UPDATE (sent_at) ON nexus.auth_tokens TO nexus_mail_complete_owner;

-- Ownership transfers: the temporary CREATE brackets of Task 2 plan s3.5.2.
GRANT CREATE ON SCHEMA nexus TO nexus_mail_prepare_owner;
ALTER TYPE nexus.mail_prepare_result OWNER TO nexus_mail_prepare_owner;
ALTER FUNCTION nexus.mail_prepare(uuid, bigint, text) OWNER TO nexus_mail_prepare_owner;
REVOKE CREATE ON SCHEMA nexus FROM nexus_mail_prepare_owner;

GRANT CREATE ON SCHEMA nexus TO nexus_mail_token_owner;
ALTER FUNCTION nexus.mail_record_token(uuid, bigint, bytea, text) OWNER TO nexus_mail_token_owner;
REVOKE CREATE ON SCHEMA nexus FROM nexus_mail_token_owner;

GRANT CREATE ON SCHEMA nexus TO nexus_mail_complete_owner;
ALTER FUNCTION nexus.mail_mark_sent(uuid, bigint, text) OWNER TO nexus_mail_complete_owner;
REVOKE CREATE ON SCHEMA nexus FROM nexus_mail_complete_owner;
