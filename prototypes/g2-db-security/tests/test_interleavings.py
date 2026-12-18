"""Interleavings (parent plan Task 8; ADR-005 s2.8.5.4, s2.8.6.4). Every order is forced: a blocker holds a row
lock the function needs, the harness sees the function waiting in pg_locks, the competing action happens, and
the lock is released. No sleep is used for ordering; one test waits for a lease to run out on the server clock.
"""
import time
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest

import g2db
import seed
from g2db import wait_until_blocked
from mail_helpers import Mail, backdate, mark_sent, prepare, record, relay_dispatch, relay_redispatch, row
from seed import Raw, ago, ahead, h

pytestmark = pytest.mark.privileged_harness
OLD = ago("6 minutes")


@pytest.fixture
def mail(clean, runtime):
    return Mail(runtime)


@pytest.fixture
def background():
    """Run a call in a thread. Ends with the test, after the connections' work is released."""
    with ThreadPoolExecutor(4) as pool:
        yield pool.submit


@pytest.fixture
def operator(request):
    """A second superuser session for runbook statements. pg_stat_activity is a snapshot inside a transaction,
    so the harness session that polls it must stay outside one."""
    conn = g2db.harness_conn(request)
    yield conn
    conn.close()


def blocked(harness, conn):
    wait_until_blocked(harness, conn.info.backend_pid)


def event_of(harness, mail):
    return row(harness, "outbox_events", mail.event)


def test_two_prepares_same_row(mail, runtime, harness, background):
    g = relay_dispatch(mail.relay, mail.event)
    second = runtime("nexus_mailer", autocommit=True)
    with mail.relay.transaction():
        mail.relay.execute("SELECT 1 FROM nexus.outbox_events WHERE id = %s FOR UPDATE", (mail.event,))
        a = background(prepare, mail.mailer, mail.event, g, "a")
        b = background(prepare, second, mail.event, g, "b")
        blocked(harness, mail.mailer)
        blocked(harness, second)
    assert sorted((a.result(10)["status"], b.result(10)["status"])) == ["busy", "prepared"]
    assert event_of(harness, mail)["mail_lease_generation"] == 1


def test_redispatch_before_prepare(mail, harness, background):
    g = relay_dispatch(mail.relay, mail.event)
    backdate(harness, "outbox_events", mail.event, dispatched_at=OLD)
    with mail.relay.transaction():
        assert relay_redispatch(mail.relay, mail.event) == g + 1  # uncommitted
        f = background(prepare, mail.mailer, mail.event, g)
        blocked(harness, mail.mailer)
    assert f.result(10)["status"] == "skip"
    ev = event_of(harness, mail)
    assert (ev["dispatch_generation"], ev["mail_lease_generation"]) == (g + 1, 0)


def test_prepare_before_redispatch(mail, harness):
    g = relay_dispatch(mail.relay, mail.event)
    backdate(harness, "outbox_events", mail.event, dispatched_at=OLD)
    with mail.mailer.transaction():
        assert prepare(mail.mailer, mail.event, g)["status"] == "prepared"  # uncommitted
        assert relay_redispatch(mail.relay, mail.event) is None  # row locked: SKIP LOCKED
    assert relay_redispatch(mail.relay, mail.event) is None  # committed: live lease
    ev = event_of(harness, mail)
    assert (ev["dispatch_generation"], ev["mail_lease_generation"]) == (g, 1)


def test_redispatch_resets_dispatched_at(mail, harness):
    relay_dispatch(mail.relay, mail.event)
    for n in range(1, 9):
        backdate(harness, "outbox_events", mail.event, dispatched_at=OLD)
        assert relay_redispatch(mail.relay, mail.event) == n + 1
        assert relay_redispatch(mail.relay, mail.event) is None  # the next sweep leaves it alone
    backdate(harness, "outbox_events", mail.event, dispatched_at=OLD)
    assert relay_redispatch(mail.relay, mail.event) is None
    assert event_of(harness, mail)["attempts"] == 8


def test_late_old_message(mail, harness):
    g = relay_dispatch(mail.relay, mail.event)
    backdate(harness, "outbox_events", mail.event, dispatched_at=OLD)
    assert relay_redispatch(mail.relay, mail.event) == g + 1
    assert prepare(mail.mailer, mail.event, g)["status"] == "skip"
    assert event_of(harness, mail)["mail_lease_generation"] == 0
    assert prepare(mail.mailer, mail.event, g + 1)["status"] == "prepared"


