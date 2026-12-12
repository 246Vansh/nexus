-- @@ postgres
-- B0 (cluster admin). Segments are split by apply.py. Database owner stays postgres so that
-- nexus_migrator cannot gain CREATE on schema public through pg_database_owner.
CREATE DATABASE nexus_g2;
-- @@ postgres
-- Runtime roles must not reach other databases (ADR-005 s2.8.8.4: unlisted privileges are not granted).
REVOKE CONNECT, TEMPORARY ON DATABASE postgres FROM PUBLIC;
REVOKE CONNECT, TEMPORARY ON DATABASE template1 FROM PUBLIC;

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

-- Role-level settings. Schema nexus is created in Task 2, not here.
ALTER ROLE nexus_app          SET default_transaction_isolation = 'read committed';
ALTER ROLE nexus_app          SET search_path = nexus;
ALTER ROLE nexus_outbox_relay SET default_transaction_isolation = 'read committed';
ALTER ROLE nexus_outbox_relay SET search_path = nexus;
ALTER ROLE nexus_outbox_relay SET lock_timeout = '2s';
ALTER ROLE nexus_outbox_relay SET statement_timeout = '10s';
ALTER ROLE nexus_mailer       SET default_transaction_isolation = 'read committed';
ALTER ROLE nexus_mailer       SET search_path = nexus;
ALTER ROLE nexus_mailer       SET lock_timeout = '2s';
ALTER ROLE nexus_mailer       SET statement_timeout = '10s';
ALTER ROLE nexus_migrator     SET default_transaction_isolation = 'read committed';
ALTER ROLE nexus_migrator     SET search_path = nexus;
-- @@ nexus_g2
-- No role gets anything on schema public.
REVOKE ALL ON SCHEMA public FROM PUBLIC;
