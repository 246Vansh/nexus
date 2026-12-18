"""Connection helpers for the G2 prototype tests and scripts."""
import time
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parent.parent
HOST, PORT, DBNAME = "127.0.0.1", 55432, "nexus_g2"

RUNTIME_ROLES = ("nexus_app", "nexus_outbox_relay", "nexus_mailer")
LOGIN_ROLES = RUNTIME_ROLES + ("nexus_migrator",)
OWNER_ROLES = (
    "nexus_invitation_lookup",
    "nexus_mail_prepare_owner",
    "nexus_mail_token_owner",
    "nexus_mail_complete_owner",
    "nexus_token_consume_owner",
)
ALL_ROLES = LOGIN_ROLES + OWNER_ROLES


_gate_open: bool | None = None  # None: not enforced (scripts); set by tests/conftest.py under pytest


def set_gate(allowed: bool | None) -> None:
    global _gate_open
    _gate_open = allowed


def load_env() -> dict[str, str]:
    env: dict[str, str] = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    return env


def password_for(role: str) -> str:
    return load_env()[f"{role.upper()}_PASSWORD"]


def admin_conn(
    dbname: str = "postgres", autocommit: bool = True, application_name: str = "g2-harness"
) -> psycopg.Connection:
    """Cluster-admin connection: bootstrap, DB setup/teardown, privileged_harness only.

    Under pytest the gate (set by conftest per test item) must be open, i.e. the running
    test carries privileged_harness. Scripts outside pytest never set the gate.
    """
    if _gate_open is False:
        raise RuntimeError("admin_conn requires @pytest.mark.privileged_harness")
    return psycopg.connect(
        host=HOST, port=PORT, dbname=dbname, user="postgres",
        password=load_env()["POSTGRES_PASSWORD"], autocommit=autocommit,
        application_name=application_name,
    )


def runtime_conn(role: str, autocommit: bool = False) -> psycopg.Connection:
    if role not in RUNTIME_ROLES:
        raise ValueError(f"runtime_conn refuses {role!r}; allowed: {RUNTIME_ROLES}")
    conn = psycopg.connect(
        host=HOST, port=PORT, dbname=DBNAME, user=role,
        password=password_for(role), autocommit=autocommit,
        application_name="g2-runtime",
    )
    try:
        row = conn.execute(
            "SELECT current_user, r.rolsuper FROM pg_roles r WHERE r.rolname = current_user"
        ).fetchone()
        if row is None or row[0] != role:
            raise RuntimeError(f"runtime_conn: current_user mismatch for {role!r}")
        if row[1] is not False:
            raise RuntimeError(f"runtime_conn: {role!r} is superuser")
        conn.rollback()
    except BaseException:
        conn.close()
        raise
    return conn


def migrator_conn(autocommit: bool = False) -> psycopg.Connection:
    return psycopg.connect(
        host=HOST, port=PORT, dbname=DBNAME, user="nexus_migrator",
        password=password_for("nexus_migrator"), autocommit=autocommit,
        application_name="g2-migrator",
    )


def harness_conn(request) -> psycopg.Connection:
    """Cluster-admin connection in nexus_g2; only for tests marked privileged_harness."""
    if request.node.get_closest_marker("privileged_harness") is None:
        raise RuntimeError("harness_conn requires @pytest.mark.privileged_harness")
    return admin_conn(DBNAME, autocommit=True)


def wait_until_blocked(harness: psycopg.Connection, pid: int, timeout: float = 10.0) -> None:
    """Poll (on the caller's harness connection) until backend `pid` waits on a heavyweight lock."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        row = harness.execute(
            "SELECT 1 FROM pg_stat_activity a JOIN pg_locks l ON l.pid = a.pid AND NOT l.granted "
            "WHERE a.pid = %s AND a.wait_event_type = 'Lock'",
            (pid,),
        ).fetchone()
        if row:
            return
        time.sleep(0.05)
    raise TimeoutError(f"backend {pid} not blocked on a lock within {timeout}s")
