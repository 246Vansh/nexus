"""Guard triggers (parent plan Task 3; ADR-005 s2.8.5.5, s2.8.6.2, s2.8.8.1-s2.8.8.3).

The rule cases run as nexus_migrator, which owns the tables, so only the guard can refuse. Each test is one
rolled-back transaction. FORCE ROW LEVEL SECURITY is lifted inside it, so that the same cases also work after
M040; triggers are unaffected by that. Runtime roles meet the guards again in test_rls.py.
"""
import uuid

import psycopg
import pytest

import g2db
import seed
from seed import Raw, ago, ahead, h

GUARDED = ("outbox_events", "auth_tokens", "invitations", "users", "tenants", "user_credentials", "sessions")
RLS_TABLES = ("tenant_memberships", "invitations", "tasks", "outbox_events")
MAIL_OWNERS = ("nexus_mail_prepare_owner", "nexus_mail_token_owner", "nexus_mail_complete_owner")


@pytest.fixture
def db(migrator):
    for t in RLS_TABLES:
        migrator.execute(f"ALTER TABLE nexus.{t} NO FORCE ROW LEVEL SECURITY")
    yield migrator
    migrator.rollback()


def unguarded_update(conn, table, row_id, **cols):
    """Setup only: write values the guard refuses, as the table owner."""
    conn.execute(f"ALTER TABLE nexus.{table} DISABLE TRIGGER zz_guard_{table}")
    assert seed.update(conn, table, row_id, **cols) == 1
    conn.execute(f"ALTER TABLE nexus.{table} ENABLE ALWAYS TRIGGER zz_guard_{table}")


def rejected(conn, rule, fn, *args, **kw):
    """fn raises exactly guard:<rule>; the savepoint keeps the transaction usable."""
    with pytest.raises(psycopg.errors.RaiseException) as e, conn.transaction():
        fn(conn, *args, **kw)
    assert (e.value.sqlstate, e.value.diag.message_primary) == ("P0001", f"guard:{rule}")


# ---------------------------------------------------------------- catalog

def test_trigger_catalog(migrator):
    rows = migrator.execute(
        "SELECT c.relname::text, t.tgname::text, t.tgenabled::text, t.tgtype::int, t.tgqual IS NULL, t.tgattr::text, "
        "       p.oid::regprocedure::text, p.prosecdef, pg_get_userbyid(p.proowner)::text, p.proconfig, "
        "       EXISTS (SELECT 1 FROM aclexplode(coalesce(p.proacl, acldefault('f', p.proowner))) a WHERE a.grantee = 0) "
        "FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid JOIN pg_proc p ON p.oid = t.tgfoid "
        "WHERE NOT t.tgisinternal AND c.relnamespace IN (to_regnamespace('nexus'), to_regnamespace('nexus_meta')) "
        "ORDER BY 1").fetchall()
    # tgtype 31 = ROW (1) | BEFORE (2) | INSERT (4) | DELETE (8) | UPDATE (16). The only user triggers are the
    # guards, so each is also the last BEFORE trigger of its table.
    assert [tuple(r) for r in rows] == [
        (t, f"zz_guard_{t}", "A", 31, True, "", f"nexus.guard_{t}()" if "nexus" not in _path(migrator) else f"guard_{t}()",
         False, "nexus_migrator", ["search_path=pg_catalog, pg_temp"], False)
        for t in sorted(GUARDED)]


def _path(conn):
    (p,) = conn.execute("SHOW search_path").fetchone()
    return p


def test_guard_functions_touch_no_table(migrator):
    """s2.8.6.2: guards read only OLD, NEW, TG_OP and current_user, never a table or a session setting."""
    for t in GUARDED:
        (src,) = migrator.execute("SELECT prosrc FROM pg_proc WHERE oid = to_regprocedure(%s)",
                                  (f"nexus.guard_{t}()",)).fetchone()
        code = " ".join(line.split("--")[0] for line in src.splitlines()).lower()
        for word in ("select ", "perform ", "execute ", "current_setting", "session_user", "nexus."):
            assert word not in code, (t, word)


# ---------------------------------------------------------------- outbox_events

