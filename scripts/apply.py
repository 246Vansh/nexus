"""Apply bootstrap (B0) and ordered migrations (M*) to the local G2 container.

  python scripts/apply.py bootstrap   # B0 as cluster admin, then login-role passwords from .env
  python scripts/apply.py migrate     # migrations/*.sql in name order, as nexus_migrator

B0 is split into segments by lines of the form `-- @@ <dbname>`; each segment runs in
autocommit on that database (CREATE DATABASE cannot run inside a transaction block).
Passwords are never in SQL files and never printed.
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


def bootstrap() -> None:
    path = g2db.ROOT / "bootstrap" / "00_cluster.sql"
    for db, body in split_segments(path.read_text(encoding="utf-8")):
        with g2db.admin_conn(db) as c:
            c.execute(body)
    env = g2db.load_env()
    with g2db.admin_conn() as c:
        for role in g2db.LOGIN_ROLES:
            pw = env[f"{role.upper()}_PASSWORD"]
            c.execute(sql.SQL("ALTER ROLE {} PASSWORD {}").format(sql.Identifier(role), sql.Literal(pw)))
    print("bootstrap applied")


def migrate() -> None:
    files = sorted((g2db.ROOT / "migrations").glob("[0-9][0-9][0-9]_*.sql"))
    with g2db.migrator_conn() as c:
        for f in files:
            c.execute(f.read_text(encoding="utf-8"))
            c.commit()
            print("applied", f.name)


if __name__ == "__main__":
    cmds = {"bootstrap": bootstrap, "migrate": migrate}
    if len(sys.argv) != 2 or sys.argv[1] not in cmds:
        sys.exit(__doc__)
    cmds[sys.argv[1]]()
