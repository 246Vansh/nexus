-- @@ postgres
-- B0 (cluster admin). Segments are split by apply.py. Database owner stays postgres so that
-- nexus_migrator cannot gain CREATE on schema public through pg_database_owner.
CREATE DATABASE nexus_g2;
-- @@ postgres
-- Runtime roles must not reach other databases (ADR-005 s2.8.8.4: unlisted privileges are not granted).
REVOKE CONNECT, TEMPORARY ON DATABASE postgres FROM PUBLIC;
REVOKE CONNECT, TEMPORARY ON DATABASE template1 FROM PUBLIC;
REVOKE CONNECT, TEMPORARY ON DATABASE template0 FROM PUBLIC;  -- C-2 (ruling R14); datallowconn is false, the ACL is still tightened

-- Login roles. No passwords here: apply.py sets SCRAM verifiers afterwards.
CREATE ROLE nexus_app           LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION;
CREATE ROLE nexus_outbox_relay  LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION;
CREATE ROLE nexus_mailer        LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION;
CREATE ROLE nexus_migrator      LOGIN INHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION;

-- Owner roles: NOLOGIN, NOINHERIT, no privileged attributes, no CONNECT.
CREATE ROLE nexus_invitation_lookup    NOLOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION;
CREATE ROLE nexus_mail_prepare_owner   NOLOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION;
CREATE ROLE nexus_mail_token_owner     NOLOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION;
CREATE ROLE nexus_mail_complete_owner  NOLOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION;
CREATE ROLE nexus_token_consume_owner  NOLOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION;

GRANT nexus_invitation_lookup   TO nexus_migrator WITH INHERIT FALSE, SET TRUE, ADMIN FALSE;
GRANT nexus_mail_prepare_owner  TO nexus_migrator WITH INHERIT FALSE, SET TRUE, ADMIN FALSE;
GRANT nexus_mail_token_owner    TO nexus_migrator WITH INHERIT FALSE, SET TRUE, ADMIN FALSE;
GRANT nexus_mail_complete_owner TO nexus_migrator WITH INHERIT FALSE, SET TRUE, ADMIN FALSE;
GRANT nexus_token_consume_owner TO nexus_migrator WITH INHERIT FALSE, SET TRUE, ADMIN FALSE;

-- Database privileges: CONNECT for the four login roles only; nobody gets TEMPORARY or CREATE.
REVOKE ALL ON DATABASE nexus_g2 FROM PUBLIC;
GRANT CONNECT ON DATABASE nexus_g2 TO nexus_app, nexus_outbox_relay, nexus_mailer, nexus_migrator;
ALTER DATABASE nexus_g2 SET idle_in_transaction_session_timeout = '30s';

-- Role-level settings, scoped to nexus_g2 (C-3, ruling R14): no unscoped (all-database) form.
ALTER ROLE nexus_app          IN DATABASE nexus_g2 SET default_transaction_isolation = 'read committed';
ALTER ROLE nexus_app          IN DATABASE nexus_g2 SET search_path = nexus;
ALTER ROLE nexus_outbox_relay IN DATABASE nexus_g2 SET default_transaction_isolation = 'read committed';
ALTER ROLE nexus_outbox_relay IN DATABASE nexus_g2 SET search_path = nexus;
ALTER ROLE nexus_outbox_relay IN DATABASE nexus_g2 SET lock_timeout = '2s';
ALTER ROLE nexus_outbox_relay IN DATABASE nexus_g2 SET statement_timeout = '10s';
ALTER ROLE nexus_mailer       IN DATABASE nexus_g2 SET default_transaction_isolation = 'read committed';
ALTER ROLE nexus_mailer       IN DATABASE nexus_g2 SET search_path = nexus;
ALTER ROLE nexus_mailer       IN DATABASE nexus_g2 SET lock_timeout = '2s';
ALTER ROLE nexus_mailer       IN DATABASE nexus_g2 SET statement_timeout = '10s';
ALTER ROLE nexus_migrator     IN DATABASE nexus_g2 SET default_transaction_isolation = 'read committed';
ALTER ROLE nexus_migrator     IN DATABASE nexus_g2 SET search_path = nexus;
-- @@ nexus_g2
-- No role gets anything on schema public.
REVOKE ALL ON SCHEMA public FROM PUBLIC;

-- Task 2 (C-1, ruling R1; D-X1): the application schema and the tooling schema that holds the
-- migration ledger, both owned by nexus_migrator. The migrator has no database CREATE, so the
-- cluster admin creates them here. M010 revokes PUBLIC on both and grants USAGE on nexus only.
CREATE SCHEMA nexus      AUTHORIZATION nexus_migrator;
CREATE SCHEMA nexus_meta AUTHORIZATION nexus_migrator;
-- Ledger created AS the migrator, so it is owned by it from birth (no ALTER OWNER step).
-- No grants on nexus_meta or the ledger, ever (X1-a, X1-b, X1-f). No sequence or identity column.
SET ROLE nexus_migrator;
CREATE TABLE nexus_meta.schema_migrations (
  migration_id text        PRIMARY KEY CHECK (migration_id ~ '^[0-9]{3}_[a-z0-9_]+$'),
  checksum     bytea       NOT NULL    CHECK (octet_length(checksum) = 32),
  applied_at   timestamptz NOT NULL    DEFAULT clock_timestamp(),
  applied_by   text        NOT NULL    DEFAULT current_user
);
RESET ROLE;
