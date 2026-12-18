-- M070: the invitation lookup (ADR-005 s2.4) and auth_consume_token (s2.8.8.2, Proposed). Runs as
-- nexus_migrator, in one transaction, with search_path = pg_catalog, pg_temp. Same function rules as M060.
-- The lookup's name, argument name and result type are placeholders (open item O-1).

-- ---------------------------------------------------------------- invitation_lookup

CREATE TYPE nexus.invitation_lookup_result AS (
  invitation_id uuid,
  tenant_id     uuid,
  email         text,
  role          text,
  expires_at    timestamptz,
  status        text          -- pending | expired | revoked | accepted
);
REVOKE USAGE ON TYPE nexus.invitation_lookup_result FROM PUBLIC;

-- Exact match on the SHA-256 hash only; token_hash is unique, so there is at most one row.
CREATE FUNCTION nexus.invitation_lookup(p_token_hash bytea)
  RETURNS SETOF nexus.invitation_lookup_result
  LANGUAGE plpgsql VOLATILE SECURITY DEFINER ROWS 1 SET search_path = pg_catalog, pg_temp
AS $fn$
BEGIN
  RETURN QUERY
  SELECT i.id, i.tenant_id, i.email, i.role, i.expires_at,
         CASE WHEN i.accepted_at IS NOT NULL THEN 'accepted'
              WHEN i.revoked_at IS NOT NULL THEN 'revoked'
              WHEN i.expires_at <= clock_timestamp() THEN 'expired'
              ELSE 'pending' END
    FROM nexus.invitations i
   WHERE i.token_hash = p_token_hash;
END
$fn$;

-- ---------------------------------------------------------------- auth_consume_token

-- Runs inside the caller's transaction. Every failure returns NULL.
CREATE FUNCTION nexus.auth_consume_token(p_purpose text, p_token_hash bytea)
  RETURNS uuid
  LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $fn$
DECLARE
  v_id      uuid;
  v_user_id uuid;
BEGIN
  IF p_purpose IS NULL OR p_token_hash IS NULL OR octet_length(p_token_hash) <> 32
     OR p_purpose NOT IN ('email_verification', 'password_reset') THEN
    RETURN NULL;
  END IF;

  -- Lock first: the UPDATEs then never wait, so the expiry check reads the clock after any wait. For a reset,
  -- lock all of the user's reset tokens in id order, so that two of them consumed at once cannot deadlock.
  PERFORM 1 FROM nexus.auth_tokens a
    WHERE a.purpose = p_purpose
      AND a.user_id = (SELECT t.user_id FROM nexus.auth_tokens t
                        WHERE t.token_hash = p_token_hash AND t.purpose = p_purpose)
      AND (p_purpose = 'password_reset' OR a.token_hash = p_token_hash)
    ORDER BY a.id
      FOR UPDATE;

  UPDATE nexus.auth_tokens a
     SET consumed_at = clock_timestamp()
   WHERE a.token_hash = p_token_hash
     AND a.purpose = p_purpose
     AND a.consumed_at IS NULL
     AND a.superseded_at IS NULL
     AND a.expires_at > clock_timestamp()
  RETURNING a.id, a.user_id INTO v_id, v_user_id;

  IF FOUND AND p_purpose = 'password_reset' THEN
    UPDATE nexus.auth_tokens a
       SET superseded_at = clock_timestamp()
     WHERE a.user_id = v_user_id
       AND a.purpose = 'password_reset'
       AND a.id <> v_id
       AND a.consumed_at IS NULL
       AND a.superseded_at IS NULL;
  END IF;
  RETURN v_user_id;
END
$fn$;

-- ---------------------------------------------------------------- privileges and ownership

REVOKE EXECUTE ON FUNCTION nexus.invitation_lookup(bytea), nexus.auth_consume_token(text, bytea) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION nexus.invitation_lookup(bytea), nexus.auth_consume_token(text, bytea) TO nexus_app;

GRANT SELECT (id, tenant_id, email, role, token_hash, expires_at, accepted_at, revoked_at)
  ON nexus.invitations TO nexus_invitation_lookup;
GRANT SELECT (id, user_id, purpose, token_hash, expires_at, consumed_at, superseded_at),
      UPDATE (consumed_at, superseded_at)
  ON nexus.auth_tokens TO nexus_token_consume_owner;

GRANT CREATE ON SCHEMA nexus TO nexus_invitation_lookup;
ALTER TYPE nexus.invitation_lookup_result OWNER TO nexus_invitation_lookup;
ALTER FUNCTION nexus.invitation_lookup(bytea) OWNER TO nexus_invitation_lookup;
REVOKE CREATE ON SCHEMA nexus FROM nexus_invitation_lookup;

GRANT CREATE ON SCHEMA nexus TO nexus_token_consume_owner;
ALTER FUNCTION nexus.auth_consume_token(text, bytea) OWNER TO nexus_token_consume_owner;
REVOKE CREATE ON SCHEMA nexus FROM nexus_token_consume_owner;
