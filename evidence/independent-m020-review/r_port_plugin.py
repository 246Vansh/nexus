"""pytest plugin of the reviewer: sends the copied, unedited tests to the temporary cluster (55433) only."""
import r_common as R
def pytest_report_header(config):
    import g2db
    c = g2db.migrator_conn()
    try: R.check(c, "nexus_migrator"); c.rollback()
    finally: c.close()
    return f"r_port_plugin: g2db={g2db.__file__} port={g2db.PORT}; server start and ledger verified"
def pytest_sessionstart(session):
    import g2db
    assert g2db.PORT == 55433 and g2db.ROOT == R.H
