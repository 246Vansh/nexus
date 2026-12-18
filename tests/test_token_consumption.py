"""auth_consume_token and the invitation lookup (parent plan Task 7 and the s2.4 part of Task 4; ADR-005
s2.8.8.2, s2.4). Hashes are stored by the real mail path, because nexus_app can never write them.
"""
import threading
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest

import g2db
import seed
from mail_helpers import Mail, backdate, record, row
from seed import Raw, ago, h, with_tenant

EV, PR = "email_verification", "password_reset"
harnessed = pytest.mark.privileged_harness


@pytest.fixture
def mail(clean, runtime):
    return Mail(runtime)


def consume(conn, purpose, token_hash):
    return conn.execute("SELECT * FROM nexus.auth_consume_token(%s, %s)", (purpose, token_hash)).fetchone()[0]


def delivered(mail, name, purpose=EV):
    """A token whose hash h(name) the mailer has stored."""
    e, t = mail.new_token(purpose)
    assert record(mail.mailer, e, mail.prepared(e), h(name)) == "send"
    return t


def test_function_ownership_and_execute(migrator):
    for sig, owner in (("nexus.auth_consume_token(text, bytea)", "nexus_token_consume_owner"),
                       ("nexus.invitation_lookup(bytea)", "nexus_invitation_lookup")):
        assert migrator.execute(
            "SELECT pg_get_userbyid(proowner)::text, prosecdef, proconfig, proisstrict FROM pg_proc "
            "WHERE oid = to_regprocedure(%s)", (sig,)).fetchone() == (
                owner, True, ["search_path=pg_catalog, pg_temp"], False)
        for role in g2db.ALL_ROLES:
            (ok,) = migrator.execute("SELECT has_function_privilege(%s, %s, 'EXECUTE')", (role, sig)).fetchone()
            assert ok is (role in ("nexus_app", owner)), (role, sig)
    migrator.rollback()


def test_secdef_allow_list(migrator):
    migrator.execute("SET LOCAL search_path = pg_catalog")  # so that regprocedure prints the schema
    rows = migrator.execute(
        "SELECT p.oid::regprocedure::text FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
        "WHERE p.prosecdef AND n.nspname NOT IN ('pg_catalog', 'information_schema')").fetchall()
    assert {r[0] for r in rows} == {
        "nexus.invitation_lookup(bytea)", "nexus.mail_prepare(uuid,bigint,text)",
        "nexus.mail_record_token(uuid,bigint,bytea,text)", "nexus.mail_mark_sent(uuid,bigint,text)",
        "nexus.auth_consume_token(text,bytea)"}


def test_app_cannot_read_hash_or_consume_directly(mail):
    for stmt in ("SELECT token_hash FROM nexus.auth_tokens", "SELECT * FROM nexus.auth_tokens",
                 "SELECT 1 FROM nexus.auth_tokens WHERE token_hash IS NULL",
                 "UPDATE nexus.auth_tokens SET consumed_at = now()", "UPDATE nexus.auth_tokens SET token_hash = NULL"):
        with pytest.raises(psycopg.errors.InsufficientPrivilege, match="permission denied"):
            mail.app.execute(stmt)


@harnessed
def test_consume_success_once(mail, harness):
    t = delivered(mail, "a")
    assert consume(mail.app, EV, h("a")) == mail.user
    first = row(harness, "auth_tokens", t)
    assert first["consumed_at"] is not None and first["superseded_at"] is None
    assert consume(mail.app, EV, h("a")) is None
    assert row(harness, "auth_tokens", t) == first


@harnessed
def test_wrong_purpose(mail, harness):
    for name, purpose, other in (("a", EV, PR), ("b", PR, EV)):
        t = delivered(mail, name, purpose)
        before = row(harness, "auth_tokens", t)
        assert consume(mail.app, other, h(name)) is None
        assert row(harness, "auth_tokens", t) == before
        assert consume(mail.app, purpose, h(name)) == mail.user


@harnessed
def test_expired_superseded_unknown(mail, harness):
    expired, superseded = delivered(mail, "a"), delivered(mail, "b")
    backdate(harness, "auth_tokens", expired, created_at=ago("1 hour"), expires_at=Raw("clock_timestamp()"))
    assert seed.update(mail.app, "auth_tokens", superseded, superseded_at=Raw("now()")) == 1
    for name in ("a", "b", "unknown"):
        assert consume(mail.app, EV, h(name)) is None
    for t in (expired, superseded):
        assert row(harness, "auth_tokens", t)["consumed_at"] is None