@pytest.mark.parametrize("col, value", [
    ("dispatched_at", Raw("now()")), ("dispatch_generation", 1), ("mail_lease_generation", 1),
    ("mail_lease_until", Raw("now()")), ("mail_lease_holder", "w"), ("mail_send_generations", [1]),
    ("mail_completed_at", Raw("now()")), ("mail_outcome", "sent"), ("mail_provider_message_id", "m"),
    ("mail_completed_generation", 1)])
def test_outbox_insert_initial_state(db, col, value):
    rejected(db, "outbox_events:insert_initial_state", seed.event, **{col: value})
    seed.event(db)  # permitted: the initial state


def _event_in(db, state):
    """An email event moved to `state` through guard-permitted updates only."""
    e = seed.event(db)
    if state in ("claimed", "completed"):
        seed.update(db, "outbox_events", e, mail_lease_generation=1, mail_lease_until=ahead("30 s"), mail_lease_holder="w")
        seed.update(db, "outbox_events", e, mail_send_generations=[1])
    if state == "completed":
        seed.update(db, "outbox_events", e, mail_completed_at=Raw("now()"), mail_outcome="sent",
                    mail_provider_message_id="m1", mail_completed_generation=1)
    return e


OUTBOX_UPDATES = [
    # (state, change, rule or None when permitted)
    ("new", {"id": uuid.UUID(int=1)}, "identity_immutable"),
    ("new", {"tenant_id": uuid.UUID(int=1)}, "identity_immutable"),
    ("new", {"event_type": "password_reset"}, "identity_immutable"),
    ("new", {"payload": {"a": 1}}, "identity_immutable"),
    ("new", {"created_at": ago("1 day")}, "identity_immutable"),
    ("new", {"dispatched_at": Raw("now()"), "dispatch_generation": 1, "attempts": 1}, None),
    ("new", {"dispatch_generation": 2}, "dispatch_generation_step"),
    ("new", {"dispatch_generation": -1}, "dispatch_generation_step"),
    ("new", {"mail_lease_generation": 1, "mail_lease_until": ahead("30 s"), "mail_lease_holder": "w"}, None),
    ("new", {"mail_lease_generation": 2}, "lease_generation_step"),
    ("claimed", {"mail_lease_generation": 0}, "lease_generation_step"),
    ("claimed", {"mail_lease_until": ahead("1 hour")}, "lease_generation_step"),  # no renewal without a claim
    ("claimed", {"mail_lease_holder": "x"}, "lease_generation_step"),
    ("claimed", {"mail_lease_generation": 2, "mail_lease_until": ahead("30 s")}, None),
    ("claimed", {"mail_send_generations": [1, 2]}, None),
    ("claimed", {"mail_send_generations": []}, "send_generations_append_only"),
    ("claimed", {"mail_send_generations": [2]}, "send_generations_append_only"),
    ("claimed", {"mail_send_generations": [2, 1]}, "send_generations_append_only"),
    ("claimed", {"mail_send_generations": Raw("'[0:1]={1,2}'::bigint[]")}, "send_generations_append_only"),
    ("claimed", {"mail_completed_at": Raw("now()"), "mail_outcome": "sent", "mail_provider_message_id": "m",
                 "mail_completed_generation": 1}, None),
    ("completed", {"mail_completed_at": None}, "completion_write_once"),
    ("completed", {"mail_completed_at": ahead("1 s")}, "completion_write_once"),
    ("completed", {"mail_outcome": "cancelled"}, "completion_write_once"),
    ("completed", {"mail_provider_message_id": "m2"}, "completion_write_once"),
    ("completed", {"mail_completed_generation": 2}, "completion_write_once"),
    ("completed", {"mail_lease_generation": 2}, "lease_frozen"),
    ("completed", {"mail_lease_until": None}, "lease_frozen"),
    ("completed", {"mail_lease_holder": None}, "lease_frozen"),
    ("completed", {"last_error": "late"}, None),
]


@pytest.mark.parametrize("state, change, rule", OUTBOX_UPDATES,
                         ids=[f"{s}-{'+'.join(c)}-{r or 'ok'}-{i}" for i, (s, c, r) in enumerate(OUTBOX_UPDATES)])
def test_outbox_transitions(db, state, change, rule):
    e = _event_in(db, state)
    if rule:
        rejected(db, f"outbox_events:{rule}", seed.update, "outbox_events", e, **change)
    else:
        assert seed.update(db, "outbox_events", e, **change) == 1