def test_supersede_during_record_token(mail, harness, background):
    g = mail.prepared()
    with mail.app.transaction():
        assert seed.update(mail.app, "auth_tokens", mail.token, superseded_at=Raw("now()")) == 1
        f = background(record, mail.mailer, mail.event, g, h("a"))
        blocked(harness, mail.mailer)
        # the function holds the event while it waits for the token
        assert mail.relay.execute("SELECT 1 FROM nexus.outbox_events WHERE id = %s FOR UPDATE SKIP LOCKED",
                                  (mail.event,)).fetchone() is None
    assert f.result(10) == "skip"
    assert row(harness, "auth_tokens", mail.token)["token_hash"] is None
    assert event_of(harness, mail)["mail_send_generations"] == []


@pytest.mark.parametrize("blocker_changes_row", [False, True])
def test_reclaim_during_record_token(mail, runtime, harness, background, blocker_changes_row):
    """A's lease runs out while it waits for the token; B reclaims. The unchanged-row case matters: PostgreSQL
    does not evaluate a waiting UPDATE's conditions again when the lock holder changed nothing."""
    g = mail.prepared()
    second = runtime("nexus_mailer", autocommit=True)
    # The role's own lock_timeout would end A's wait before the lease does. The mailer may change it, so the
    # function must be right without it.
    mail.mailer.execute("SET lock_timeout = 0")
    backdate(harness, "outbox_events", mail.event, mail_lease_until=ahead("2 seconds"))
    with mail.app.transaction():
        if blocker_changes_row:
            mail.app.execute("UPDATE nexus.auth_tokens SET superseded_at = NULL WHERE id = %s", (mail.token,))
        else:
            mail.app.execute("SELECT id FROM nexus.auth_tokens WHERE id = %s FOR UPDATE", (mail.token,))
        a = background(record, mail.mailer, mail.event, g, h("a"))
        blocked(harness, mail.mailer)
        assert prepare(second, mail.event, 1, "b")["status"] == "busy"  # still live
        while not harness.execute("SELECT mail_lease_until <= clock_timestamp() FROM nexus.outbox_events "
                                  "WHERE id = %s", (mail.event,)).fetchone()[0]:
            time.sleep(0.05)
        b = background(prepare, second, mail.event, 1, "b")
        blocked(harness, second)  # expired, but A still holds the event row
    assert a.result(10) == "stale"
    r = b.result(10)
    assert (r["status"], r["lease_generation"]) == ("prepared", g + 1)
    assert row(harness, "auth_tokens", mail.token)["token_hash"] is None
    assert event_of(harness, mail)["mail_send_generations"] == []
    assert record(second, mail.event, g + 1, h("a")) == "send"


@pytest.mark.parametrize("table", ["auth_tokens", "invitations"])
def test_record_expiry_is_checked_after_the_wait(mail, harness, operator, background, table):
    """The record expires while mail_record_token waits for its row, and the lock holder changes nothing."""
    if table == "auth_tokens":
        e, rec, col = mail.event, mail.token, "expires_at"
    else:
        t = seed.tenant(mail.app)
        with seed.with_tenant(mail.app, t, mail.user):
            e = seed.event(mail.app, "tenant_invitation", t)
            rec = seed.invitation(mail.app, t, mail.user, e)
        col = "token_expires_at"
    g = mail.prepared(e)
    mail.mailer.execute("SET lock_timeout = 0")
    backdate(harness, table, rec, **{col: ahead("2 seconds")})
    with operator.transaction():
        operator.execute(f"SELECT 1 FROM nexus.{table} WHERE id = %s FOR UPDATE", (rec,))
        f = background(record, mail.mailer, e, g, h("a"))
        blocked(harness, mail.mailer)
        while not harness.execute(f"SELECT {col} <= clock_timestamp() FROM nexus.{table} WHERE id = %s",
                                  (rec,)).fetchone()[0]:
            time.sleep(0.05)
    assert f.result(10) == "skip"
    assert row(harness, table, rec)["token_hash"] is None
    assert row(harness, "outbox_events", e)["mail_send_generations"] == []


def _runbook(conn, mail):
    """Operator cancellation (ADR-005 s2.8.6.4 lock order): the event first, then its record."""
    with conn.transaction():
        conn.execute("UPDATE nexus.outbox_events SET mail_completed_at = clock_timestamp(), "
                     "mail_outcome = 'cancelled' WHERE id = %s AND mail_completed_at IS NULL", (mail.event,))
        yield
        conn.execute("UPDATE nexus.auth_tokens SET superseded_at = clock_timestamp() WHERE id = %s", (mail.token,))


