"""The three mail functions (parent plan Task 6; ADR-005 s2.8.3-s2.8.5, s2.8.8.1). Calls run as nexus_mailer
with autocommit. Tests marked privileged_harness use the superuser only to read state, to age rows or to
SET ROLE to a NOLOGIN owner.
"""
import uuid

import psycopg
import pytest
import yaml

import g2db
import seed
from mail_helpers import Mail, backdate, mark_sent, prepare, record, relay_dispatch, relay_redispatch, row
from seed import Raw, ago, h, with_tenant

SPEC = yaml.safe_load((g2db.ROOT / "spec" / "privileges.yaml").read_text(encoding="utf-8"))
FUNCTIONS = {"mail_prepare": ("uuid, bigint, text", "nexus_mail_prepare_owner"),
             "mail_record_token": ("uuid, bigint, bytea, text", "nexus_mail_token_owner"),
             "mail_mark_sent": ("uuid, bigint, text", "nexus_mail_complete_owner")}
OWNERS = [o for _, o in FUNCTIONS.values()]
NULLS = {"mail_prepare": "NULL, NULL, NULL", "mail_record_token": "NULL, NULL, NULL, NULL",
         "mail_mark_sent": "NULL, NULL, NULL"}
harnessed = pytest.mark.privileged_harness


@pytest.fixture
def mail(clean, runtime):
    return Mail(runtime)


def only_status(r, status):
    return r["status"] == status and all(v is None for k, v in r.items() if k != "status")


# ---------------------------------------------------------------- catalog and privileges

def test_function_ownership_and_execute(migrator, runtime):
    for name, (args, owner) in FUNCTIONS.items():
        sig = f"nexus.{name}({args})"
        assert migrator.execute(
            "SELECT pg_get_userbyid(proowner)::text, prosecdef, proconfig, provolatile::text, proisstrict "
            "FROM pg_proc WHERE oid = to_regprocedure(%s)", (sig,)).fetchone() == (
                owner, True, ["search_path=pg_catalog, pg_temp"], "v", False), sig
        for role in g2db.ALL_ROLES:
            (ok,) = migrator.execute("SELECT has_function_privilege(%s, %s, 'EXECUTE')", (role, sig)).fetchone()
            assert ok is (role in ("nexus_mailer", owner)), (role, sig)
    migrator.rollback()
    for role in ("nexus_app", "nexus_outbox_relay"):
        conn = runtime(role, autocommit=True)
        for name in FUNCTIONS:
            with pytest.raises(psycopg.errors.InsufficientPrivilege, match="permission denied for function"):
                conn.execute(f"SELECT * FROM nexus.{name}({NULLS[name]})")


