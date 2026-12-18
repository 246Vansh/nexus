"""M080 (parent plan s2): its assertions fail when a guard or the SECURITY DEFINER set is not as reviewed. The
file's own text runs against a changed catalog inside a rolled-back transaction, as nexus_migrator."""
import psycopg
import pytest

import g2db

FILE = g2db.ROOT / "migrations" / "080_verify.sql"
NOOP = "RETURNS trigger LANGUAGE plpgsql AS 'BEGIN RETURN NEW; END'"


@pytest.fixture
def verify(migrator):
    def run(*changes):
        for c in changes:
            migrator.execute(c)
        migrator.execute("SET LOCAL search_path = pg_catalog, pg_temp")
        migrator.execute(FILE.read_text(encoding="utf-8"))
    yield run
    migrator.rollback()


def test_passes_unchanged(verify):
    verify()


@pytest.mark.parametrize("changes, message", [
    (["ALTER TABLE nexus.users DISABLE TRIGGER zz_guard_users"], "guard trigger is missing"),
    (["ALTER TABLE nexus.users ENABLE TRIGGER zz_guard_users"], "guard trigger is missing"),  # not ALWAYS
    (["DROP TRIGGER zz_guard_sessions ON nexus.sessions"], "guard trigger is missing"),
    ([f"CREATE FUNCTION nexus.zz_f() {NOOP}", "DROP TRIGGER zz_guard_users ON nexus.users",
      "CREATE TRIGGER zz_guard_users BEFORE INSERT OR UPDATE OR DELETE ON nexus.users FOR EACH ROW "
      "EXECUTE FUNCTION nexus.zz_f()", "ALTER TABLE nexus.users ENABLE ALWAYS TRIGGER zz_guard_users"],
     "guard trigger is missing"),
    ([f"CREATE FUNCTION nexus.zz_f() {NOOP}", "CREATE TRIGGER zzz BEFORE UPDATE ON nexus.tasks FOR EACH ROW "
      "EXECUTE FUNCTION nexus.zz_f()"], "sorts after a guard"),
    (["CREATE FUNCTION nexus.zz_d() RETURNS int LANGUAGE sql SECURITY DEFINER AS 'SELECT 1'"], "allow-list"),
    (["DROP FUNCTION nexus.auth_consume_token(text, bytea)"], "allow-list"),
    (["DROP TRIGGER zz_guard_users ON nexus.users",  # narrowed to one column: tgtype stays the same
      "CREATE TRIGGER zz_guard_users BEFORE INSERT OR DELETE OR UPDATE OF display_name ON nexus.users FOR EACH ROW "
      "EXECUTE FUNCTION nexus.guard_users()", "ALTER TABLE nexus.users ENABLE ALWAYS TRIGGER zz_guard_users"],
     "guard trigger is missing"),
    (["ALTER TABLE nexus.tasks DISABLE ROW LEVEL SECURITY"], "row-level security"),
    (["ALTER TABLE nexus.outbox_events NO FORCE ROW LEVEL SECURITY"], "row-level security"),
    (["SET LOCAL ROLE nexus_token_consume_owner",
      "ALTER FUNCTION nexus.auth_consume_token(text, bytea) RESET search_path", "RESET ROLE"], "allow-list"),
    (["SET LOCAL ROLE nexus_mail_prepare_owner",
      "GRANT EXECUTE ON FUNCTION nexus.mail_prepare(uuid, bigint, text) TO PUBLIC", "RESET ROLE"], "allow-list"),
])
def test_rejects_changed_catalog(verify, changes, message):
    with pytest.raises(psycopg.errors.RaiseException, match=message):
        verify(*changes)
