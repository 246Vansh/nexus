"""Row builders for the guard, RLS and function tests. No pytest imports, no connection handling."""
import hashlib
import uuid
from contextlib import contextmanager

from psycopg import sql
from psycopg.types.json import Jsonb


def h(text: str) -> bytes:
    """A fixed 32-byte token hash."""
    return hashlib.sha256(text.encode()).digest()


class Raw(str):
    """A column value that is a SQL expression, not a parameter."""


def _value(v):
    return sql.SQL(v) if isinstance(v, Raw) else sql.Placeholder()


def _params(cols):
    return [Jsonb(v) if isinstance(v, dict) else v for v in cols.values() if not isinstance(v, Raw)]


def insert(conn, table: str, **cols) -> uuid.UUID:
    """INSERT one row without RETURNING (nexus_app may not read every table); returns its id."""
    cols.setdefault("id", uuid.uuid4())
    conn.execute(sql.SQL("INSERT INTO nexus.{} ({}) VALUES ({})").format(
        sql.Identifier(table), sql.SQL(", ").join(map(sql.Identifier, cols)),
        sql.SQL(", ").join(map(_value, cols.values()))), _params(cols))
    return cols["id"]


def update(conn, table: str, row_id, **cols) -> int:
    """UPDATE one row by id; returns the number of rows changed."""
    sets = sql.SQL(", ").join(sql.SQL("{} = {}").format(sql.Identifier(c), _value(v)) for c, v in cols.items())
    return conn.execute(sql.SQL("UPDATE nexus.{} SET {} WHERE id = %s").format(sql.Identifier(table), sets),
                        [*_params(cols), row_id]).rowcount


def delete(conn, table: str, row_id) -> int:
    return conn.execute(sql.SQL("DELETE FROM nexus.{} WHERE id = %s").format(sql.Identifier(table)),
                        (row_id,)).rowcount


def ago(interval: str) -> Raw:
    return Raw(f"clock_timestamp() - interval '{interval}'")


def ahead(interval: str) -> Raw:
    return Raw(f"clock_timestamp() + interval '{interval}'")


def tenant(conn, **kw):
    tid = kw.pop("id", None) or uuid.uuid4()
    return insert(conn, "tenants", **{"id": tid, "slug": f"t-{tid.hex[:12]}", "name": "Tenant", "status": "active",
                                      "updated_at": Raw("now()"), **kw})


def user(conn, **kw):
    uid = kw.pop("id", None) or uuid.uuid4()
    return insert(conn, "users", **{"id": uid, "email": f"{uid.hex[:12]}@example.test", "display_name": "User",
                                    "status": "active", **kw})


def credential(conn, user_id, **kw):
    return insert(conn, "user_credentials", **{"user_id": user_id, "kind": "password", "secret_hash": "x", **kw})


def session(conn, user_id, **kw):
    sid = uuid.uuid4()
    return insert(conn, "sessions", **{
        "id": sid, "user_id": user_id, "token_hash": h(sid.hex), "last_seen_at": Raw("now()"),
        "idle_expires_at": ahead("1 hour"), "absolute_expires_at": ahead("1 day"), "auth_methods": ["password"], **kw})


def event(conn, event_type="email_verification", tenant_id=None, **kw):
    return insert(conn, "outbox_events", **{"tenant_id": tenant_id, "event_type": event_type, "payload": {}, **kw})


def token(conn, user_id, event_id=None, purpose="email_verification", **kw):
    return insert(conn, "auth_tokens", **{
        "user_id": user_id, "purpose": purpose, "outbox_event_id": event_id or uuid.uuid4(), "key_id": "k1",
        "expires_at": ahead("1 hour"), **kw})


def membership(conn, tenant_id, user_id, **kw):
    return insert(conn, "tenant_memberships", **{"tenant_id": tenant_id, "user_id": user_id, "role": "member",
                                                 "status": "active", "joined_at": Raw("now()"), **kw})


def invitation(conn, tenant_id, invited_by, event_id=None, **kw):
    """With event_id: in the 'being sent' state (the three send fields set)."""
    iid = uuid.uuid4()
    send = {} if event_id is None else {"current_send_event_id": event_id, "token_key_id": "k1",
                                        "token_expires_at": ahead("1 day")}
    return insert(conn, "invitations", **{
        "id": iid, "tenant_id": tenant_id, "email": f"{iid.hex[:12]}@example.test", "role": "member",
        "invited_by_user_id": invited_by, "expires_at": ahead("1 day"), **send, **kw})


def task(conn, tenant_id, title="task", **kw):
    return insert(conn, "tasks", **{"tenant_id": tenant_id, "title": title, **kw})


@contextmanager
def with_tenant(conn, tenant_id, user_id):
    """One transaction under a tenant and user context, set as ADR-005 s2.2 requires (transaction-local)."""
    with conn.transaction():
        conn.execute("SELECT set_config('app.tenant_id', %s, true), set_config('app.user_id', %s, true)",
                     (str(tenant_id or ""), str(user_id or "")))
        yield conn
