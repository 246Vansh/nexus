"""D2b reviewer: guarded access to the TEMPORARY cluster only (port 55433, server start 2026-12-15 17:04:12 UTC)."""
import os, sys
from pathlib import Path
H = Path(__file__).resolve().parent.parent
assert H.name == "m020", H
sys.path.insert(0, str(H / "tests"))
import psycopg, g2db
assert g2db.ROOT == H, g2db.ROOT
g2db.PORT = 55433
_real = psycopg.connect
def _only_temp(*a, **k):
    if a or k.get("port") != 55433 or k.get("host") != "127.0.0.1": raise RuntimeError("refused: not the temporary cluster")
    return _real(*a, **k)
psycopg.connect = _only_temp
START = "2026-12-15 17:04:12"
def check(c, user):
    r = c.execute("SELECT current_user::text, to_char(pg_catalog.pg_postmaster_start_time() AT TIME ZONE 'UTC','YYYY-MM-DD HH24:MI:SS'), current_database()::text").fetchone()
    assert r == (user, START, "nexus_g2"), r
    ids = [x[0] for x in c.execute("SELECT migration_id FROM nexus_meta.schema_migrations ORDER BY 1")]
    assert ids == ["010_schema", "020_tables"], ids
def ro():
    os.environ["PGOPTIONS"] = "-c default_transaction_read_only=on -c search_path=pg_catalog"
    try: c = g2db.migrator_conn()
    finally: del os.environ["PGOPTIONS"]
    c.read_only = True
    assert c.execute("SELECT current_setting('transaction_read_only')").fetchone() == ("on",)
    check(c, "nexus_migrator"); return c
def rw_migrator():
    c = g2db.migrator_conn(); check(c, "nexus_migrator"); c.commit(); return c
