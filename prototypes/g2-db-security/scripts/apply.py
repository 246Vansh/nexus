"""Apply bootstrap (B0) and ordered migrations (M*) to the local G2 container.

  python scripts/apply.py bootstrap   # B0 as cluster admin, then login-role passwords from .env
  python scripts/apply.py migrate     # pending migrations/NNN_*.sql, each atomically with its ledger row

B0 is split into segments by lines of the form `-- @@ <dbname>`; each segment runs on that
database in autocommit. A multi-statement string sent as one simple query runs as a single
implicit transaction, so a segment containing CREATE DATABASE must contain nothing else
(enforced before anything is executed). Bootstrap refuses a non-fresh cluster and has no
resume logic: on any error, recreate the disposable container (compose down + up).
Passwords are never in SQL files and never printed; only SCRAM verifiers are sent.
"""
import hashlib
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tests"))

import psycopg  # noqa: E402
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


_MIGRATION_ID = re.compile(r"^[0-9]{3}_[a-z0-9_]+$")


def _read_normalised(path: Path) -> str:
    """Strict UTF-8 decode, then CRLF and CR normalised to LF."""
    try:
        text = path.read_bytes().decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        raise MigrationError(f"{path.stem}: not valid UTF-8") from None
    return text.replace("\r\n", "\n").replace("\r", "\n")


def file_checksum(path: Path) -> bytes:
    """SHA-256 of the file's normalised text (see _read_normalised)."""
    return hashlib.sha256(_read_normalised(path).encode("utf-8")).digest()


def discover(dir: Path) -> list[Path]:
    """NNN_*.sql in name order. Rejects duplicate prefixes and malformed .sql names; ignores other files."""
    files = sorted((p for p in Path(dir).glob("*.sql") if p.is_file()), key=lambda p: p.name)
    seen: dict[str, str] = {}
    for p in files:
        if not _MIGRATION_ID.match(p.stem):
            raise MigrationError(f"{p.name}: migration file name must match NNN_<a-z0-9_>.sql")
        prefix = p.stem[:3]
        if prefix in seen:
            raise MigrationError(f"duplicate migration prefix {prefix}: {seen[prefix]}, {p.stem}")
        seen[prefix] = p.stem
    return files


# ---------------------------------------------------------------- static scanner (s3.5.1, FC-2)

_PLACEHOLDER = " _q_ "  # stands in for a string, quoted identifier or dollar-quoted body
_DOLLAR_TAG = re.compile(r"\$(?:[A-Za-z_\u0080-\U0010FFFF][A-Za-z0-9_\u0080-\U0010FFFF]*)?\$")
_IDENT = re.compile(r"[A-Za-z_\u0080-\U0010FFFF][A-Za-z0-9_$\u0080-\U0010FFFF]*")
_BEGIN_ATOMIC = re.compile(r"\bBEGIN\s+ATOMIC\b", re.I)
_FIRST_WORDS = re.compile(r"\s*([A-Za-z_]+)(?:\s+([A-Za-z_]+))?")
_TX_CONTROL = {"BEGIN", "START", "COMMIT", "END", "ROLLBACK", "ABORT", "SAVEPOINT", "RELEASE"}


def _line(text: str, i: int) -> int:
    return text.count("\n", 0, i) + 1


def _fail_at(text: str, i: int, reason: str) -> MigrationError:
    return MigrationError(f"line {_line(text, i)}: {reason}")


def _end_quoted(text: str, j: int, quote: str, start: int, what: str) -> int:
    """Standard rules: a doubled quote is an escaped quote; a backslash is ordinary."""
    while True:
        k = text.find(quote, j)
        if k < 0:
            raise _fail_at(text, start, f"unterminated {what}")
        if text.startswith(quote, k + 1):
            j = k + 2
            continue
        return k + 1


def _end_escape_string(text: str, j: int, start: int) -> int:
    """E'...': a backslash escapes the next character; a doubled quote is also an escaped quote."""
    n = len(text)
    while j < n:
        ch = text[j]
        if ch == "\\":
            j += 2
        elif ch == "'":
            if text.startswith("'", j + 1):
                j += 2
            else:
                return j + 1
        else:
            j += 1
    raise _fail_at(text, start, "unterminated escape string")


