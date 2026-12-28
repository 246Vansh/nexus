-- Cluster bootstrap: roles, memberships, database access, timeouts and schemas (ADR-005 §2.1, §2.6,
-- §2.8.8.4). cluster.py runs this file as the cluster administrator, connected to the application
-- database, in one transaction, and only if no Nexus role or schema exists. It sets the passwords
-- in the same transaction and compares the result with the specification before it commits.
--
-- Not here, because later migrations do it: tables, functions, row-level security, default
-- privileges, and USAGE on the application schema.

-- Login roles.
CREATE ROLE nexus_app          LOGIN INHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION;
CREATE ROLE nexus_outbox_relay LOGIN INHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION;
CREATE ROLE nexus_mailer       LOGIN INHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION;
CREATE ROLE nexus_migrator     LOGIN INHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION;

-- Function owners: each will own one SECURITY DEFINER function.
CREATE ROLE nexus_invitation_lookup     NOLOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION;
CREATE ROLE nexus_mail_prepare_owner    NOLOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION;
CREATE ROLE nexus_mail_token_owner      NOLOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION;
CREATE ROLE nexus_mail_complete_owner   NOLOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION;
CREATE ROLE nexus_token_consume_owner   NOLOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION;
CREATE ROLE nexus_outbox_complete_owner NOLOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION;
CREATE ROLE nexus_outbox_fail_owner     NOLOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION;
CREATE ROLE nexus_mail_fail_owner       NOLOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION;
CREATE ROLE nexus_security_event_owner  NOLOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION;

-- The migrator can give a function to its owner role, but does not inherit that role's privileges.
GRANT
    nexus_invitation_lookup,
    nexus_mail_prepare_owner,
    nexus_mail_token_owner,
    nexus_mail_complete_owner,
    nexus_token_consume_owner,
    nexus_outbox_complete_owner,
    nexus_outbox_fail_owner,
    nexus_mail_fail_owner,
    nexus_security_event_owner
TO nexus_migrator WITH INHERIT FALSE, SET TRUE, ADMIN FALSE;

-- The login roles reach the application database and no other.
REVOKE ALL ON DATABASE nexus FROM PUBLIC;
REVOKE CONNECT, TEMPORARY ON DATABASE postgres, template1, template0 FROM PUBLIC;
GRANT CONNECT ON DATABASE nexus TO nexus_app, nexus_outbox_relay, nexus_mailer, nexus_migrator;

-- nexus_migrator has no timeouts here: each migration transaction sets its own lock_timeout (§2.6).
-- The cluster sets idle_in_transaction_session_timeout (compose.yaml).
ALTER ROLE nexus_app          IN DATABASE nexus SET statement_timeout = '5s';
ALTER ROLE nexus_app          IN DATABASE nexus SET lock_timeout = '3s';
ALTER ROLE nexus_outbox_relay IN DATABASE nexus SET statement_timeout = '30s';
ALTER ROLE nexus_outbox_relay IN DATABASE nexus SET lock_timeout = '5s';
ALTER ROLE nexus_mailer       IN DATABASE nexus SET statement_timeout = '30s';
ALTER ROLE nexus_mailer       IN DATABASE nexus SET lock_timeout = '5s';

-- PostgreSQL's default since version 15, stated for clarity. USAGE stays as it is.
REVOKE CREATE ON SCHEMA public FROM PUBLIC;

-- The application schema, and the schema of Alembic's version table.
CREATE SCHEMA nexus      AUTHORIZATION nexus_migrator;
CREATE SCHEMA nexus_meta AUTHORIZATION nexus_migrator;