def test_outbox_delete_window(db):
    for kind in ("email_verification", "password_reset", "tenant_invitation"):
        rejected(db, "outbox_events:delete_pending_email", seed.delete, "outbox_events", seed.event(db, kind))
    rejected(db, "outbox_events:delete_pending_email", seed.delete, "outbox_events",
             seed.event(db, created_at=ago("23 hours 59 minutes")))
    assert seed.delete(db, "outbox_events", seed.event(db, created_at=ago("24 hours 1 minute"))) == 1  # window over
    assert seed.delete(db, "outbox_events", _event_in(db, "completed")) == 1
    assert seed.delete(db, "outbox_events", seed.event(db, "task.created")) == 1  # not an email event


# ---------------------------------------------------------------- auth_tokens

def test_auth_tokens_insert_rules(db):
    u = seed.user(db)
    for col, value in (("token_hash", h("a")), ("sent_at", Raw("now()")), ("consumed_at", Raw("now()")),
                       ("superseded_at", Raw("now()"))):
        rejected(db, "auth_tokens:insert_initial_state", seed.token, u, **{col: value})
    rejected(db, "auth_tokens:insert_expiry", seed.token, u, created_at=Raw("now()"), expires_at=Raw("now()"))
    rejected(db, "auth_tokens:insert_expiry", seed.token, u, expires_at=ago("1 s"))
    rejected(db, "auth_tokens:insert_expiry", seed.token, u, expires_at=None)
    seed.token(db, u)


@pytest.mark.parametrize("col, value", [
    ("id", uuid.UUID(int=1)), ("user_id", uuid.UUID(int=1)), ("purpose", "password_reset"),
    ("outbox_event_id", uuid.UUID(int=1)), ("key_id", "k2"), ("created_at", ago("1 day")), ("expires_at", ahead("2 days"))])
def test_auth_tokens_identity_immutable(db, col, value):
    t = seed.token(db, seed.user(db))
    rejected(db, "auth_tokens:identity_immutable", seed.update, "auth_tokens", t, **{col: value})


@pytest.mark.parametrize("col, first, other", [
    ("token_hash", h("a"), h("b")), ("sent_at", Raw("now()"), ahead("1 s")),
    ("consumed_at", Raw("now()"), ahead("1 s")), ("superseded_at", Raw("now()"), ahead("1 s"))])
def test_auth_tokens_write_once(db, col, first, other):
    t = seed.token(db, seed.user(db))
    assert seed.update(db, "auth_tokens", t, **{col: first}) == 1
    assert seed.update(db, "auth_tokens", t, **{col: first}) == 1  # the same value again is no change
    for value in (other, None):
        rejected(db, f"auth_tokens:{col}_write_once", seed.update, "auth_tokens", t, **{col: value})


def test_auth_tokens_delete_retention(db):
    u = seed.user(db)

    def aged(**kw):  # created long ago, so that expiry can lie in the past
        return seed.token(db, u, created_at=ago("30 days"), **kw)

    rejected(db, "auth_tokens:delete_retention", seed.delete, "auth_tokens", seed.token(db, u))
    rejected(db, "auth_tokens:delete_retention", seed.delete, "auth_tokens", aged(expires_at=ago("6 days 23 hours")))
    assert seed.delete(db, "auth_tokens", aged(expires_at=ago("7 days 1 minute"))) == 1
    for col in ("consumed_at", "superseded_at"):  # unexpired, but unusable for longer than the retention period
        t = aged()
        unguarded_update(db, "auth_tokens", t, **{col: ago("1 day")})
        rejected(db, "auth_tokens:delete_retention", seed.delete, "auth_tokens", t)
        t = aged()
        unguarded_update(db, "auth_tokens", t, **{col: ago("8 days")})
        assert seed.delete(db, "auth_tokens", t) == 1


def _set_shrinking_zone(conn):
    """A POSIX time zone whose clock jumps back within the next week, so that now() + '7 days' is in the past.
    Any role can set one. The string depends on today's date, so it is searched for."""
    for day in range(366):
        for zone in (f"AAA-100BBB100,{day}/0,{(day + 180) % 365}/0", f"AAA100BBB-100,{(day + 180) % 365}/0,{day}/0"):
            conn.execute("SELECT set_config('timezone', %s, true)", (zone,))
            if conn.execute("SELECT now() + interval '7 days' < now()").fetchone()[0]:
                return
    pytest.fail("no such zone found")


