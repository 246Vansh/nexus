"""D2b-1 regression: a failed DB connection must not put the password in pytest's report.

Pytest's default traceback style prints each long frame's function arguments with their
values, so a failing psycopg.connect(..., password=...) shows the password. The project
sets --tb=short in pyproject addopts; this test proves that setting keeps it out.

Database-free: an inner pytest run (subprocess, own temp rootdir) drives the real
g2db.runtime_conn and the real psycopg.connect, with only load_env and the lowest
psycopg step (generators.connect_start) replaced, so the connection fails without any
socket. The dummy password reaches the inner run only via an environment variable, so it
never appears in any source line a traceback could quote. Two positive controls, the same
inner run with --tb=auto (pytest's default) and with --tb=long appended, must each show
the password, proving the probe can see a leak; then the run with only the project's
addopts must not.

The inner run rebuilds its options from pyproject.toml only, so it cannot see overrides
on the outer run (PYTEST_ADDOPTS, command-line flags, another config file).
test_effective_traceback_options checks the options actually in effect for this run.
"""
import os
import subprocess
import sys
import tomllib
import uuid
from pathlib import Path

import pytest

TESTS_DIR = Path(__file__).resolve().parent
ROOT = TESTS_DIR.parent

INNER_TEST = '''
import os
import sys

sys.path.insert(0, os.environ["G2_PROBE_TESTS_DIR"])

import psycopg
import psycopg.generators
import g2db


def _refuse(conninfo):
    raise psycopg.OperationalError("connection refused (simulated)")


def test_runtime_conn_fails(monkeypatch):
    secret = os.environ["G2_PROBE_SECRET"]
    monkeypatch.setattr(g2db, "load_env", lambda: {"NEXUS_APP_PASSWORD": secret})
    # Fail at the last step before libpq opens a socket; every real psycopg frame above
    # (Connection.connect, which re-raises with its traceback cleared) still runs.
    monkeypatch.setattr(psycopg.generators, "connect_start", _refuse)
    g2db.runtime_conn("nexus_app")
'''


def _project_addopts() -> list[str]:
    cfg = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    addopts = cfg["tool"]["pytest"]["ini_options"]["addopts"]
    return addopts.split() if isinstance(addopts, str) else list(addopts)


def _run_inner(tmp_path: Path, secret: str, extra: list[str]) -> str:
    """Run the inner failing test with the project's addopts; return all report text."""
    (tmp_path / "test_inner.py").write_text(INNER_TEST, encoding="utf-8")
    ini = "[pytest]\naddopts = " + " ".join(_project_addopts()) + "\n"
    (tmp_path / "pytest.ini").write_text(ini, encoding="utf-8")
    junit = tmp_path / "junit.xml"
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTEST_")}
    env.update(G2_PROBE_SECRET=secret, G2_PROBE_TESTS_DIR=str(TESTS_DIR))
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-rA",
         f"--junitxml={junit}", "--rootdir", str(tmp_path), *extra, "test_inner.py"],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120,
    )
    out = proc.stdout + proc.stderr
    # The inner test must have failed on the simulated connection error, not elsewhere.
    assert proc.returncode == 1, out
    assert "OperationalError" in out and "1 failed" in out, out
    return out + junit.read_text(encoding="utf-8")


def test_project_sets_short_tracebacks():
    assert "--tb=short" in _project_addopts()


def test_effective_traceback_options(request):
    """Fail if anything (env, CLI, another config file) overrode the protection for this run."""
    opt = request.config.option
    assert opt.tbstyle == "short", f"effective --tb is {opt.tbstyle!r}, not 'short'"
    assert opt.showlocals is False, "showlocals (-l) is on: tracebacks would print locals"
    assert opt.fulltrace is False, "--full-trace is on: it forces long tracebacks"


@pytest.mark.parametrize("args, env, refused", [
    (["--tb=long"], {}, True),
    (["--tb=auto"], {}, True),
    (["-l"], {}, True),
    (["--full-trace"], {}, True),
    (["-o", "addopts="], {}, True),
    ([], {"PYTEST_ADDOPTS": "--tb=long"}, True),
    ([], {}, False),
    (["--tb=line"], {}, False),
], ids=["long", "auto", "showlocals", "full-trace", "addopts-removed", "env-long", "default", "line"])
def test_unsafe_traceback_options_stop_the_run(args, env, refused):
    """R-1, N-1: tests/conftest.py refuses these options before any test runs.

    Known limits: --noconftest or --confcutdir can skip conftest.py itself, and --pdb shows values on request.
    """
    clean = {k: v for k, v in os.environ.items() if not k.startswith("PYTEST_")}
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "--collect-only", "-q", *args,
         "tests/test_tb_password_leak.py::test_project_sets_short_tracebacks"],
        cwd=ROOT, env={**clean, **env}, capture_output=True, text=True, timeout=120,
    )
    out = proc.stdout + proc.stderr
    assert (proc.returncode == pytest.ExitCode.USAGE_ERROR and "would print passwords" in out) is refused, out
    assert refused or proc.returncode == 0, out


def test_failed_connection_report_hides_password(tmp_path):
    secret = f"D2b1-probe-{uuid.uuid4().hex}"
    # Positive controls: pytest's default (auto) and long styles must expose the secret,
    # or this probe proves nothing.
    for style in ("auto", "long"):
        (tmp_path / style).mkdir()
        control = _run_inner(tmp_path / style, secret, [f"--tb={style}"])
        assert secret in control, f"--tb={style}: probe cannot detect a leak; absence check meaningless"

    (tmp_path / "fixed").mkdir()
    fixed = _run_inner(tmp_path / "fixed", secret, [])
    assert secret not in fixed, "password appears in the pytest report under project addopts"
