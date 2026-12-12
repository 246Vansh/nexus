"""Unit tests for scripts/apply.py segment safety (no database)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import apply  # noqa: E402


@pytest.mark.parametrize("body", [
    "CREATE/**/DATABASE x; SELECT 1",
    "create  -- c\n database x; select 1;",
    "CREATE DATABASE x; CREATE ROLE y;",
])
def test_create_database_with_other_statement_refused(body):
    with pytest.raises(SystemExit) as e:
        apply.check_segments([("postgres", body)])
    assert apply.HINT in str(e.value)


@pytest.mark.parametrize("body", ["CREATE DATABASE x", "-- a; b\nCREATE DATABASE x;\n", "/* ; */ CREATE DATABASE x;"])
def test_lone_create_database_accepted(body):
    apply.check_segments([("postgres", body)])


def test_other_multistatement_segments_allowed():
    apply.check_segments([("nexus_g2", "REVOKE ALL ON SCHEMA public FROM PUBLIC; SELECT 1;")])
