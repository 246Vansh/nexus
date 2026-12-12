-- M010: schema ACLs and default privileges (Task 2 plan s3.2). Runs as nexus_migrator, in one
-- transaction, with search_path = pg_catalog, pg_temp (plan s3.5). No ownership transfer, no DO block.

REVOKE ALL ON SCHEMA nexus FROM PUBLIC;
REVOKE ALL ON SCHEMA nexus_meta FROM PUBLIC;

GRANT USAGE ON SCHEMA nexus TO nexus_app, nexus_outbox_relay, nexus_mailer,
  nexus_invitation_lookup, nexus_mail_prepare_owner, nexus_mail_token_owner,
  nexus_mail_complete_owner, nexus_token_consume_owner;
-- nexus_meta: no USAGE for anyone but its owner (D-X1).

-- Default privileges, global form only: IN SCHEMA can add privileges but cannot revoke the
-- built-in PUBLIC defaults (C-5, D6).
-- nexus_migrator: the preferred FOR ROLE form (the migrator is the role itself).
ALTER DEFAULT PRIVILEGES FOR ROLE nexus_migrator REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
ALTER DEFAULT PRIVILEGES FOR ROLE nexus_migrator REVOKE USAGE   ON TYPES     FROM PUBLIC;

-- Owner roles: the plan s3.2 fallback. PostgreSQL 18 refuses FOR ROLE <owner> (SQLSTATE 42501)
-- for the migrator's SET TRUE, INHERIT FALSE memberships (probed 2026-12-12 in a rolled-back
-- transaction, EVIDENCE s8.2.1). No membership changes.
SET ROLE nexus_invitation_lookup;
ALTER DEFAULT PRIVILEGES REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
ALTER DEFAULT PRIVILEGES REVOKE USAGE   ON TYPES     FROM PUBLIC;
RESET ROLE;

SET ROLE nexus_mail_prepare_owner;
ALTER DEFAULT PRIVILEGES REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
ALTER DEFAULT PRIVILEGES REVOKE USAGE   ON TYPES     FROM PUBLIC;
RESET ROLE;

SET ROLE nexus_mail_token_owner;
ALTER DEFAULT PRIVILEGES REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
ALTER DEFAULT PRIVILEGES REVOKE USAGE   ON TYPES     FROM PUBLIC;
RESET ROLE;

SET ROLE nexus_mail_complete_owner;
ALTER DEFAULT PRIVILEGES REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
ALTER DEFAULT PRIVILEGES REVOKE USAGE   ON TYPES     FROM PUBLIC;
RESET ROLE;

SET ROLE nexus_token_consume_owner;
ALTER DEFAULT PRIVILEGES REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
ALTER DEFAULT PRIVILEGES REVOKE USAGE   ON TYPES     FROM PUBLIC;
RESET ROLE;
