"""Unit tests for scripts/gen_env.py using temp directories only (never the real .env)."""
import os
import sys

import pytest

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent / "scripts"))
import gen_env  # noqa: E402

ENV = {"USERNAME": "Admin", "COMPUTERNAME": "DESKTOP-X", "USERDOMAIN": "DESKTOP-X"}
BS = chr(92)
P = f"C:{BS}t{BS}.env.tmp"


def b(name):
    return name.replace("/", BS)


def out(*principals):
    lines = [f"{P} {principals[0]}:(F)"] + [f"     {p}:(F)" for p in principals[1:]]
    return "\n".join(lines) + "\n\nSuccessfully processed 1 files; Failed processing 0 files\n"


def test_acl_accepts_exact_principals():
    ok = out(b("DESKTOP-X/Admin"), b("NT AUTHORITY/SYSTEM"), b("BUILTIN/Administrators"))
    assert gen_env.acl_violations(ok, P, gen_env.allowed_principals(ENV)) == []


@pytest.mark.parametrize("name", ["DESKTOP-X/Administrator", "DESKTOP-X/AdminHelper", "OTHERDOM/Admin"])
def test_acl_rejects_lookalikes(name):
    name = b(name)
    bad = gen_env.acl_violations(out(b("DESKTOP-X/Admin"), name), P, gen_env.allowed_principals(ENV))
    assert bad == [name]


def test_force_never_writes_unverified_and_keeps_target(tmp_path):
    target = tmp_path / ".env"
    target.write_text("OLD=1\n")
    rc = gen_env.write_secure(
        target, "SECRET=x\n", harden=lambda p: None,
        verify=lambda p: [b("EVIL/someone")] if os.name == "nt" else [],
    )
    if os.name == "nt":
        assert rc == 2
        assert target.read_text() == "OLD=1\n"
        assert list(tmp_path.iterdir()) == [target]  # temp deleted
    else:
        assert rc == 0


def test_secure_write_replaces_and_leaves_no_temp(tmp_path):
    target = tmp_path / ".env"
    assert gen_env.write_secure(target, "A=1\n") == 0
    assert target.read_bytes() == b"A=1\n"
    assert list(tmp_path.iterdir()) == [target]