def _split(text: str) -> list[tuple[str, list[int], str]]:
    """One left-to-right pass. Returns each top-level statement as (text with comments and quoted constructs
    replaced, source offset of each of its characters, its exact source text).

    Identifiers are read whole, as the server does, so E, U&, B, X, N and $ start a quoted construct only
    at the start of a token, also directly after another quoted construct ($a$...$a$E'...').
    """
    nul = text.find("\x00")
    if nul >= 0:
        raise _fail_at(text, nul, "NUL character")
    stmts: list[tuple[str, list[int], str]] = []
    first = 0  # where the current statement starts in text
    escape_end = -1  # end of the last E'...' while only whitespace and comments have followed it
    buf: list[str] = []
    pos: list[int] = []

    def emit(piece: str, at: int) -> None:
        buf.append(piece)
        pos.extend([at] * len(piece))

    def flush() -> None:
        s = "".join(buf)
        if s.strip():
            stmts.append((s, list(pos), text[first:i]))
        buf.clear()
        pos.clear()

    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == "\\" and not text[text.rfind("\n", 0, i) + 1:i].strip():
            raise _fail_at(text, i, "backslash command at the start of a line (psql meta-command)")
        if text.startswith("--", i):
            j = text.find("\n", i)
            emit(" ", i)
            i = n if j < 0 else j
            continue
        if text.startswith("/*", i):
            depth, j = 1, i + 2
            while depth:
                if j >= n:
                    raise _fail_at(text, i, "unterminated block comment")
                if text.startswith("/*", j):
                    depth, j = depth + 1, j + 2
                elif text.startswith("*/", j):
                    depth, j = depth - 1, j + 2
                else:
                    j += 1
            emit(" ", i)
            i = j
            continue
        if c in " \t\n\r\f\v":  # the server's list; str.isspace() also has U+00A0 and others
            emit(c, i)
            i += 1
            continue
        if c == "'" and escape_end >= 0 and "\n" in text[escape_end:i]:
            # The server continues the escape string here, with its backslash rules.
            raise _fail_at(text, i, "continued escape string is not allowed (write it as one string)")
        escape_end = -1
        end = None
        if c in "Ee" and text.startswith("'", i + 1):
            end = escape_end = _end_escape_string(text, i + 2, i)
        elif c in "Uu" and text.startswith("&'", i + 1):
            end = _end_quoted(text, i + 3, "'", i, "string")
        elif c in "Uu" and text.startswith('&"', i + 1):
            end = _end_quoted(text, i + 3, '"', i, "quoted identifier")
        elif c in "BbXxNn" and text.startswith("'", i + 1):
            end = _end_quoted(text, i + 2, "'", i, "string")
        elif c == "'":
            end = _end_quoted(text, i + 1, "'", i, "string")
        elif c == '"':
            end = _end_quoted(text, i + 1, '"', i, "quoted identifier")
        elif c == "$":
            m = _DOLLAR_TAG.match(text, i)
            if m:  # $tag$ ... $tag$ (case-sensitive); $1 and a lone $ do not match
                k = text.find(m.group(0), m.end())
                if k < 0:
                    raise _fail_at(text, i, "unterminated dollar-quoted body")
                end = k + len(m.group(0))
        if end is not None:
            emit(_PLACEHOLDER, i)
            i = end
            continue
        word = _IDENT.match(text, i)
        if word:
            for k in range(i, word.end()):
                emit(text[k], k)
            i = word.end()
            continue
        if c == ";":
            flush()
            first = i + 1
        else:
            emit(c, i)
        i += 1
    flush()
    for s, p, _ in stmts:
        m = _BEGIN_ATOMIC.search(s)
        if m:
            raise _fail_at(text, p[m.start()], "SQL-standard routine body is not allowed (use a dollar-quoted body)")
    return stmts


