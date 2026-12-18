"""RLS, runtime grants and tenant isolation on raw connections (parent plan Task 4; ADR-005 s2.2-s2.4, s2.8.1,
s2.8.8). Every statement under test runs as a runtime role. Data is committed by nexus_app, because the relay
and the other connections must see it; the clean fixture truncates before and after.
"""
import uuid

import psycopg
import pytest
import yaml

import g2db
import seed
from seed import Raw, ahead, h, with_tenant

TENANT_TABLES = ("tenant_memberships", "invitations", "tasks")
RLS_TABLES = (*TENANT_TABLES, "outbox_events")
OTHER_TABLES = ("auth_tokens", "users", "tenants", "user_credentials", "sessions")
SPEC = yaml.safe_load((g2db.ROOT / "spec" / "privileges.yaml").read_text(encoding="utf-8"))


class World:
    """Tenants a and b; ua only in a, ub only in b, um in both; one task and one invitation per tenant."""

    def __init__(self, app):
        with app.transaction():
            self.a, self.b = seed.tenant(app), seed.tenant(app)
            self.ua, self.ub, self.um = (seed.user(app) for _ in range(3))
        self.task, self.inv = {}, {}
        for t, u in ((self.a, self.ua), (self.b, self.ub)):
            with with_tenant(app, t, u):
                seed.membership(app, t, u)
                seed.membership(app, t, self.um)
                self.task[t] = seed.task(app, t, title=f"task of {t}")
                self.inv[t] = seed.invitation(app, t, u)


@pytest.fixture
def app(clean, runtime):
    return runtime("nexus_app", autocommit=True)


@pytest.fixture
def world(app):
    return World(app)


def ids(conn, table):
    return {r[0] for r in conn.execute(f"SELECT id FROM nexus.{table}").fetchall()}


def denied(conn, stmt, params=None):
    """42501 from the grant check or from an RLS WITH CHECK; the two differ only in the message."""
    with pytest.raises(psycopg.errors.InsufficientPrivilege) as e, conn.transaction():
        conn.execute(stmt, params)
    return e.value.diag.message_primary


# ---------------------------------------------------------------- catalog

def test_rls_enabled_and_forced(migrator):
    rows = dict((r[0], (r[1], r[2])) for r in migrator.execute(
        "SELECT relname::text, relrowsecurity, relforcerowsecurity FROM pg_class "
        "WHERE relnamespace = to_regnamespace('nexus') AND relkind = 'r'").fetchall())
    assert rows == {**{t: (True, True) for t in RLS_TABLES}, **{t: (False, False) for t in OTHER_TABLES}}


_TENANT = "(tenant_id = (NULLIF(current_setting('app.tenant_id'::text, true), ''::text))::uuid)"
_MAIL = "(event_type = ANY (ARRAY['email_verification'::text, 'password_reset'::text, 'tenant_invitation'::text]))"
_SENDING = "(current_send_event_id IS NOT NULL)"
_INITIAL = ("((NOT (tenant_id IS DISTINCT FROM (NULLIF(current_setting('app.tenant_id'::text, true), ''::text))::uuid)) "
            "AND (dispatched_at IS NULL) AND (dispatch_generation = 0) AND (mail_lease_generation = 0) "
            "AND (mail_lease_until IS NULL) AND (mail_completed_at IS NULL))")
_SELF = "(user_id = (NULLIF(current_setting('app.user_id'::text, true), ''::text))::uuid)"


def test_policy_expressions_exact(migrator):
    rows = migrator.execute("SELECT tablename::text, policyname::text, qual, with_check FROM pg_policies "
                            "WHERE schemaname = 'nexus'").fetchall()
    assert {(t, n): (q, c) for t, n, q, c in rows} == {
        ("invitations", "invitation_lookup"): ("true", None),
        ("invitations", "mail_owner_read"): (_SENDING, None),
        ("invitations", "mail_token_update"): (_SENDING, _SENDING),
        ("invitations", "tenant_isolation"): (_TENANT, _TENANT),
        ("outbox_events", "app_insert"): (None, _INITIAL),
        ("outbox_events", "mail_owner_read"): (_MAIL, None),
        ("outbox_events", "mail_owner_update"): (_MAIL, _MAIL),
        ("outbox_events", "relay_all"): ("true", None),
        ("tasks", "tenant_isolation"): (_TENANT, _TENANT),
        ("tenant_memberships", "member_self_read"): (_SELF, None),
        ("tenant_memberships", "tenant_isolation"): (_TENANT, _TENANT)}