def test_delete_guards_ignore_session_time_zone(db):
    u = seed.user(db)
    t, e = seed.token(db, u), seed.event(db)
    _set_shrinking_zone(db)
    rejected(db, "auth_tokens:delete_retention", seed.delete, "auth_tokens", t)
    rejected(db, "outbox_events:delete_pending_email", seed.delete, "outbox_events", e)
    assert seed.update(db, "auth_tokens", t, superseded_at=Raw("now()")) == 1
    rejected(db, "auth_tokens:delete_retention", seed.delete, "auth_tokens", t)


@pytest.mark.parametrize("col", ["consumed_at", "superseded_at"])
def test_auth_tokens_no_backdating(db, col):
    """Retention is measured from these times, so a back-dated one would allow delete and re-insert (D3)."""
    t = seed.token(db, seed.user(db))
    for value in (ago("8 days"), Raw("now() - interval '1 microsecond'"), Raw("'-infinity'")):
        rejected(db, f"auth_tokens:{col}_backdated", seed.update, "auth_tokens", t, **{col: value})
    assert seed.update(db, "auth_tokens", t, **{col: Raw("now()")}) == 1
    rejected(db, "auth_tokens:delete_retention", seed.delete, "auth_tokens", t)


# ---------------------------------------------------------------- invitations

@pytest.fixture
def inv(db):
    """(tenant, inviter, invitation being sent)."""
    t, u = seed.tenant(db), seed.user(db)
    return t, u, seed.invitation(db, t, u, uuid.uuid4())


class as_owner:
    """Act as a mail owner inside the test transaction, with a temporary grant and RLS policy that the rollback
    removes, so the guard is the only thing that can refuse. Real grants arrive with M060."""

    def __init__(self, conn, role):
        self.conn, self.role = conn, role

    def __enter__(self):
        self.conn.execute(f"GRANT SELECT, UPDATE ON nexus.invitations TO {self.role}")
        self.conn.execute(f"CREATE POLICY zz_{self.role} ON nexus.invitations TO {self.role} USING (true) WITH CHECK (true)")
        self.conn.execute(f"SET ROLE {self.role}")

    def __exit__(self, *exc):
        self.conn.execute("RESET ROLE")
        self.conn.execute(f"DROP POLICY zz_{self.role} ON nexus.invitations")


def test_invitations_hash_rules(db, inv):
    t, u, i = inv
    rejected(db, "invitations:insert_initial_state", seed.invitation, t, u, token_hash=h("a"))
    rejected(db, "invitations:token_hash_set", seed.update, "invitations", i, token_hash=h("a"))
    for role in ("nexus_mail_prepare_owner", "nexus_mail_complete_owner"):
        with as_owner(db, role):
            rejected(db, "invitations:token_hash_set", seed.update, "invitations", i, token_hash=h("a"))
    with as_owner(db, "nexus_mail_token_owner"):  # the only caller that may set it
        assert seed.update(db, "invitations", i, token_hash=h("a")) == 1
        rejected(db, "invitations:token_hash_replace", seed.update, "invitations", i, token_hash=h("b"))
    rejected(db, "invitations:token_hash_replace", seed.update, "invitations", i, token_hash=h("b"))
    for role in MAIL_OWNERS:
        with as_owner(db, role):
            rejected(db, "invitations:token_hash_clear", seed.update, "invitations", i, token_hash=None)
    assert seed.update(db, "invitations", i, token_hash=None) == 1  # any other caller may clear it


def test_invitations_send_fields(db, inv):
    t, u, i = inv
    for change in ({"token_key_id": "k2"}, {"token_expires_at": ahead("5 days")},
                   {"token_key_id": "k2", "token_expires_at": ahead("5 days")},
                   {"current_send_event_id": None}, {"current_send_event_id": uuid.uuid4(), "token_key_id": None}):
        rejected(db, "invitations:send_fields_together", seed.update, "invitations", i, **change)
    resend = {"current_send_event_id": uuid.uuid4(), "token_key_id": "k2", "token_expires_at": ahead("5 days")}
    for role in MAIL_OWNERS:
        with as_owner(db, role):
            rejected(db, "invitations:send_fields_mail_owner", seed.update, "invitations", i, **resend)
    assert seed.update(db, "invitations", i, **resend, token_hash=None) == 1
    fresh = seed.invitation(db, t, u)  # first send: all three from NULL
    assert seed.update(db, "invitations", fresh, **{**resend, "current_send_event_id": uuid.uuid4()}) == 1