def scan_statements(sql_text: str) -> list[str]:
    """Top-level statements, comments replaced by a space and quoted constructs by a placeholder.

    Fails closed (MigrationError with a line number, never SQL text) on unterminated
    constructs, BEGIN ATOMIC bodies, NUL characters and psql meta-commands.
    """
    return [s.strip() for s, _, _ in _split(sql_text)]


def statement_sources(sql_text: str) -> list[str]:
    """The exact source text of each top-level statement, without its semicolon."""
    return [src for _, _, src in _split(sql_text)]


def check_no_transaction_control(sql_text: str) -> None:
    """Reject top-level transaction control (BEGIN, START, COMMIT, END, ROLLBACK, ABORT,
    SAVEPOINT, RELEASE, PREPARE TRANSACTION). Bodies of DO/CALL are opaque by design."""
    for s, p, _ in _split(sql_text):
        m = _FIRST_WORDS.match(s)
        if not m:
            continue
        first, second = m.group(1).upper(), (m.group(2) or "").upper()
        if first in _TX_CONTROL or (first == "PREPARE" and second == "TRANSACTION"):
            raise _fail_at(sql_text, p[m.start(1)], "transaction control statement is not allowed")


# ---------------------------------------------------------------- owner-transfer bracket (plan s3.5.2, C1)
#
# A non-superuser ALTER FUNCTION/TYPE ... OWNER TO <r> needs <r> to hold CREATE on the object's
# schema. The owner roles hold only USAGE on nexus, so a migration grants CREATE for the transfer
# and revokes it again in the same file, which migrate runs as one transaction:
#
#   GRANT CREATE ON SCHEMA nexus TO <owner role>;
#   ALTER FUNCTION nexus.f(...) OWNER TO <owner role>;     -- and/or ALTER TYPE nexus.t ...
#   REVOKE CREATE ON SCHEMA nexus FROM <owner role>;
#
# This check enforces the bracket statically, before any database access. DO/CALL bodies are
# opaque to it; the SEC-L4 gate (_assert_no_schema_create) checks schema CREATE in every file's
# transaction before commit, and the privilege oracle checks the committed state after every stage.

_WS = re.compile(r"\s+")
_GRANT_TMP = re.compile(r"GRANT CREATE ON SCHEMA nexus TO ([a-z_][a-z0-9_]*)", re.I)
_REVOKE_TMP = re.compile(r"REVOKE CREATE ON SCHEMA nexus FROM ([a-z_][a-z0-9_]*)", re.I)
_GRANT_PRIVS = re.compile(r"\bGRANT (.*?) ON ", re.I)
_COLUMN_LIST = re.compile(r"\([^()]*\)")
_GRANTABLE_PRIVS = {"SELECT", "INSERT", "UPDATE", "DELETE", "REFERENCES", "TRIGGER", "TRUNCATE", "USAGE", "EXECUTE"}
_OWNER_TO = re.compile(r"\bOWNER TO ([^\s,]+)", re.I)  # anywhere: ALTER TABLE takes several actions (L-3)
_TRANSFER = re.compile(r"ALTER (?:FUNCTION|TYPE) nexus\.\S.* OWNER TO ([a-z_][a-z0-9_]*)", re.I)


