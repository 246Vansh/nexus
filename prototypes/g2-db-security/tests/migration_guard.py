"""Stage guard for ledger tests that run migrate() (Step 10 finding CQ-3). No database access here.

`ledger` and `files` map a migration ID (file stem) to its SHA-256 checksum: `ledger` from
nexus_meta.schema_migrations, `files` from the real migrations/ directory.

Before a test runs migrate() on the real directory or a copy of it, every real file must already be
applied with its checksum (so a copy holds no pending real file and migrate() never applies one), the
ledger must hold no row without a real file, and the baseline 010/020 must be applied. After the test,
the ledger and the real files must be exactly as before, so the test can neither move the real
migration sequence nor leave a probe row that would make every later real run fail.

Probe residue (Step 10 Low, fix round 2). A test that commits a probe migration on purpose deletes
its ledger row in its own cleanup; a hard kill between that commit and the cleanup leaves the row,
after which before_reason refuses every guarded test and the real migrate() refuses to run. Only
rows listed by stale_probe_ids may be removed automatically: the ID is a registered probe, no real
migration file has that ID, and the stored checksum is exactly the probe text's checksum. Every
other unknown row still makes before_reason refuse. remove_stale_probes is the only function here
that touches a database, through a connection the caller passes.
The cleanup runs only from the test fixtures (test_migrations._require_ledger): after a hard kill,
the real `apply.py migrate` keeps refusing until a test_migrations.py test runs once (or the row is
deleted by hand by ID and checksum). apply.py deliberately knows nothing about test probes.
"""
import hashlib

BASELINE = ("010_schema", "020_tables")

# Probe migrations that tests commit and then delete. A probe may hold only plain SET statements
# (session state, no catalog effect; enforced by test_probes_have_no_persistent_effect), so deleting
# its ledger row restores the database exactly. Tests must write probe files from this mapping.
PROBES: dict[str, str] = {
    "900_scs_off": "SET standard_conforming_strings = off;\n",
}


def probe_checksum(text: str) -> bytes:
    """Ledger checksum of a probe: SHA-256 of the LF-normalised UTF-8 text (as apply.file_checksum)."""
    return hashlib.sha256(text.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")).digest()


def stale_probe_ids(ledger: dict[str, bytes], files: dict[str, bytes],
                    probes: dict[str, str] = PROBES) -> list[str]:
    """Ledger rows that are leftovers of an interrupted probe test and nothing else."""
    return sorted(m for m, cs in ledger.items()
                  if m in probes and m not in files and bytes(cs) == probe_checksum(probes[m]))


_LEDGER_SQL = "SELECT migration_id, checksum FROM nexus_meta.schema_migrations ORDER BY migration_id"
_DELETE_SQL = ("DELETE FROM nexus_meta.schema_migrations "
               "WHERE migration_id = %s AND checksum = %s AND applied_by = 'nexus_migrator'")


def remove_stale_probes(conn, files: dict[str, bytes], take_lock, probes: dict[str, str] = PROBES) -> list[str]:
    """Delete the stale_probe_ids rows in one transaction under the migrate advisory lock; return them.

    take_lock(conn) must take the migrate lock (apply._take_lock), so no migrate run interleaves.
    Each DELETE matches ID, checksum and applier, and must remove exactly one row; otherwise the
    transaction rolls back and the error propagates (fail closed, nothing removed).
    """
    try:
        take_lock(conn)
        ledger = {m: bytes(cs) for m, cs in conn.execute(_LEDGER_SQL).fetchall()}
        stale = stale_probe_ids(ledger, files, probes)
        for m in stale:
            cur = conn.execute(_DELETE_SQL, (m, probe_checksum(probes[m])))
            if cur.rowcount != 1:
                raise RuntimeError(f"probe cleanup: expected to delete 1 row for {m}, deleted {cur.rowcount}")
        if stale:
            conn.commit()
        else:
            conn.rollback()  # only read: never commit what a killed test's planted ledger policy did
    except BaseException:
        conn.rollback()
        raise
    return stale


def before_reason(ledger: dict[str, bytes], files: dict[str, bytes]) -> str | None:
    """None when it is safe to run migrate() in a test; otherwise why not."""
    if not ledger:
        return "ledger is empty (stage B0): migrate() would apply real migrations"
    missing = [m for m in BASELINE if m not in ledger]
    if missing:
        return f"baseline not applied: {', '.join(missing)}"
    pending = sorted(set(files) - set(ledger))
    if pending:
        return f"real migration files not applied: {', '.join(pending)}"
    unknown = sorted(set(ledger) - set(files))
    if unknown:
        return f"ledger rows without a real file: {', '.join(unknown)}"
    changed = sorted(m for m in files if bytes(ledger[m]) != bytes(files[m]))
    if changed:
        return f"checksum differs from the ledger: {', '.join(changed)}"
    return None


def after_reason(ledger_before: dict[str, bytes], ledger_after: dict[str, bytes],
                 files_before: dict[str, bytes], files_after: dict[str, bytes]) -> str | None:
    """None when the test left the ledger and the real migration files unchanged."""
    norm = lambda d: {k: bytes(v) for k, v in d.items()}  # noqa: E731
    if norm(ledger_after) != norm(ledger_before):
        added = sorted(set(ledger_after) - set(ledger_before))
        removed = sorted(set(ledger_before) - set(ledger_after))
        return f"ledger changed (added {added}, removed {removed}, or a checksum differs)"
    if norm(files_after) != norm(files_before):
        return "real migration files changed"
    return None
