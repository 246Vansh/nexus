-- M020: the nine prototype tables (Task 2 plan s3.3). Runs as nexus_migrator, in one transaction,
-- with search_path = pg_catalog, pg_temp (plan s3.5): every object is schema-qualified.
-- Owned by nexus_migrator. No grants (M050-M070), no RLS, triggers or functions, no ownership
-- transfer, no DO block. Application-supplied UUIDs only: no defaults on id, no sequences.
-- Column order matches spec/privileges.yaml.

-- ---------------------------------------------------------------- global tables

CREATE TABLE nexus.tenants (
  id         uuid        PRIMARY KEY,
  slug       text        NOT NULL,
  name       text        NOT NULL,
  status     text        NOT NULL,
  plan       text        NULL,
  settings   jsonb       NOT NULL DEFAULT '{}'::jsonb,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL,
  CONSTRAINT tenants_slug_key    UNIQUE (slug),
  CONSTRAINT tenants_slug_check  CHECK (slug ~ '^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$'),
  CONSTRAINT tenants_status_check CHECK (status IN ('active', 'suspended', 'pending_deletion'))
);

CREATE TABLE nexus.users (
  id                uuid        PRIMARY KEY,
  email             text        NOT NULL,
  display_name      text        NOT NULL,
  avatar_url        text        NULL,
  status            text        NOT NULL,
  email_verified_at timestamptz NULL,
  last_login_at     timestamptz NULL,
  created_at        timestamptz NOT NULL DEFAULT now(),   -- D7, s3.3.1; no updated_at
  CONSTRAINT users_email_key        UNIQUE (email),
  CONSTRAINT users_email_lower_check CHECK (email = lower(email)),
  CONSTRAINT users_status_check     CHECK (status IN ('active', 'disabled'))
);

CREATE TABLE nexus.user_credentials (
  id                   uuid        PRIMARY KEY,
  user_id              uuid        NOT NULL REFERENCES nexus.users (id),
  kind                 text        NOT NULL,
  secret_hash          text        NULL,
  identity_provider_id uuid        NULL,
  subject              text        NULL,
  created_at           timestamptz NOT NULL DEFAULT now(),
  last_used_at         timestamptz NULL,
  CONSTRAINT user_credentials_kind_check CHECK (kind IN ('password', 'totp', 'webauthn', 'oidc', 'saml')),
  CONSTRAINT user_credentials_idp_subject_key UNIQUE (identity_provider_id, subject)
);
CREATE UNIQUE INDEX user_credentials_one_password ON nexus.user_credentials (user_id) WHERE kind = 'password';

CREATE TABLE nexus.sessions (
  id                  uuid        PRIMARY KEY,
  user_id             uuid        NOT NULL REFERENCES nexus.users (id),
  token_hash          bytea       NOT NULL,
  created_at          timestamptz NOT NULL DEFAULT now(),
  last_seen_at        timestamptz NOT NULL,
  idle_expires_at     timestamptz NOT NULL,
  absolute_expires_at timestamptz NOT NULL,
  auth_methods        text[]      NOT NULL,
  auth_tenant_id      uuid        NULL,
  user_agent          text        NULL,
  ip                  inet        NULL,
  revoked_at          timestamptz NULL,
  CONSTRAINT sessions_token_hash_key UNIQUE (token_hash)
);
CREATE INDEX sessions_user_id_idx ON nexus.sessions (user_id);

CREATE TABLE nexus.auth_tokens (
  id              uuid        PRIMARY KEY,
  user_id         uuid        NOT NULL REFERENCES nexus.users (id),
  purpose         text        NOT NULL,
  outbox_event_id uuid        NOT NULL,                  -- no FK (I-2)
  token_hash      bytea       NULL,
  key_id          text        NOT NULL,
  created_at      timestamptz NOT NULL DEFAULT now(),
  expires_at      timestamptz NOT NULL,
  sent_at         timestamptz NULL,
  consumed_at     timestamptz NULL,
  superseded_at   timestamptz NULL,
  CONSTRAINT auth_tokens_purpose_check CHECK (purpose IN ('email_verification', 'password_reset')),
  CONSTRAINT auth_tokens_outbox_event_id_key UNIQUE (outbox_event_id),
  CONSTRAINT auth_tokens_token_hash_key UNIQUE (token_hash),
  CONSTRAINT auth_tokens_token_hash_len_check CHECK (octet_length(token_hash) = 32)
);