def check_owner_transfers(sql_text: str) -> None:
    """Reject any CREATE grant, ownership change or REASSIGN OWNED outside the bracket above.

    Rules: CREATE (or ALL) is granted only as `GRANT CREATE ON SCHEMA nexus TO <owner role>`;
    one bracket is open at a time; only `ALTER FUNCTION|TYPE nexus.… OWNER TO <that role>` runs
    inside it; it is closed by `REVOKE CREATE ON SCHEMA nexus FROM <that role>` in the same file;
    no statement transfers ownership to an owner role outside a bracket; REASSIGN OWNED is never
    allowed; no non-ASCII character appears outside quotes and comments, because Python folds some of
    them to ASCII letters and the server does not (L-7). Errors carry a line number and a fixed reason,
    never SQL text.
    """
    owners = set(g2db.OWNER_ROLES)
    open_role: str | None = None
    open_at = 0
    for s, p, _ in _split(sql_text):
        odd = next((k for k, ch in enumerate(s) if not ch.isascii()), None)
        if odd is not None:
            raise _fail_at(sql_text, p[odd], "non-ASCII character outside quotes and comments is not allowed")
        lead = len(s) - len(s.lstrip())
        at = p[lead] if lead < len(p) else p[-1]
        stmt = _WS.sub(" ", s).strip()
        upper = stmt.upper()
        if upper.startswith("REASSIGN "):
            raise _fail_at(sql_text, at, "REASSIGN OWNED is not allowed")
        g = _GRANT_TMP.fullmatch(stmt)
        if g:
            if open_role is not None:
                raise _fail_at(sql_text, at, "temporary CREATE grant opened while another is open")
            if g.group(1).lower() not in owners:
                raise _fail_at(sql_text, at, "CREATE may be granted only to an owner role, for an ownership transfer")
            open_role, open_at = g.group(1).lower(), at
            continue
        grants = list(_GRANT_PRIVS.finditer(stmt))
        if not grants and re.search(r"\bGRANT\b", stmt, re.I | re.ASCII):
            # Fail closed: a GRANT whose privilege list cannot be read (including role-membership
            # grants, which migrations never make; C-4) is rejected.
            raise _fail_at(sql_text, at, "GRANT statement without a readable privilege list is not allowed")
        for privs in grants:  # also ALTER DEFAULT PRIVILEGES ... GRANT ... ON
            # Allow-list, fail closed: PostgreSQL accepts a privilege spelled as a quoted identifier
            # ("create"), which the scanner sees only as a placeholder.
            items = _COLUMN_LIST.sub(" ", privs.group(1)).split(",")
            if any(i.strip().upper() not in _GRANTABLE_PRIVS for i in items):
                raise _fail_at(sql_text, at, "CREATE may be granted only as a temporary owner-transfer grant")
        r = _REVOKE_TMP.fullmatch(stmt)
        if r:
            if open_role is None or r.group(1).lower() != open_role:
                raise _fail_at(sql_text, at, "temporary CREATE revoke does not match the open grant")
            open_role = None
            continue
        if open_role is not None:
            t = _TRANSFER.fullmatch(stmt)
            if not t or t.group(1).lower() != open_role:
                raise _fail_at(sql_text, at,
                               "only ALTER FUNCTION/TYPE ... OWNER TO the bracketed role may run while CREATE is granted")
            continue
        if any(o.group(1).lower() != "nexus_migrator" for o in _OWNER_TO.finditer(stmt)):
            raise _fail_at(sql_text, at, "ownership transfer to a role other than the migrator outside a temporary CREATE bracket")
    if open_role is not None:
        raise _fail_at(sql_text, open_at, "temporary CREATE grant is not revoked in the same migration")


# ---------------------------------------------------------------- ledger planning and migrate

def plan_pending(files: list[Path], applied: dict[str, bytes], *,
                 checksums: dict[str, bytes] | None = None) -> list[Path]:
    """Pending files, after checking every ledger row against the files (whole run rejected otherwise)."""
    by_id = {f.stem: f for f in files}
    for mid in sorted(applied):
        if mid not in by_id:
            raise MigrationError(f"{mid}: applied migration missing")
        current = checksums[mid] if checksums is not None else file_checksum(by_id[mid])
        if bytes(current) != bytes(applied[mid]):
            raise MigrationError(f"{mid}: changed checksum")
    pending = [f for f in files if f.stem not in applied]
    top = max(applied) if applied else None
    for f in pending:
        if top is not None and f.stem < top:
            raise MigrationError(f"{f.stem}: out of order (highest applied is {top})")
    return pending


# Every catalog function, relation and operator that migrate uses is schema-qualified, so session
# state left by an earlier migration (a carried-over search_path) cannot shadow it.
_IDENTITY_SQL = ("SELECT current_user, r.rolsuper FROM pg_catalog.pg_roles r "
                 "WHERE r.rolname OPERATOR(pg_catalog.=) current_user")
