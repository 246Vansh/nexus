"""Read-only connection for the D2b review: nexus_migrator through tests/g2db.py only."""
import os, sys
sys.path.insert(0, "/mnt/c/Users/Admin/Downloads/nexus/prototypes/g2-db-security/tests")
# read only from the startup packet on, before any query; pg_catalog first so nothing can shadow names
os.environ["PGOPTIONS"] = "-c default_transaction_read_only=on -c search_path=pg_catalog"
import g2db
def connect():
    c = g2db.migrator_conn()
    c.read_only = True
    row = c.execute("SELECT current_user::text, session_user::text, current_setting('transaction_read_only'), "
                    "current_setting('default_transaction_read_only'), current_setting('search_path'), "
                    "current_setting('server_version'), (SELECT rolsuper FROM pg_roles WHERE rolname=current_user)").fetchone()
    assert row[0] == row[1] == "nexus_migrator" and row[2] == row[3] == "on" and row[6] is False, row
    return c, row
