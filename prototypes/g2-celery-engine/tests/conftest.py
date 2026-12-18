"""Reuses the g2-db-security fixtures and superuser gate, and starts one real worker per test."""
import importlib.util
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
G2 = ROOT.parent / "g2-db-security"
sys.path.insert(0, str(G2 / "tests"))
_spec = importlib.util.spec_from_file_location("g2_conftest", G2 / "tests" / "conftest.py")
_g2 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_g2)
for _n in ("pytest_configure", "pytest_fixture_setup", "pytest_collection_modifyitems", "pytest_runtest_protocol",
           "runtime", "harness", "migrator", "clean"):
    globals()[_n] = getattr(_g2, _n)

WAIT, START_WAIT = 30, 120


class Worker:
    def __init__(self, directory):
        for d in ("queue", "control", "results"):
            (directory / d).mkdir()
        self.log = open(directory / "worker.log", "w+", encoding="utf-8")
        self.proc = subprocess.Popen([sys.executable, str(ROOT / "tests" / "worker_main.py")], cwd=directory,
                                     env={**os.environ, "G2_CELERY_DIR": str(directory)},
                                     stdout=self.log, stderr=subprocess.STDOUT)
        try:
            self._until(lambda: " ready." in self.output(), "worker ready", START_WAIT)
            self.parent = json.loads((directory / "parent.json").read_text())
        except BaseException:  # the fixture gets no object to stop, so do it here
            try:
                self.stop()
            finally:
                self.log.close()
            raise

    def output(self):
        self.log.flush()
        return Path(self.log.name).read_text(encoding="utf-8")

    def _until(self, condition, what, wait=WAIT):
        end = time.monotonic() + wait
        while not condition():
            assert self.proc.poll() is None and time.monotonic() < end, f"{what} not reached:\n{self.output()[-3000:]}"
            time.sleep(0.1)

    def stop(self):
        """Warm shutdown."""
        if self.proc.poll() is None:
            self.proc.send_signal(signal.SIGTERM)
            try:
                self.proc.wait(WAIT)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(WAIT)
                raise
        return self.proc.returncode


@pytest.fixture
def worker(clean, tmp_path, monkeypatch):
    monkeypatch.setenv("G2_CELERY_DIR", str(tmp_path))
    w = Worker(tmp_path)
    yield w
    try:
        w.stop()
    finally:
        w.log.close()


@pytest.fixture
def probes(worker, tmp_path, monkeypatch):
    """probes([tenant, ...]) -> results in order. Imported after G2_CELERY_DIR is set."""
    monkeypatch.syspath_prepend(str(ROOT))
    monkeypatch.delitem(sys.modules, "probe_app", raising=False)
    import probe_app

    def send(tenants, hold=0.2):
        sent = [probe_app.probe.delay(str(t) if t else None, hold) for t in tenants]
        return [r.get(timeout=WAIT, interval=0.05) for r in sent]
    yield send
    sys.modules.pop("probe_app", None)
