"""Stage guard for ledger tests that run migrate() (Step 10 finding CQ-3). No database access here.

`ledger` and `files` map a migration ID (file stem) to its SHA-256 checksum: `ledger` from
nexus_meta.schema_migrations, `files` from the real migrations/ directory.

Before a test runs migrate() on the real directory or a copy of it, every real file must already be
applied with its checksum (so a copy holds no pending real file and migrate() never applies one), the
ledger must hold no row without a real file, and the baseline 010/020 must be applied. After the test,
the ledger and the real files must be exactly as before, so the test can neither move the real
migration sequence nor leave a probe row that would make every later real run fail.
"""
BASELINE = ("010_schema", "020_tables")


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