_PINNED_SEARCH_PATH = "pg_catalog, pg_temp"
_SESSION_CHECK_SQL = (
    "SELECT current_user OPERATOR(pg_catalog.=) 'nexus_migrator' "
    "AND pg_catalog.current_setting('standard_conforming_strings') OPERATOR(pg_catalog.=) 'on' "
    f"AND pg_catalog.current_setting('search_path') OPERATOR(pg_catalog.=) '{_PINNED_SEARCH_PATH}'")


# SEC-L4 gate (Task 2 plan s13): the last query of each file's transaction, run after the ledger insert
# and _seal_transaction, so it also sees grants made inside DO blocks or dynamic SQL (EXECUTE), which
# the static check cannot read, and grants made by deferred or ledger triggers. True means a violation:
#   1. nexus or nexus_meta is missing (for example renamed) or not owned by nexus_migrator;
#   2. an ACL entry gives CREATE on either schema to anyone but its owner, PUBLIC (grantee 0) included;
#   3. a non-superuser role other than the owner has effective CREATE on either schema, or can reach
#      the owner's privileges or grant its membership (pg_has_role, PostgreSQL 16+ semantics):
#      USAGE (inherits them), SET (can SET ROLE to it) or MEMBER WITH ADMIN OPTION (can grant it;
#      with CREATEROLE also alter it). A membership with none of these confers nothing and passes.
#      Checking every role, not only direct members, catches every chain: the role holding the
#      chain's last edge into the owner is itself flagged;
#   4. a default ACL for schemas gives CREATE to a role other than the one that set it;
#   5. a non-superuser role has USAGE or SET on a superuser role (SET ROLE makes it a superuser;
#      USAGE gives it the superuser's ordinary privileges and ownerships). ADMIN alone is not
#      checked: granting membership in a superuser role requires being a superuser.
# Every name is schema-qualified and every operator is OPERATOR(pg_catalog.…), so a search_path or a
# SET ROLE left by the file cannot change what the query means. Catalog reads and has_schema_privilege
# for other roles work for any current role.
_SCHEMA_CREATE_CHECK_SQL = """WITH s AS (
  SELECT n.oid, n.nspowner, n.nspacl FROM pg_catalog.pg_namespace n
  WHERE n.nspname OPERATOR(pg_catalog.=) 'nexus' OR n.nspname OPERATOR(pg_catalog.=) 'nexus_meta'
)
SELECT
  (SELECT pg_catalog.count(*) FROM s
   WHERE s.nspowner OPERATOR(pg_catalog.=) pg_catalog.to_regrole('nexus_migrator')::pg_catalog.oid)
    OPERATOR(pg_catalog.<>) 2
  OR EXISTS (
    SELECT 1 FROM s, pg_catalog.aclexplode(s.nspacl) a
    WHERE a.privilege_type OPERATOR(pg_catalog.=) 'CREATE'
      AND a.grantee OPERATOR(pg_catalog.<>) s.nspowner)
  OR EXISTS (
    SELECT 1 FROM s, pg_catalog.pg_roles r
    WHERE NOT r.rolsuper
      AND r.oid OPERATOR(pg_catalog.<>) s.nspowner
      AND (pg_catalog.has_schema_privilege(r.oid, s.oid, 'CREATE')
           OR pg_catalog.pg_has_role(r.oid, s.nspowner, 'USAGE')
           OR pg_catalog.pg_has_role(r.oid, s.nspowner, 'SET')
           OR pg_catalog.pg_has_role(r.oid, s.nspowner, 'MEMBER WITH ADMIN OPTION')))
  OR EXISTS (
    SELECT 1 FROM pg_catalog.pg_default_acl d, pg_catalog.aclexplode(d.defaclacl) a
    WHERE d.defaclobjtype OPERATOR(pg_catalog.=) 'n'
      AND a.privilege_type OPERATOR(pg_catalog.=) 'CREATE'
      AND a.grantee OPERATOR(pg_catalog.<>) d.defaclrole)
  OR EXISTS (
    SELECT 1 FROM pg_catalog.pg_roles r, pg_catalog.pg_roles su
    WHERE NOT r.rolsuper AND su.rolsuper
      AND (pg_catalog.pg_has_role(r.oid, su.oid, 'USAGE')
           OR pg_catalog.pg_has_role(r.oid, su.oid, 'SET')))"""