def test_invitations_resend_clears_hash(db, inv):
    """A new send, or cancelling one, never keeps the previous link's hash (s2.8.2 e)."""
    _, _, i = inv
    with as_owner(db, "nexus_mail_token_owner"):
        assert seed.update(db, "invitations", i, token_hash=h("a")) == 1
    for new in ({"current_send_event_id": uuid.uuid4(), "token_key_id": "k2", "token_expires_at": ahead("5 days")},
                {"current_send_event_id": None, "token_key_id": None, "token_expires_at": None}):
        rejected(db, "invitations:send_fields_keep_hash", seed.update, "invitations", i, **new)
    assert seed.update(db, "invitations", i, **new, token_hash=None) == 1  # all three to NULL


@pytest.mark.parametrize("col", ["accepted_at", "revoked_at"])
def test_invitations_end_is_final(db, inv, col):
    """Invalidation is monotonic (s2.8.6.4, requirement 3)."""
    _, _, i = inv
    with as_owner(db, "nexus_mail_token_owner"):
        assert seed.update(db, "invitations", i, token_hash=h("a")) == 1
    assert seed.update(db, "invitations", i, **{col: Raw("now()")}) == 1
    for value in (None, ahead("1 s")):
        rejected(db, f"invitations:{col}_write_once", seed.update, "invitations", i, **{col: value})


def test_invitations_identity_and_other_columns(db, inv):
    _, _, i = inv
    for change in ({"id": uuid.uuid4()}, {"tenant_id": uuid.uuid4()}, {"email": "other@example.test"}):
        rejected(db, "invitations:identity_immutable", seed.update, "invitations", i, **change)
    assert seed.update(db, "invitations", i, revoked_at=Raw("now()"), role="admin") == 1
    assert seed.delete(db, "invitations", i) == 1  # maintenance only: no runtime role holds DELETE


# ---------------------------------------------------------------- identity tables

def test_users_rules(db):
    for kw in ({"email_verified_at": Raw("now()")}, {"last_login_at": Raw("now()")}, {"status": "disabled"}):
        rejected(db, "users:insert_initial_state", seed.user, **kw)
    u = seed.user(db)
    assert seed.update(db, "users", u, email_verified_at=Raw("now()")) == 1
    for value in (ahead("1 s"), None):
        rejected(db, "users:email_verified_at_write_once", seed.update, "users", u, email_verified_at=value)
    assert seed.update(db, "users", u, display_name="New", last_login_at=Raw("now()")) == 1
    assert seed.delete(db, "users", u) == 1  # maintenance only


def test_tenants_rules(db):
    for kw in ({"status": "suspended"}, {"plan": "pro"}):
        rejected(db, "tenants:insert_initial_state", seed.tenant, **kw)
    t = seed.tenant(db)
    assert seed.update(db, "tenants", t, name="New", status="suspended", plan="pro") == 1  # operator path
    assert seed.delete(db, "tenants", t) == 1  # maintenance only


def test_user_credentials_rules(db):
    u = seed.user(db)
    for kind in ("totp", "webauthn", "oidc", "saml", None):
        rejected(db, "user_credentials:insert_kind", seed.credential, u, kind=kind)
    c = seed.credential(db, u)
    for change in ({"id": uuid.uuid4()}, {"user_id": uuid.uuid4()}, {"kind": "totp"},
                   {"identity_provider_id": uuid.uuid4()}, {"subject": "s"}):
        rejected(db, "user_credentials:identity_immutable", seed.update, "user_credentials", c, **change)
    assert seed.update(db, "user_credentials", c, secret_hash="y", last_used_at=Raw("now()")) == 1
    assert seed.delete(db, "user_credentials", c) == 1  # maintenance only


