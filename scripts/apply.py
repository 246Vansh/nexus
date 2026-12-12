"""Apply bootstrap (B0) and ordered migrations (M*) to the local G2 container.

  python scripts/apply.py bootstrap   # B0 as cluster admin, then login-role passwords from .env
  python scripts/apply.py migrate     # migrations/*.sql in name order, as nexus_migrator

B0 is split into segments by lines of the form `-- @@ <dbname>`; each segment runs on that
database in autocommit. A multi-statement string sent as one simple query runs as a single
implicit transaction, so a segment containing CREATE DATABASE must contain nothing else
(enforced before anything is executed). Bootstrap refuses a non-fresh cluster and has no
resume logic: on any error, recreate the disposable container (compose down + up).
Passwords are never in SQL files and never printed; only SCRAM verifiers are sent.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tests"))

from psycopg import sql  # noqa: E402

import g2db  # noqa: E402

SEGMENT = re.compile(r"^-- @@ (\w+)\s*$", re.M)


def split_segments(text: str) -> list[tuple[str, str]]:
    parts = SEGMENT.split(text)
    # parts = [preamble, db1, body1, db2, body2, ...]; preamble defaults to 'postgres'
    segs = [("postgres", parts[0])] + list(zip(parts[1::2], parts[2::2]))
    return [(db, body) for db, body in segs if body.strip()]


HINT = "Recreate the disposable container (compose down, then up) and retry."
_COMMENTS = re.compile(r"/\*.*?\*/|--[^\n]*", re.S)
_CREATE_DB = re.compile(r"\bCREATE\s+DATABASE\b", re.I)


def die(msg: str) -> None:
    raise SystemExit(f"{msg}\n{HINT}")


def check_segments(segs: list[tuple[str, str]]) -> None:
    for _, body in segs:
        code = _COMMENTS.sub(" ", body)  # a comment between CREATE and DATABASE counts as whitespace
        if _CREATE_DB.search(code) and ";" in code.strip().rstrip(";"):
            die("a segment containing CREATE DATABASE must contain nothing else")


def check_passwords(env: dict[str, str]) -> None:
    """Every login-role password key must exist, be non-empty and at least 32 characters."""
    bad = [k for r in g2db.LOGIN_ROLES if len(env.get(k := f"{r.upper()}_PASSWORD", "")) < 32]
    if bad:
        die(f"missing, empty or short (<32 chars) .env keys: {bad}")


def bootstrap() -> None:
    path = g2db.ROOT / "bootstrap" / "00_cluster.sql"
    segs = split_segments(path.read_text(encoding="utf-8"))
    check_segments(segs)
    env = g2db.load_env()
    check_passwords(env)
    with g2db.admin_conn(application_name="g2-bootstrap") as c:
        fresh = not (
            c.execute("SELECT 1 FROM pg_database WHERE datname = %s", (g2db.DBNAME,)).fetchone()
            or c.execute("SELECT 1 FROM pg_roles WHERE rolname LIKE 'nexus\\_%'").fetchone()
        )
        if not fresh:
            die("cluster is not fresh (nexus_g2 or nexus_* roles exist)")
    for db, body in segs:
        with g2db.admin_conn(db, application_name="g2-bootstrap") as c:
            c.execute(body)
    with g2db.admin_conn(application_name="g2-bootstrap") as c:
        existing = {r[0] for r in c.execute(
            "SELECT rolname FROM pg_roles WHERE rolname = ANY(%s)", (list(g2db.LOGIN_ROLES),))}
        missing = set(g2db.LOGIN_ROLES) - existing
        if missing:
            die(f"login roles missing, no password set: {sorted(missing)}")
        # Keep any plaintext out of the server log, even if a statement fails.
        c.execute("SET log_statement = 'none'")
        c.execute("SET log_min_error_statement = 'panic'")
        c.execute("SET log_min_duration_statement = -1")
        for role in g2db.LOGIN_ROLES:
            pw = env[f"{role.upper()}_PASSWORD"]
            verifier = c.pgconn.encrypt_password(pw.encode(), role.encode(), b"scram-sha-256").decode()
            c.execute(sql.SQL("ALTER ROLE {} PASSWORD {}").format(sql.Identifier(role), sql.Literal(verifier)))
    print("bootstrap applied")


# ---------------------------------------------------------------- migrate (Task 2 plan s3.5)

class MigrationError(Exception):
    """A migrate refusal or failure. Messages carry a migration ID and a reason, never SQL text."""


MIGRATE_LOCK_KEY: tuple[int, int] = (0x4E58, 0x0001)  # class "NX", object 1 "migrate"; see migrations/000_constants.md
MIGRATE_LOCK_TIMEOUT: str = "5s"                     # lock wait bound; see migrations/000_constants.md


def file_checksum(path: Path) -> bytes:
    raise NotImplementedError


def discover(dir: Path) -> list[Path]:
    raise NotImplementedError


def scan_statements(sql_text: str) -> list[str]:
    raise NotImplementedError


def check_no_transaction_control(sql_text: str) -> None:
    raise NotImplementedError


def plan_pending(files: list[Path], applied: dict[str, bytes]) -> list[Path]:
    raise NotImplementedError


def migrate(dir: Path = g2db.ROOT / "migrations") -> None:
    raise NotImplementedError


if __name__ == "__main__":
    cmds = {"bootstrap": bootstrap, "migrate": migrate}
    if len(sys.argv) != 2 or sys.argv[1] not in cmds:
        sys.exit(__doc__)
    try:
        cmds[sys.argv[1]]()
    except SystemExit:
        raise
    except Exception as e:  # message only: never echo statements or values
        msg = getattr(getattr(e, "diag", None), "message_primary", None) or type(e).__name__
        sys.exit(
            f"{sys.argv[1]} failed: {msg}\n"
            "Recreate the disposable container (compose down, then up) and retry."
        )