_SEALED_SQL = "SELECT pg_catalog.current_setting('transaction_read_only') OPERATOR(pg_catalog.=) 'on'"


def _seal_transaction(conn, mid: str) -> None:
    """SEC-L4 F1: make the gate's answer final. Runs after the ledger insert and before the gate.

    COMMIT still runs code that a file can plant: deferred triggers and holdable cursors. First the drain
    runs the deferred work now, so the gate sees its effects (and deferred foreign keys, whose checks take
    row locks, still work). Then READ ONLY makes any GRANT that still runs during COMMIT fail with 25006,
    for example from a trigger that deferred itself again; PostgreSQL refuses to switch the transaction
    back (25001). Must run at top level: read-only set in a savepoint lapses on release.
    """
    conn.execute("SET CONSTRAINTS ALL IMMEDIATE")
    conn.execute("SET TRANSACTION READ ONLY")
    (sealed,) = conn.execute(_SEALED_SQL).fetchone()
    if sealed is not True:
        raise MigrationError(f"{mid}: transaction not read-only before the final check")


def _assert_no_schema_create(conn, mid: str) -> None:
    """SEC-L4: fail the file (its transaction rolls back) if a schema CREATE would outlast it.

    Fails closed: anything but an explicit False is a violation. Fixed reason, no values.
    """
    (violation,) = conn.execute(_SCHEMA_CREATE_CHECK_SQL).fetchone()
    if violation is not False:
        raise MigrationError(f"{mid}: schema CREATE held after migration")


def _db_reason(e: psycopg.Error) -> str:
    """Fixed reason plus SQLSTATE only: message_primary can echo SQL fragments or values (ruling R-L2)."""
    if e.sqlstate == "55P03":
        return "lock timeout (SQLSTATE 55P03)"
    return f"database error (SQLSTATE {e.sqlstate or 'none'})"


def _take_lock(conn) -> None:
    """First statements of every migrate transaction (FC-1): own lock bound, then the advisory key."""
    conn.execute("SELECT pg_catalog.set_config('lock_timeout', %s, true)", (MIGRATE_LOCK_TIMEOUT,))
    conn.execute("SELECT pg_catalog.pg_advisory_xact_lock(%s, %s)", MIGRATE_LOCK_KEY)


def _pin_lexing(conn) -> None:
    """How the server reads statement text: the same rules as the static scanner."""
    conn.execute("SET LOCAL standard_conforming_strings = on")
    conn.execute("SET LOCAL client_encoding = 'UTF8'")


def _pin_session(conn) -> None:
    """Pin, then verify, the session state the static scanner assumes (finding M1).

    One connection serves every file, so a plain SET committed by an earlier migration (or PGOPTIONS,
    or a role setting) would otherwise carry over. SET LOCAL lasts
    only for this transaction. Fails closed with a fixed reason and no values.
    """
    _pin_lexing(conn)
    conn.execute(f"SET LOCAL search_path = {_PINNED_SEARCH_PATH}")
    (ok,) = conn.execute(_SESSION_CHECK_SQL).fetchone()
    if ok is not True:
        raise MigrationError("session state check failed (identity, standard_conforming_strings or search_path)")


def _read_ledger(conn) -> dict[str, bytes]:
    (reg,) = conn.execute("SELECT pg_catalog.to_regclass('nexus_meta.schema_migrations')").fetchone()
    if reg is None:
        raise MigrationError("ledger missing (run bootstrap)")
    conn.execute("LOCK TABLE nexus_meta.schema_migrations IN ACCESS EXCLUSIVE MODE")
    rows = conn.execute(
        "SELECT migration_id, checksum FROM nexus_meta.schema_migrations ORDER BY migration_id").fetchall()
    return {mid: bytes(cs) for mid, cs in rows}