def test_policies_exact(migrator):
    rows = migrator.execute(
        "SELECT tablename::text, policyname::text, permissive, cmd, roles::text[] FROM pg_policies "
        "WHERE schemaname IN ('nexus', 'nexus_meta') ORDER BY 1, 2").fetchall()
    mail = ["nexus_mail_complete_owner", "nexus_mail_prepare_owner", "nexus_mail_token_owner"]
    assert [(t, n, p, c, sorted(r)) for t, n, p, c, r in rows] == [(t, n, "PERMISSIVE", c, r) for t, n, c, r in (
        ("invitations", "invitation_lookup", "SELECT", ["nexus_invitation_lookup"]),
        ("invitations", "mail_owner_read", "SELECT", mail[1:]),
        ("invitations", "mail_token_update", "UPDATE", mail[2:]),
        ("invitations", "tenant_isolation", "ALL", ["public"]),
        ("outbox_events", "app_insert", "INSERT", ["nexus_app"]),
        ("outbox_events", "mail_owner_read", "SELECT", mail),
        ("outbox_events", "mail_owner_update", "UPDATE", mail),
        ("outbox_events", "relay_all", "ALL", ["nexus_outbox_relay"]),
        ("tasks", "tenant_isolation", "ALL", ["public"]),
        ("tenant_memberships", "member_self_read", "SELECT", ["nexus_app"]),
        ("tenant_memberships", "tenant_isolation", "ALL", ["public"]))]


# ---------------------------------------------------------------- context handling

def test_no_context_returns_zero_rows(world, runtime):
    fresh = runtime("nexus_app")  # a session on which the settings were never set (NULL, not '')
    (setting,) = fresh.execute("SELECT current_setting('app.tenant_id', true)").fetchone()
    assert setting is None
    for t in TENANT_TABLES:
        assert ids(fresh, t) == set(), t
        assert fresh.execute(f"UPDATE nexus.{t} SET id = id").rowcount == 0, t
    assert fresh.execute("DELETE FROM nexus.tasks").rowcount == 0


def test_reused_connection_empty_string_context(app, world):
    with with_tenant(app, world.a, world.ua):
        assert ids(app, "tasks") == {world.task[world.a]}
    (setting,) = app.execute("SELECT current_setting('app.tenant_id', true)").fetchone()
    assert setting == ""  # the NULLIF case: '' would not cast to uuid
    for t in TENANT_TABLES:
        assert ids(app, t) == set(), t


def test_context_is_transaction_local(app, world):
    for end in ("COMMIT", "ROLLBACK"):
        app.execute("BEGIN")
        app.execute("SELECT set_config('app.tenant_id', %s, true), set_config('app.user_id', %s, true)",
                    (str(world.a), str(world.ua)))
        app.execute(end)
        assert app.execute("SELECT current_setting('app.tenant_id', true), current_setting('app.user_id', true)"
                           ).fetchone() == ("", "")


def test_switch_tenant_same_connection(app, world):
    for t, u in ((world.a, world.ua), (world.b, world.ub), (world.a, world.ua)):
        with with_tenant(app, t, u):
            assert ids(app, "tasks") == {world.task[t]}
            assert ids(app, "invitations") == {world.inv[t]}


def test_cross_tenant_write_rejected(app, world):
    with with_tenant(app, world.a, world.ua):
        for make in (lambda: seed.task(app, world.b), lambda: seed.membership(app, world.b, world.ua),
                     lambda: seed.invitation(app, world.b, world.ua)):
            with pytest.raises(psycopg.errors.InsufficientPrivilege, match="row-level security"), app.transaction():
                make()
        assert seed.update(app, "tasks", world.task[world.b], title="stolen") == 0
        assert seed.delete(app, "tasks", world.task[world.b]) == 0
        assert seed.update(app, "invitations", world.inv[world.b], revoked_at=Raw("now()")) == 0
        # moving an own row into another tenant
        assert "row-level security" in denied(app, "UPDATE nexus.tasks SET tenant_id = %s WHERE id = %s",
                                              (world.b, world.task[world.a]))
        assert seed.update(app, "tasks", world.task[world.a], title="mine") == 1  # permitted
    with with_tenant(app, world.b, world.ub):
        assert app.execute("SELECT title FROM nexus.tasks").fetchall() == [(f"task of {world.b}",)]


def _memberships(conn):
    return {tuple(r) for r in conn.execute("SELECT tenant_id, user_id FROM nexus.tenant_memberships").fetchall()}


