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


def _env(**over):
    env = {f"{r.upper()}_PASSWORD": "x" * 43 for r in apply.g2db.LOGIN_ROLES}
    env.update(over)
    return env


def test_valid_passwords_accepted():
    apply.check_passwords(_env())


@pytest.mark.parametrize("value", ["", "abc123XYZ", "x" * 31])
def test_empty_or_short_password_refused_naming_only_key(value):
    with pytest.raises(SystemExit) as e:
        apply.check_passwords(_env(NEXUS_APP_PASSWORD=value))
    msg = str(e.value)
    assert "NEXUS_APP_PASSWORD" in msg and apply.HINT in msg
    if value:
        assert value not in msg


def test_missing_password_key_refused():
    env = _env()
    del env["NEXUS_MAILER_PASSWORD"]
    with pytest.raises(SystemExit) as e:
        apply.check_passwords(env)
    assert "NEXUS_MAILER_PASSWORD" in str(e.value)