def _migrate(conn, mdir: Path) -> None:
    # 1. Identity: the only database access before the static scan.
    row = conn.execute(_IDENTITY_SQL).fetchone()
    if row is None or row[0] != "nexus_migrator" or row[1] is not False:
        raise MigrationError("identity check failed: migrate runs only as nexus_migrator, never as a superuser")
    # 2. Static scan of every file, applied or pending: transaction control (FC-2) and the
    #    owner-transfer bracket (s3.5.2). No database call.
    texts: dict[str, str] = {}
    files = discover(mdir)
    for f in files:
        text = _read_normalised(f)
        try:
            check_no_transaction_control(text)
            check_owner_transfers(text)
        except MigrationError as e:
            raise MigrationError(f"{f.stem}: {e}") from None
        texts[f.stem] = text
    checksums = {mid: hashlib.sha256(t.encode("utf-8")).digest() for mid, t in texts.items()}
    try:
        # 3. Pre-flight transaction.
        _take_lock(conn)
        _pin_session(conn)
        plan = plan_pending(files, _read_ledger(conn), checksums=checksums)
        conn.rollback()  # it only reads; never commit what a planted ledger policy did (SEC-L4 F1)
        if not plan:
            print("nothing to apply")
            return
        # 4. One transaction per pending file.
        for idx, f in enumerate(plan):
            mid = f.stem
            _take_lock(conn)
            _pin_session(conn)
            fresh = _read_ledger(conn)
            try:
                again = plan_pending(files, fresh, checksums=checksums)
            except MigrationError:
                raise MigrationError("ledger changed concurrently") from None
            if again != plan[idx:]:
                raise MigrationError("ledger changed concurrently")
            (xid,) = conn.execute("SELECT pg_catalog.pg_current_xact_id()::pg_catalog.text").fetchone()
            try:
                # One statement per message. binary=True selects the extended protocol, where the server
                # refuses text holding several commands (42601). So if the scanner and the server ever
                # disagree on where a string ends, a hidden COMMIT fails instead of running. Lexing is
                # pinned before each one, because an earlier statement may have changed it.
                for stmt in statement_sources(texts[mid]):
                    _pin_lexing(conn)
                    conn.execute(stmt, binary=True)
            except psycopg.Error as e:
                raise MigrationError(f"{mid}: migration failed, {_db_reason(e)}") from None
            (xid_after,) = conn.execute("SELECT pg_catalog.pg_current_xact_id()::pg_catalog.text").fetchone()
            if xid_after != xid:
                raise MigrationError(f"{mid}: transaction ended inside migration")
            conn.execute(
                "INSERT INTO nexus_meta.schema_migrations (migration_id, checksum) VALUES (%s, %s)",
                (mid, checksums[mid]))
            _seal_transaction(conn, mid)
            _assert_no_schema_create(conn, mid)
            conn.commit()
            print(f"applied {mid}")
    except psycopg.Error as e:
        raise MigrationError(_db_reason(e)) from None


def migrate(dir: Path = g2db.ROOT / "migrations") -> None:
    """Apply pending migrations, each atomically with its ledger row (Task 2 plan s3.5).

    Any error rolls back the current transaction (file effects, ledger row, advisory lock)
    and stops; later files are not attempted. Messages never contain SQL text or values.
    """
    conn = g2db.migrator_conn()
    # SEC-L4 F2: no named prepared statements, which a file could replace (DEALLOCATE, PREPARE) to fake
    # the answer of a later check. Set before the first query.
    conn.prepare_threshold = None
    try:
        _migrate(conn, Path(dir))
    except BaseException:
        try:
            conn.rollback()
        except psycopg.Error:
            pass  # the connection is unusable; the server rolls back when it closes
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    cmds = {"bootstrap": bootstrap, "migrate": migrate}
    if len(sys.argv) != 2 or sys.argv[1] not in cmds:
        sys.exit(__doc__)
    try:
        cmds[sys.argv[1]]()
    except SystemExit:
        raise
    except MigrationError as e:  # ID and reason only; nothing was left half-applied
        sys.exit(f"migrate failed: {e}")
    except Exception as e:  # message only: never echo statements or values
        msg = getattr(getattr(e, "diag", None), "message_primary", None) or type(e).__name__
        sys.exit(
            f"{sys.argv[1]} failed: {msg}\n"
            "Recreate the disposable container (compose down, then up) and retry."
        )