def test_member_self_read(app, world):
    with with_tenant(app, None, world.um):
        assert _memberships(app) == {(world.a, world.um), (world.b, world.um)}
        # the policy is FOR SELECT only
        assert app.execute("UPDATE nexus.tenant_memberships SET role = 'owner'").rowcount == 0
        with pytest.raises(psycopg.errors.InsufficientPrivilege, match="row-level security"), app.transaction():
            seed.membership(app, world.a, world.ub)
        assert ids(app, "tasks") == set() and ids(app, "invitations") == set()


def test_multi_org_membership_still_works(app, world):
    with with_tenant(app, world.a, world.ua):
        assert _memberships(app) == {(world.a, world.ua), (world.a, world.um)}
    with with_tenant(app, world.b, world.ub):
        assert _memberships(app) == {(world.b, world.ub), (world.b, world.um)}
    with with_tenant(app, world.a, world.um):  # own memberships elsewhere are visible too (s2.3)
        assert _memberships(app) == {(world.a, world.ua), (world.a, world.um), (world.b, world.um)}


def test_malformed_context_fails_closed(app, world):
    app.execute("BEGIN")
    app.execute("SELECT set_config('app.tenant_id', 'not-a-uuid', true)")
    with pytest.raises(psycopg.errors.InvalidTextRepresentation):
        app.execute("SELECT * FROM nexus.tasks")
    app.execute("ROLLBACK")


# ---------------------------------------------------------------- outbox

def test_outbox_app_insert_only(app, world, runtime):
    with with_tenant(app, world.a, world.ua):
        mine = seed.event(app, "task.created", world.a)
        for tenant in (world.b, None):  # another tenant, or a platform event from inside a tenant context
            with pytest.raises(psycopg.errors.InsufficientPrivilege, match="row-level security"), app.transaction():
                seed.event(app, "task.created", tenant)
        for stmt in ("SELECT id FROM nexus.outbox_events", "UPDATE nexus.outbox_events SET attempts = 0",
                     "DELETE FROM nexus.outbox_events",
                     "INSERT INTO nexus.outbox_events (id, event_type, payload) "
                     "VALUES (gen_random_uuid(), 'x', '{}') RETURNING id"):
            assert "permission denied" in denied(app, stmt), stmt
    platform = seed.event(app)  # no tenant context: a platform event
    with pytest.raises(psycopg.errors.InsufficientPrivilege, match="row-level security"), app.transaction():
        seed.event(app, tenant_id=world.a)
    relay = runtime("nexus_outbox_relay", autocommit=True)
    assert ids(relay, "outbox_events") == {mine, platform}


def test_outbox_insert_requires_initial_state(app):
    """I2: refused by the guard (it runs first) whatever the column. The policy repeats the main columns;
    test_policy_expressions_exact covers it."""
    for col, value in (("dispatched_at", Raw("now()")), ("dispatch_generation", 1), ("mail_lease_generation", 1),
                       ("mail_lease_until", Raw("now()")), ("mail_completed_at", Raw("now()"))):
        with pytest.raises(psycopg.errors.RaiseException, match="^guard:outbox_events:insert_initial_state"):
            seed.event(app, **{col: value})


def test_relay_cannot_read_payload(app, world, runtime):
    e = seed.event(app)
    relay = runtime("nexus_outbox_relay", autocommit=True)
    assert "permission denied" in denied(relay, "SELECT payload FROM nexus.outbox_events")
    denied(relay, "SELECT * FROM nexus.outbox_events")
    cols = SPEC["tables"]["nexus.outbox_events"]["grants"]["nexus_outbox_relay"]["SELECT"]["columns"]
    assert "payload" not in cols and len(cols) == 16
    assert relay.execute(f"SELECT {', '.join(cols)} FROM nexus.outbox_events").fetchone()[0] == e
    for t in (*TENANT_TABLES, *OTHER_TABLES):
        denied(relay, f"SELECT 1 FROM nexus.{t}")


# ---------------------------------------------------------------- grants and guards met as a runtime role

def _forbidden(role):
    """Every statement class the spec does not grant to role, one per table and operation, plus one per column
    where the grant is a column list."""
    for table, t in SPEC["tables"].items():
        grants = t["grants"].get(role, {})
        for op, whole, one in (
            ("SELECT", "SELECT 1 FROM {t}", "SELECT {c} FROM {t}"),
            ("INSERT", "INSERT INTO {t} DEFAULT VALUES", "INSERT INTO {t} ({c}) VALUES (NULL)"),
            ("UPDATE", "UPDATE {t} SET {first} = NULL", "UPDATE {t} SET {c} = NULL"),
            ("DELETE", "DELETE FROM {t}", None)):
            g = grants.get(op)
            if g is None:
                yield whole.format(t=table, first=t["columns"][0])
            elif isinstance(g, dict):
                for c in t["columns"]:
                    if c not in g["columns"]:
                        yield one.format(t=table, c=c)