def test_runbook_before_record_token(mail, harness, operator, background):
    g = mail.prepared()
    for _ in _runbook(operator, mail):
        f = background(record, mail.mailer, mail.event, g, h("a"))
        blocked(harness, mail.mailer)
    assert f.result(10) == "stale"
    assert row(harness, "auth_tokens", mail.token)["token_hash"] is None


def test_record_token_before_runbook(mail, harness, operator, background):
    g = mail.prepared()
    with mail.app.transaction():
        mail.app.execute("SELECT id FROM nexus.auth_tokens WHERE id = %s FOR UPDATE", (mail.token,))
        f = background(record, mail.mailer, mail.event, g, h("a"))
        blocked(harness, mail.mailer)
        r = background(lambda: list(_runbook(operator, mail)))
        blocked(harness, operator)
    assert f.result(10) == "send"
    r.result(10)  # no deadlock: both take the event first
    ev, tok = event_of(harness, mail), row(harness, "auth_tokens", mail.token)
    assert ev["mail_outcome"] == "cancelled" and tok["superseded_at"] is not None and bytes(tok["token_hash"]) == h("a")
    assert mark_sent(mail.mailer, mail.event, g) == "already_recorded_other"


def test_crash_after_record_before_send(mail, runtime, harness):
    g = mail.prepared()
    assert record(mail.mailer, mail.event, g, h("a")) == "send"
    harness.execute("SELECT pg_terminate_backend(%s, 5000)", (mail.mailer.info.backend_pid,))
    with pytest.raises(psycopg.OperationalError):
        mail.mailer.execute("SELECT 1")
    second = runtime("nexus_mailer", autocommit=True)
    assert prepare(second, mail.event, 1, "b")["status"] == "busy"  # until the lease runs out
    backdate(harness, "outbox_events", mail.event, mail_lease_until=Raw("clock_timestamp()"))
    r = prepare(second, mail.event, 1, "b")
    assert (r["lease_generation"], r["subject_id"]) == (g + 1, mail.token)
    assert record(second, mail.event, g + 1, h("other")) == "mismatch"
    assert record(second, mail.event, g + 1, h("a")) == "send"
    assert event_of(harness, mail)["mail_send_generations"] == [g, g + 1]
    assert harness.execute("SELECT count(*), count(token_hash) FROM nexus.auth_tokens").fetchone() == (1, 1)


def test_crash_inside_prepare_leaves_nothing(mail, runtime, harness):
    """A backend that dies before commit leaves no lease."""
    g = relay_dispatch(mail.relay, mail.event)
    mail.mailer.execute("BEGIN")
    assert prepare(mail.mailer, mail.event, g)["status"] == "prepared"
    harness.execute("SELECT pg_terminate_backend(%s, 5000)", (mail.mailer.info.backend_pid,))
    assert event_of(harness, mail)["mail_lease_generation"] == 0
    assert prepare(runtime("nexus_mailer", autocommit=True), mail.event, g)["status"] == "prepared"


def test_consume_expiry_is_checked_after_the_wait(mail, harness, operator, background):
    """The token expires while auth_consume_token waits for its row."""
    g = mail.prepared()
    assert record(mail.mailer, mail.event, g, h("a")) == "send"
    backdate(harness, "auth_tokens", mail.token, expires_at=ahead("2 seconds"))
    with operator.transaction():
        operator.execute("SELECT 1 FROM nexus.auth_tokens WHERE id = %s FOR UPDATE", (mail.token,))
        f = background(lambda: mail.app.execute(
            "SELECT * FROM nexus.auth_consume_token('email_verification', %s)", (h("a"),)).fetchone()[0])
        blocked(harness, mail.app)
        while not harness.execute("SELECT expires_at <= clock_timestamp() FROM nexus.auth_tokens WHERE id = %s",
                                  (mail.token,)).fetchone()[0]:
            time.sleep(0.05)
    assert f.result(10) is None
    assert row(harness, "auth_tokens", mail.token)["consumed_at"] is None


def test_rollback_of_app_transaction_with_outbox(mail):
    with mail.app.transaction(force_rollback=True):
        e = seed.event(mail.app)
    rows = {r[0] for r in mail.relay.execute("SELECT id FROM nexus.outbox_events").fetchall()}
    assert e not in rows and rows == {mail.event}