@harnessed
def test_invalid_input_uniform(mail, harness):
    """Invalid purposes, NULLs and any length other than 32 bytes: NULL, no exception, no change."""
    t = delivered(mail, "a")
    for purpose, value in (("tenant_invitation", h("a")), ("", h("a")), ("EMAIL_VERIFICATION", h("a")),
                           (None, h("a")), (EV, None), (None, None), (EV, b""), (EV, h("a")[:31]),
                           (EV, h("a") + b"\0"), (EV, b"x" * 4096)):
        assert consume(mail.app, purpose, value) is None, (purpose, value)
    assert row(harness, "auth_tokens", t)["consumed_at"] is None
    assert consume(mail.app, EV, h("a")) == mail.user


@harnessed
def test_reset_supersedes_others(mail, harness):
    a, b, pending = delivered(mail, "a", PR), delivered(mail, "b", PR), mail.new_token(PR)[1]
    verify = delivered(mail, "v", EV)
    owner, mail.user = mail.user, seed.user(mail.app)
    foreign = delivered(mail, "f", PR)
    assert consume(mail.app, PR, h("a")) == owner
    got = {t: row(harness, "auth_tokens", t) for t in (a, b, pending, verify, foreign)}
    assert got[a]["consumed_at"] and got[a]["superseded_at"] is None
    assert got[b]["superseded_at"] and got[pending]["superseded_at"]
    assert got[verify]["superseded_at"] is None and got[foreign]["superseded_at"] is None
    assert consume(mail.app, PR, h("b")) is None and consume(mail.app, EV, h("v")) == owner


@harnessed
def test_verification_supersedes_nothing(mail, harness):
    delivered(mail, "v", EV)
    others = delivered(mail, "v2", EV), delivered(mail, "r", PR)
    assert consume(mail.app, EV, h("v")) == mail.user
    assert all(row(harness, "auth_tokens", t)["superseded_at"] is None for t in others)


@harnessed
def test_concurrent_consumption_of_two_reset_tokens(mail, runtime, harness):
    """Two live reset tokens of one user at once: one wins, the other gets NULL, and neither deadlocks."""
    second = runtime("nexus_app", autocommit=True)
    with ThreadPoolExecutor(2) as pool:
        for n in range(20):
            delivered(mail, f"a{n}", PR), delivered(mail, f"b{n}", PR)
            start = threading.Barrier(2)

            def go(conn, name):
                start.wait(10)
                return consume(conn, PR, h(name))
            got = [f.result(20) for f in (pool.submit(go, mail.app, f"a{n}"), pool.submit(go, second, f"b{n}"))]
            assert sorted(got, key=str) == sorted([None, mail.user], key=str), n


@harnessed
def test_rollback_leaves_token_unconsumed(mail, harness):
    a, b = delivered(mail, "a", PR), delivered(mail, "b", PR)
    with mail.app.transaction(force_rollback=True):
        assert consume(mail.app, PR, h("a")) == mail.user
    assert row(harness, "auth_tokens", a)["consumed_at"] is None
    assert row(harness, "auth_tokens", b)["superseded_at"] is None
    assert consume(mail.app, PR, h("a")) == mail.user


@harnessed
@pytest.mark.parametrize("purpose", [EV, PR])
def test_concurrent_consumption(mail, runtime, harness, purpose):
    t = delivered(mail, "a", purpose)
    conns = [runtime("nexus_app", autocommit=True) for _ in range(8)]
    start = threading.Barrier(8)

    def go(conn):
        start.wait(10)
        return consume(conn, purpose, h("a"))
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(go, conns))
    assert sorted(r is None for r in results) == [False] + [True] * 7 and mail.user in results
    assert row(harness, "auth_tokens", t)["consumed_at"] is not None


# ---------------------------------------------------------------- invitation lookup

@harnessed
def test_invitation_lookup_function(mail, harness):
    app, t = mail.app, seed.tenant(mail.app)
    with with_tenant(app, t, mail.user):
        e = seed.event(app, "tenant_invitation", t)
        inv = seed.invitation(app, t, mail.user, e, role="guest")
        seed.invitation(app, t, mail.user)  # never sent: no hash, never found
    assert record(mail.mailer, e, mail.prepared(e), h("i")) == "send"

    def look(value):
        cur = app.execute("SELECT * FROM nexus.invitation_lookup(%s)", (value,))
        return [c.name for c in cur.description], cur.fetchall()
    stored = row(harness, "invitations", inv)
    # no tenant context: the caller is not a member yet
    assert look(h("i")) == (["invitation_id", "tenant_id", "email", "role", "expires_at", "status"],
                            [(inv, t, stored["email"], "guest", stored["expires_at"], "pending")])
    for miss in (h("other"), h("i")[:31], b"", None):
        assert look(miss)[1] == []
    assert app.execute("SELECT count(*) FROM nexus.invitations").fetchone() == (0,)  # RLS still hides the table
    for change, status in (({"expires_at": ago("1 second")}, "expired"), ({"revoked_at": Raw("now()")}, "revoked"),
                           ({"accepted_at": Raw("now()"), "revoked_at": None}, "accepted")):
        backdate(harness, "invitations", inv, **change)
        assert look(h("i"))[1][0][5] == status