def test_owner_privileges_exact(migrator):
    for table, t in SPEC["tables"].items():
        for owner in OWNERS:
            want = t["grants"].get(owner, {})
            for op in ("SELECT", "UPDATE", "INSERT", "REFERENCES"):
                cols = set(want.get(op, {}).get("columns", ()))
                got = {c for c in t["columns"] if migrator.execute(
                    "SELECT has_column_privilege(%s, %s, %s, %s)", (owner, table, c, op)).fetchone()[0]}
                assert got == cols, (owner, table, op)
            for op in ("SELECT", "UPDATE", "INSERT", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER"):
                (ok,) = migrator.execute("SELECT has_table_privilege(%s, %s, %s)", (owner, table, op)).fetchone()
                assert ok is False, (owner, table, op)
    migrator.rollback()


@harnessed
def test_cross_function_isolation(mail, harness):
    cases = {
        "nexus_mail_prepare_owner": [
            "UPDATE nexus.auth_tokens SET token_hash = NULL", "SELECT token_hash FROM nexus.auth_tokens",
            "UPDATE nexus.invitations SET token_hash = NULL", "SELECT token_hash FROM nexus.invitations",
            "UPDATE nexus.outbox_events SET mail_send_generations = '{}'",
            "UPDATE nexus.outbox_events SET dispatched_at = now()", "SELECT payload FROM nexus.outbox_events"],
        "nexus_mail_token_owner": [
            "UPDATE nexus.outbox_events SET mail_lease_generation = 1",
            "UPDATE nexus.outbox_events SET mail_lease_until = now()",
            "UPDATE nexus.outbox_events SET mail_completed_at = now()", "SELECT email FROM nexus.users",
            "SELECT email FROM nexus.invitations", "UPDATE nexus.auth_tokens SET consumed_at = now()"],
        "nexus_mail_complete_owner": [
            "SELECT token_hash FROM nexus.auth_tokens", "SELECT token_hash FROM nexus.invitations",
            "UPDATE nexus.auth_tokens SET token_hash = NULL", "SELECT email FROM nexus.users",
            "UPDATE nexus.outbox_events SET mail_lease_until = now()"]}
    for owner, stmts in cases.items():
        for stmt in stmts:
            with pytest.raises(psycopg.errors.InsufficientPrivilege, match="permission denied"), harness.transaction():
                harness.execute(f"SET LOCAL ROLE {owner}")
                harness.execute(stmt)


def test_mailer_has_no_table_access(mail):
    for table in SPEC["tables"]:
        for stmt in (f"SELECT 1 FROM {table}", f"DELETE FROM {table}", f"INSERT INTO {table} DEFAULT VALUES"):
            with pytest.raises(psycopg.errors.InsufficientPrivilege, match="permission denied"):
                mail.mailer.execute(stmt)


# ---------------------------------------------------------------- mail_prepare

@harnessed
def test_prepare_requires_relay_dispatch(mail, harness):
    def lease():
        return row(harness, "outbox_events", mail.event)["mail_lease_generation"]
    for g in (0, 1):
        assert only_status(prepare(mail.mailer, mail.event, g), "skip")
    assert lease() == 0
    g = relay_dispatch(mail.relay, mail.event)
    for wrong in (g - 1, g + 1):
        assert only_status(prepare(mail.mailer, mail.event, wrong), "skip")
    assert only_status(prepare(mail.mailer, uuid.uuid4(), g), "skip") and lease() == 0
    r = prepare(mail.mailer, mail.event, g)
    tok, usr = row(harness, "auth_tokens", mail.token), row(harness, "users", mail.user)
    assert 25 < r.pop("lease_seconds_remaining") <= 30
    assert r == {"status": "prepared", "lease_generation": 1, "purpose": "email_verification",
                 "recipient_email": usr["email"], "recipient_display_name": usr["display_name"], "tenant_id": None,
                 "user_id": mail.user, "subject_id": mail.token, "key_id": "k1", "expires_at": tok["expires_at"],
                 "tenant_name": None, "inviter_display_name": None, "invited_role": None}


@harnessed
def test_prepare_ignores_business_event(mail, harness):
    t = seed.tenant(mail.app)
    with with_tenant(mail.app, t, mail.user):
        e = seed.event(mail.app, "task.created", t)
    g = relay_dispatch(mail.relay, e)
    assert only_status(prepare(mail.mailer, e, g), "skip")
    assert (record(mail.mailer, e, 0, h("x")), mark_sent(mail.mailer, e, 0)) == ("stale", "rejected")
    assert row(harness, "outbox_events", e)["mail_lease_generation"] == 0


@harnessed
def test_prepare_outside_delivery_window(mail, harness):
    g = relay_dispatch(mail.relay, mail.event)
    backdate(harness, "outbox_events", mail.event, created_at=ago("24 hours"))
    assert only_status(prepare(mail.mailer, mail.event, g), "skip")
    assert row(harness, "outbox_events", mail.event)["mail_lease_generation"] == 0


@harnessed
def test_prepare_closes_event_of_invalid_record(mail, harness):
    for change in ({"superseded_at": Raw("now()")}, {"expires_at": ago("1 second")}, {"consumed_at": Raw("now()")}):
        e, tok = mail.new_token()
        backdate(harness, "auth_tokens", tok, created_at=ago("1 hour"), **change)
        g = relay_dispatch(mail.relay, e)
        assert only_status(prepare(mail.mailer, e, g), "skip"), change
        ev = row(harness, "outbox_events", e)
        assert (ev["mail_outcome"], ev["mail_completed_generation"]) == ("skipped", 1) and ev["mail_completed_at"]
        assert only_status(prepare(mail.mailer, e, g), "skip")
    orphan = seed.event(mail.app)  # no linked record at all
    assert only_status(prepare(mail.mailer, orphan, relay_dispatch(mail.relay, orphan)), "skip")
    assert row(harness, "outbox_events", orphan)["mail_outcome"] == "skipped"


@harnessed
def test_prepare_called_once_per_call_form(mail, harness):
    g = relay_dispatch(mail.relay, mail.event)
    assert prepare(mail.mailer, mail.event, g)["status"] == "prepared"
    assert row(harness, "outbox_events", mail.event)["mail_lease_generation"] == 1
    # The forbidden form runs the function once per output column. The live lease makes every call after the
    # first 'busy', so the hazard shows as a torn result: 'prepared' without any of its other fields.
    e, _ = mail.new_token()
    g = relay_dispatch(mail.relay, e)
    r = mail.mailer.execute("SELECT (nexus.mail_prepare(%s, %s, 'w')).*", (e, g)).fetchone()
    assert r[0] == "prepared" and all(v is None for v in r[1:])


@harnessed
def test_busy_and_lease_boundary_is_expired(mail, harness):
    g = relay_dispatch(mail.relay, mail.event)
    assert prepare(mail.mailer, mail.event, g, "w1")["status"] == "prepared"
    assert only_status(prepare(mail.mailer, mail.event, g, "w2"), "busy")
    assert only_status(prepare(mail.mailer, mail.event, g + 1, "w2"), "skip")  # busy only for the current dispatch
    backdate(harness, "outbox_events", mail.event, mail_lease_until=Raw("clock_timestamp()"))
    r = prepare(mail.mailer, mail.event, g, "w2")  # at or after mail_lease_until: expired
    assert (r["status"], r["lease_generation"]) == ("prepared", 2)
    assert row(harness, "outbox_events", mail.event)["mail_lease_holder"] == "w2"


# ---------------------------------------------------------------- mail_record_token

@harnessed
def test_record_token_flow(mail, harness):
    g = mail.prepared()

    def state():
        return row(harness, "auth_tokens", mail.token), row(harness, "outbox_events", mail.event)
    before = state()
    for args, want in (((g + 1, h("a")), "stale"), ((g - 1, h("a")), "stale"), ((g, h("a"), "k2"), "mismatch"),
                       ((g, b"short"), "mismatch"), ((g, b""), "mismatch")):
        assert record(mail.mailer, mail.event, *args) == want, args
        assert state() == before, args
    assert record(mail.mailer, mail.event, g, h("a")) == "send"
    sent = state()
    assert bytes(sent[0]["token_hash"]) == h("a") and sent[1]["mail_send_generations"] == [g]
    assert record(mail.mailer, mail.event, g, h("a")) == "send"
    assert record(mail.mailer, mail.event, g, h("b")) == "mismatch"
    assert state() == sent


@harnessed
def test_record_token_invalid_record_or_lease(mail, harness):
    g = mail.prepared()
    assert seed.update(mail.app, "auth_tokens", mail.token, superseded_at=Raw("now()")) == 1
    assert record(mail.mailer, mail.event, g, h("a")) == "skip"
    e, tok = mail.new_token()
    g = mail.prepared(e)
    backdate(harness, "auth_tokens", tok, purpose="password_reset")  # event and record purposes differ
    assert record(mail.mailer, e, g, h("b")) == "skip"
    e2, tok2 = mail.new_token()
    g = mail.prepared(e2)
    backdate(harness, "outbox_events", e2, mail_lease_until=Raw("clock_timestamp()"))
    assert record(mail.mailer, e2, g, h("c")) == "stale"
    for t in (mail.token, tok, tok2):
        assert row(harness, "auth_tokens", t)["token_hash"] is None
    for ev in (mail.event, e, e2):
        assert row(harness, "outbox_events", ev)["mail_send_generations"] == []


def _invited(mail):
    """(event, invitation) being sent, in a new tenant."""
    t = seed.tenant(mail.app)
    with with_tenant(mail.app, t, mail.user):
        e = seed.event(mail.app, "tenant_invitation", t)
        return e, seed.invitation(mail.app, t, mail.user, e)


INVALID = [("invitations", {"accepted_at": Raw("now()")}), ("invitations", {"revoked_at": Raw("now()")}),
           ("invitations", {"expires_at": ago("1 second")}), ("invitations", {"token_expires_at": ago("1 second")}),
           ("auth_tokens", {"consumed_at": Raw("now()")}), ("auth_tokens", {"superseded_at": Raw("now()")}),
           ("auth_tokens", {"created_at": ago("1 hour"), "expires_at": ago("1 second")}),
           ("auth_tokens", {"purpose": "password_reset"})]


@harnessed
@pytest.mark.parametrize("table, change", INVALID)
@pytest.mark.parametrize("when", ["before prepare", "before record"])
def test_invalid_record_is_never_mailed(mail, harness, table, change, when):
    e, rec = _invited(mail) if table == "invitations" else (mail.event, mail.token)
    if when == "before prepare":
        backdate(harness, table, rec, **change)
        assert only_status(prepare(mail.mailer, e, relay_dispatch(mail.relay, e)), "skip")
        assert row(harness, "outbox_events", e)["mail_outcome"] == "skipped"
    else:
        g = mail.prepared(e)
        backdate(harness, table, rec, **change)
        assert record(mail.mailer, e, g, h("a")) == "skip"
        assert row(harness, "outbox_events", e)["mail_send_generations"] == []
    assert row(harness, table, rec)["token_hash"] is None


@harnessed
def test_not_busy_outside_delivery_window(mail, harness):
    mail.prepared()
    backdate(harness, "outbox_events", mail.event, created_at=ago("24 hours"))
    assert only_status(prepare(mail.mailer, mail.event, 1, "w2"), "skip")


@harnessed
def test_record_token_attempt_limit(mail, harness):
    g = mail.prepared()
    backdate(harness, "outbox_events", mail.event, mail_send_generations=list(range(101, 109)))
    assert record(mail.mailer, mail.event, g, h("a")) == "skip"
    assert row(harness, "auth_tokens", mail.token)["token_hash"] is None


@harnessed
def test_record_token_invitation_path(mail, harness):
    app, t = mail.app, seed.tenant(mail.app, name="Acme")
    with with_tenant(app, t, mail.user):
        e1 = seed.event(app, "tenant_invitation", t)
        inv = seed.invitation(app, t, mail.user, e1, role="admin")
    r = prepare(mail.mailer, e1, relay_dispatch(mail.relay, e1))
    stored = row(harness, "invitations", inv)
    assert (r["status"], r["purpose"], r["tenant_id"], r["user_id"], r["subject_id"], r["recipient_email"],
            r["tenant_name"], r["inviter_display_name"], r["invited_role"], r["expires_at"]) == (
        "prepared", "tenant_invitation", t, None, inv, stored["email"], "Acme", "User", "admin",
        stored["token_expires_at"])
    assert record(mail.mailer, e1, r["lease_generation"], h("i1")) == "send"
    assert bytes(row(harness, "invitations", inv)["token_hash"]) == h("i1")
    with with_tenant(app, t, mail.user):  # resend: new event, hash cleared
        e2 = seed.event(app, "tenant_invitation", t)
        assert seed.update(app, "invitations", inv, token_hash=None, current_send_event_id=e2, token_key_id="k2",
                           token_expires_at=seed.ahead("2 days")) == 1
    assert record(mail.mailer, e1, r["lease_generation"], h("i1")) == "skip"
    assert row(harness, "invitations", inv)["token_hash"] is None
    g2 = mail.prepared(e2)
    assert record(mail.mailer, e2, g2, h("i2"), "k2") == "send"
    assert bytes(row(harness, "invitations", inv)["token_hash"]) == h("i2")


# ---------------------------------------------------------------- mail_mark_sent

@harnessed
def test_mark_sent_rules(mail, harness):
    g = mail.prepared()
    assert mark_sent(mail.mailer, mail.event, g) == "rejected"  # prepared, but never received 'send'
    assert record(mail.mailer, mail.event, g, h("a")) == "send"
    # the lease expires and another worker claims it; the first generation is stale but did receive 'send'
    backdate(harness, "outbox_events", mail.event, mail_lease_until=Raw("clock_timestamp()"))
    g2 = prepare(mail.mailer, mail.event, 1, "w2")["lease_generation"]
    before = row(harness, "outbox_events", mail.event)
    assert mark_sent(mail.mailer, mail.event, g2) == "rejected"
    for bad in ("", "has space", "x" * 256, "café", "line\n"):
        assert mark_sent(mail.mailer, mail.event, g, bad) == "rejected", bad
    assert row(harness, "outbox_events", mail.event) == before
    assert mark_sent(mail.mailer, mail.event, g) == "recorded"
    ev, tok = row(harness, "outbox_events", mail.event), row(harness, "auth_tokens", mail.token)
    assert (ev["mail_outcome"], ev["mail_provider_message_id"], ev["mail_completed_generation"]) == ("sent", "msg-1", g)
    for c in ("mail_lease_generation", "mail_lease_until", "mail_lease_holder", "mail_send_generations"):
        assert ev[c] == before[c], c
    assert bytes(tok["token_hash"]) == h("a") and tok["sent_at"] is not None
    assert mark_sent(mail.mailer, mail.event, g) == "already_recorded"
    assert mark_sent(mail.mailer, mail.event, g, "msg-2") == "already_recorded_other"
    assert mark_sent(mail.mailer, mail.event, g2) == "rejected"  # still never received 'send'
    assert (row(harness, "outbox_events", mail.event), row(harness, "auth_tokens", mail.token)) == (ev, tok)
    assert only_status(prepare(mail.mailer, mail.event, 1), "skip")  # completed: never prepared again


@harnessed
@pytest.mark.parametrize("col", ["superseded_at", "consumed_at"])
def test_mark_sent_after_token_ended(mail, harness, col):
    """The user may use or replace the link before the worker reports: the report is still recorded."""
    g = mail.prepared()
    assert record(mail.mailer, mail.event, g, h("a")) == "send"
    seed.update(harness, "auth_tokens", mail.token, **{col: Raw("now()")})
    assert mark_sent(mail.mailer, mail.event, g) == "recorded"
    assert row(harness, "auth_tokens", mail.token)["sent_at"] is not None


@harnessed
def test_two_invitations_sharing_an_event_store_nothing(mail, harness):
    """current_send_event_id has no unique constraint. If two rows name one event, recording fails as a whole."""
    app, t = mail.app, seed.tenant(mail.app)
    with with_tenant(app, t, mail.user):
        e = seed.event(app, "tenant_invitation", t)
        for _ in range(2):
            seed.invitation(app, t, mail.user, e)
    g = mail.prepared(e)
    with pytest.raises(psycopg.errors.UniqueViolation):
        record(mail.mailer, e, g, h("a"))
    assert harness.execute("SELECT count(token_hash) FROM nexus.invitations").fetchone() == (0,)
    assert row(harness, "outbox_events", e)["mail_send_generations"] == []


# ---------------------------------------------------------------- arguments, transactions

@harnessed
def test_null_arguments_uniform(mail, harness):
    g = mail.prepared()
    before = row(harness, "outbox_events", mail.event), row(harness, "auth_tokens", mail.token)
    for fn, args in ((prepare, [mail.event, 1, "w"]), (record, [mail.event, g, h("a"), "k1"]),
                     (mark_sent, [mail.event, g, "m"])):
        for i in range(len(args)):
            r = fn(mail.mailer, *[None if j == i else a for j, a in enumerate(args)])
            assert only_status(r, "skip") if fn is prepare else r == {record: "stale", mark_sent: "rejected"}[fn]
    assert (row(harness, "outbox_events", mail.event), row(harness, "auth_tokens", mail.token)) == before


@harnessed
def test_mailer_connection_is_autocommit(mail, harness):
    assert mail.mailer.autocommit is True
    g = mail.prepared()
    with mail.mailer.transaction():  # the documented misuse: an outer transaction hides the hash until commit
        assert record(mail.mailer, mail.event, g, h("a")) == "send"
        assert row(harness, "auth_tokens", mail.token)["token_hash"] is None
    assert bytes(row(harness, "auth_tokens", mail.token)["token_hash"]) == h("a")


@harnessed
def test_relay_sweep_helper(mail, harness):
    """The test relay follows the sweep rules the interleaving tests rely on."""
    assert relay_redispatch(mail.relay, mail.event) is None  # never dispatched
    relay_dispatch(mail.relay, mail.event)
    assert relay_redispatch(mail.relay, mail.event) is None  # too recent
    backdate(harness, "outbox_events", mail.event, dispatched_at=ago("6 minutes"))
    assert relay_redispatch(mail.relay, mail.event) == 2
    assert only_status(prepare(mail.mailer, mail.event, 1), "skip")
