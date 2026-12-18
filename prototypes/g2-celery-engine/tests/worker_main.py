"""Starts the worker from a parent that already holds an open engine and connection (test only), to show that
children do not use it. Writes the parent's PID and backend PID to G2_CELERY_DIR/parent.json."""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import probe_app  # noqa: E402
from sqlalchemy import text  # noqa: E402

parent_engine = probe_app.make_engine("g2-celery-parent")
parent_conn = parent_engine.connect()
pid = parent_conn.execute(text("SELECT pg_backend_pid()")).scalar_one()
parent_conn.commit()
(probe_app.DIR / "parent.json").write_text(json.dumps({"os_pid": os.getpid(), "backend_pid": pid}))
probe_app.app.worker_main(["worker", "--pool=prefork", "--concurrency=2", "-O", "fair", "--without-gossip",
                           "--without-mingle", "--without-heartbeat", "--loglevel=INFO"])