@pytest.mark.parametrize("role", g2db.RUNTIME_ROLES)
def test_ungranted_operations_denied(runtime, role):
    """Behavioural direction of the privilege check (parent plan s4.3): denied really is denied."""
    conn = runtime(role, autocommit=True)
    stmts = list(_forbidden(role))
    assert len(stmts) >= {"nexus_app": 30, "nexus_outbox_relay": 45, "nexus_mailer": 40}[role]
    for stmt in stmts:
        assert "permission denied" in denied(conn, stmt), stmt


def test_identity_grants_behaviour(app, world):
    for stmt in ("UPDATE nexus.users SET email = 'x'", "UPDATE nexus.users SET status = 'disabled'",
                 "UPDATE nexus.tenants SET slug = 'xxx'", "UPDATE nexus.tenants SET status = 'suspended'",
                 "UPDATE nexus.tenants SET plan = 'pro'", "DELETE FROM nexus.users", "DELETE FROM nexus.tenants",
                 "DELETE FROM nexus.user_credentials", "DELETE FROM nexus.tenant_memberships"):
        assert "permission denied" in denied(app, stmt), stmt
    # permitted: registration, profile, settings, credentials, sessions
    assert seed.update(app, "users", world.ua, display_name="New", email_verified_at=Raw("now()")) == 1
    assert seed.update(app, "tenants", world.a, name="New", updated_at=Raw("now()")) == 1
    c = seed.credential(app, world.ua)
    assert seed.update(app, "user_credentials", c, secret_hash="y") == 1
    s = seed.session(app, world.ua)
    assert seed.update(app, "sessions", s, revoked_at=Raw("now()")) == 1 and seed.delete(app, "sessions", s) == 1


def _guarded(rule, fn, *args, **kw):
    with pytest.raises(psycopg.errors.RaiseException) as e:
        fn(*args, **kw)
    assert (e.value.sqlstate, e.value.diag.message_primary) == ("P0001", f"guard:{rule}")


def test_guards_stop_granted_runtime_operations(app, world, runtime):
    """Where a grant is wider than the rule, the guard refuses the runtime role itself."""
    _guarded("tenants:insert_initial_state", seed.tenant, app, status="suspended")
    _guarded("users:insert_initial_state", seed.user, app, status="disabled")
    _guarded("user_credentials:insert_kind", seed.credential, app, world.ua, kind="oidc")
    seed.update(app, "users", world.ua, email_verified_at=Raw("now()"))
    _guarded("users:email_verified_at_write_once", seed.update, app, "users", world.ua, email_verified_at=None)
    s = seed.session(app, world.ua)
    _guarded("sessions:delete_live", seed.delete, app, "sessions", s)
    t = seed.token(app, world.ua)
    _guarded("auth_tokens:delete_retention", seed.delete, app, "auth_tokens", t)
    assert seed.update(app, "auth_tokens", t, superseded_at=Raw("now()")) == 1
    _guarded("auth_tokens:superseded_at_write_once", seed.update, app, "auth_tokens", t, superseded_at=None)
    app.execute("BEGIN")
    app.execute("SELECT set_config('app.tenant_id', %s, true)", (str(world.a),))
    _guarded("invitations:token_hash_set", seed.update, app, "invitations", world.inv[world.a], token_hash=h("a"))  # D4
    app.execute("ROLLBACK")
    e = seed.event(app)
    relay = runtime("nexus_outbox_relay", autocommit=True)
    _guarded("outbox_events:dispatch_generation_step", seed.update, relay, "outbox_events", e, dispatch_generation=2)
    _guarded("outbox_events:delete_pending_email", seed.delete, relay, "outbox_events", e)
    assert seed.update(relay, "outbox_events", e, dispatch_generation=1, dispatched_at=Raw("now()")) == 1


def test_migrator_is_subject_to_rls(app, world, migrator):
    """FORCE: the owner sees tenant rows only under a tenant context (s2.1.1)."""
    for t in RLS_TABLES:
        assert ids(migrator, t) == set(), t
    migrator.execute("SELECT set_config('app.tenant_id', %s, true)", (str(world.a),))
    assert ids(migrator, "tasks") == {world.task[world.a]}
    migrator.rollback()
