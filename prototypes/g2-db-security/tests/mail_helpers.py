"""Relay and mailer calls for the function and interleaving tests (parent plan Tasks 6-8)."""
from psycopg.rows import dict_row

import seed

PREPARE = "SELECT * FROM nexus.mail_prepare(%s, %s, %s)"


def relay_dispatch(relay, event_id) -> int:
    """First dispatch (T2), as nexus_outbox_relay. Returns the new dispatch_generation."""
    return relay.execute(
        "UPDATE nexus.outbox_events SET dispatched_at = clock_timestamp(), "
        "dispatch_generation = dispatch_generation + 1 WHERE id = %s AND dispatched_at IS NULL "
        "RETURNING dispatch_generation", (event_id,)).fetchone()[0]


def relay_redispatch(relay, event_id, interval="5 minutes"):
    """The sweep for one event (ADR-005 s2.8.4.3, s2.8.6.4): conditions are checked on the locked row, in the
    transaction that increments the generation. Returns the new generation, or None."""
    with relay.transaction():
        if relay.execute(
                "SELECT 1 FROM nexus.outbox_events WHERE id = %s AND mail_completed_at IS NULL "
                "AND (mail_lease_until IS NULL OR mail_lease_until <= clock_timestamp()) "
                "AND dispatched_at <= clock_timestamp() - %s::interval "
                "AND created_at > clock_timestamp() - interval '24 hours' AND attempts < 8 "
                "FOR UPDATE SKIP LOCKED", (event_id, interval)).fetchone() is None:
            return None
        return relay.execute(
            "UPDATE nexus.outbox_events SET dispatched_at = clock_timestamp(), attempts = attempts + 1, "
            "dispatch_generation = dispatch_generation + 1 WHERE id = %s RETURNING dispatch_generation",
            (event_id,)).fetchone()[0]


def prepare(mailer, event_id, generation, worker="w1") -> dict:
    with mailer.cursor(row_factory=dict_row) as cur:
        return cur.execute(PREPARE, (event_id, generation, worker)).fetchone()


def record(mailer, event_id, lease, token_hash, key="k1") -> str:
    return mailer.execute("SELECT * FROM nexus.mail_record_token(%s, %s, %s, %s)",
                          (event_id, lease, token_hash, key)).fetchone()[0]


def mark_sent(mailer, event_id, lease, message_id="msg-1") -> str:
    return mailer.execute("SELECT * FROM nexus.mail_mark_sent(%s, %s, %s)",
                          (event_id, lease, message_id)).fetchone()[0]


def row(harness, table, row_id) -> dict:
    with harness.cursor(row_factory=dict_row) as cur:
        return cur.execute(f"SELECT * FROM nexus.{table} WHERE id = %s", (row_id,)).fetchone()


def backdate(harness, table, row_id, **cols):
    """Superuser setup only: age a row in ways the guards refuse (expired lease, old dispatch), in one
    transaction that leaves the guard ENABLE ALWAYS again."""
    trigger = f"zz_guard_{table}"
    with harness.transaction():
        harness.execute(f"ALTER TABLE nexus.{table} DISABLE TRIGGER {trigger}")
        assert seed.update(harness, table, row_id, **cols) == 1
        harness.execute(f"ALTER TABLE nexus.{table} ENABLE ALWAYS TRIGGER {trigger}")


class Mail:
    """One user with a token-bearing event, plus a connection per runtime role (all autocommit)."""

    def __init__(self, runtime, purpose="email_verification"):
        self.app = runtime("nexus_app", autocommit=True)
        self.relay = runtime("nexus_outbox_relay", autocommit=True)
        self.mailer = runtime("nexus_mailer", autocommit=True)
        self.user = seed.user(self.app)
        self.event, self.token = self.new_token(purpose)

    def new_token(self, purpose="email_verification", **kw):
        with self.app.transaction():
            e = seed.event(self.app, purpose)
            return e, seed.token(self.app, self.user, e, purpose, **kw)

    def prepared(self, event=None) -> int:
        """Dispatch and prepare; returns the lease generation."""
        e = event or self.event
        r = prepare(self.mailer, e, relay_dispatch(self.relay, e))
        assert r["status"] == "prepared"
        return r["lease_generation"]