CREATE TABLE nexus.outbox_events (
  id                        uuid        PRIMARY KEY,
  tenant_id                 uuid        NULL,             -- not an FK
  event_type                text        NOT NULL,
  payload                   jsonb       NOT NULL,
  created_at                timestamptz NOT NULL DEFAULT now(),
  dispatched_at             timestamptz NULL,
  attempts                  integer     NOT NULL DEFAULT 0,
  last_error                text        NULL,
  dispatch_generation       bigint      NOT NULL DEFAULT 0,
  mail_lease_generation     bigint      NOT NULL DEFAULT 0,
  mail_lease_until          timestamptz NULL,
  mail_lease_holder         text        NULL,
  mail_send_generations     bigint[]    NOT NULL DEFAULT '{}'::bigint[],
  mail_completed_at         timestamptz NULL,
  mail_outcome              text        NULL,
  mail_provider_message_id  text        NULL,
  mail_completed_generation bigint      NULL,
  CONSTRAINT outbox_events_attempts_check CHECK (attempts >= 0),
  CONSTRAINT outbox_events_mail_outcome_check CHECK (mail_outcome IN ('sent', 'skipped', 'cancelled')),
  -- OQ-30 placeholder (8, not a decision): migrations/000_constants.md
  CONSTRAINT outbox_events_send_generations_check CHECK (cardinality(mail_send_generations) <= 8),
  -- I-4: printable ASCII 0x21-0x7E
  CONSTRAINT outbox_events_provider_message_id_check CHECK (mail_provider_message_id ~ '^[\x21-\x7E]{1,255}$')
);
CREATE INDEX outbox_events_undispatched_idx ON nexus.outbox_events (created_at) WHERE dispatched_at IS NULL;

-- ---------------------------------------------------------------- tenant-owned tables

CREATE TABLE nexus.tenant_memberships (
  id        uuid        PRIMARY KEY,
  tenant_id uuid        NOT NULL REFERENCES nexus.tenants (id),
  user_id   uuid        NOT NULL REFERENCES nexus.users (id),
  role      text        NOT NULL,
  status    text        NOT NULL,
  joined_at timestamptz NOT NULL,
  CONSTRAINT tenant_memberships_role_check   CHECK (role IN ('owner', 'admin', 'member', 'guest')),
  CONSTRAINT tenant_memberships_status_check CHECK (status IN ('active', 'deactivated')),
  CONSTRAINT tenant_memberships_tenant_user_key UNIQUE (tenant_id, user_id),
  CONSTRAINT tenant_memberships_tenant_id_id_key UNIQUE (tenant_id, id)
);

CREATE TABLE nexus.invitations (
  id                    uuid        PRIMARY KEY,
  tenant_id             uuid        NOT NULL REFERENCES nexus.tenants (id),
  email                 text        NOT NULL,
  role                  text        NOT NULL,
  token_hash            bytea       NULL,
  current_send_event_id uuid        NULL,
  token_key_id          text        NULL,
  token_expires_at      timestamptz NULL,
  invited_by_user_id    uuid        NOT NULL REFERENCES nexus.users (id),
  expires_at            timestamptz NOT NULL,
  accepted_at           timestamptz NULL,
  revoked_at            timestamptz NULL,
  CONSTRAINT invitations_role_check CHECK (role IN ('owner', 'admin', 'member', 'guest')),   -- I-5
  CONSTRAINT invitations_token_hash_key UNIQUE (token_hash),
  CONSTRAINT invitations_token_hash_len_check CHECK (octet_length(token_hash) = 32),        -- I-6
  CONSTRAINT invitations_tenant_id_id_key UNIQUE (tenant_id, id)
);
CREATE UNIQUE INDEX invitations_pending_email_key ON nexus.invitations (tenant_id, lower(email))
  WHERE accepted_at IS NULL AND revoked_at IS NULL;

CREATE TABLE nexus.tasks (
  id         uuid        PRIMARY KEY,
  tenant_id  uuid        NOT NULL REFERENCES nexus.tenants (id),
  title      text        NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT tasks_tenant_id_id_key UNIQUE (tenant_id, id)
);