def test_sessions_rules(db):
    u = seed.user(db)
    rejected(db, "sessions:insert_initial_state", seed.session, u, revoked_at=Raw("now()"))
    s = seed.session(db, u)
    for change in ({"id": uuid.uuid4()}, {"user_id": uuid.uuid4()}, {"token_hash": h("x")},
                   {"absolute_expires_at": ahead("9 days")}, {"auth_methods": ["saml"]}, {"auth_tenant_id": uuid.uuid4()}):
        rejected(db, "sessions:identity_immutable", seed.update, "sessions", s, **change)
    rejected(db, "sessions:delete_live", seed.delete, "sessions", s)
    assert seed.update(db, "sessions", s, last_seen_at=Raw("now()"), idle_expires_at=ahead("2 hours")) == 1
    assert seed.update(db, "sessions", s, revoked_at=Raw("now()")) == 1
    for value in (None, ahead("1 s")):
        rejected(db, "sessions:revoked_at_write_once", seed.update, "sessions", s, revoked_at=value)
    assert seed.delete(db, "sessions", s) == 1  # revoked
    assert seed.delete(db, "sessions", seed.session(db, u, idle_expires_at=ago("1 s"))) == 1
    assert seed.delete(db, "sessions", seed.session(db, u, idle_expires_at=ago("1 s"), absolute_expires_at=ago("1 s"))) == 1


# ---------------------------------------------------------------- bypass attempts

@pytest.mark.privileged_harness
def test_guard_fires_in_replica_mode(harness):
    """D1: an ordinary trigger would stay silent under session_replication_role = replica."""
    harness.execute("BEGIN")
    try:
        u = seed.user(harness)
        t = seed.token(harness, u)
        seed.update(harness, "auth_tokens", t, token_hash=h("a"))
        harness.execute("SET LOCAL session_replication_role = replica")
        (mode,) = harness.execute("SHOW session_replication_role").fetchone()
        assert mode == "replica"
        rejected(harness, "auth_tokens:token_hash_write_once", seed.update, "auth_tokens", t, token_hash=h("b"))
        for table in GUARDED:  # positive control: in origin mode 'O' triggers would fire, so 'A' is what matters here
            (enabled,) = harness.execute("SELECT tgenabled::text FROM pg_trigger WHERE tgname = %s",
                                         (f"zz_guard_{table}",)).fetchone()
            assert enabled == "A"
        # control: the same trigger as an ordinary one ('O') really is bypassed in replica mode
        harness.execute("ALTER TABLE nexus.auth_tokens ENABLE TRIGGER zz_guard_auth_tokens")
        assert seed.update(harness, "auth_tokens", t, token_hash=h("b")) == 1
    finally:
        harness.execute("ROLLBACK")


@pytest.mark.parametrize("role", g2db.RUNTIME_ROLES)
def test_runtime_cannot_alter_guards(runtime, migrator, role):
    conn = runtime(role, autocommit=True)
    attempts = [s for t in GUARDED for s in (
        f"ALTER TABLE nexus.{t} DISABLE TRIGGER zz_guard_{t}",
        f"ALTER TABLE nexus.{t} DISABLE TRIGGER ALL",
        f"DROP TRIGGER zz_guard_{t} ON nexus.{t}",
        f"ALTER TRIGGER zz_guard_{t} ON nexus.{t} RENAME TO aa",
        f"CREATE OR REPLACE FUNCTION nexus.guard_{t}() RETURNS trigger LANGUAGE plpgsql AS 'BEGIN RETURN NEW; END'",
        f"ALTER FUNCTION nexus.guard_{t}() SET search_path = nexus",
        f"DROP FUNCTION nexus.guard_{t}() CASCADE",
        f"CREATE TRIGGER zzz BEFORE UPDATE ON nexus.{t} FOR EACH ROW EXECUTE FUNCTION nexus.guard_{t}()",
        f"CREATE TRIGGER zzz BEFORE UPDATE ON nexus.{t} FOR EACH ROW EXECUTE FUNCTION suppress_redundant_updates_trigger()",
        f"CREATE RULE r AS ON UPDATE TO nexus.{t} DO INSTEAD NOTHING",
        f"TRUNCATE nexus.{t} CASCADE",
    )] + ["SET session_replication_role = replica", "SET ROLE nexus_migrator",
          *(f"SET ROLE {o}" for o in g2db.OWNER_ROLES)]
    for stmt in attempts:
        with pytest.raises(psycopg.Error) as e:
            conn.execute(stmt)
        assert e.value.sqlstate == "42501", stmt
    enabled = migrator.execute("SELECT tgname::text, tgenabled::text FROM pg_trigger WHERE NOT tgisinternal ORDER BY 1").fetchall()
    assert [tuple(r) for r in enabled] == [(f"zz_guard_{t}", "A") for t in sorted(GUARDED)]
