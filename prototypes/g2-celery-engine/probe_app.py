"""C1: database-engine lifecycle in a forked Celery worker (G2 parent plan, Task C1). One probe task, not a
Celery application. Pool: prefork. Broker and results: files in G2_CELERY_DIR, so no Redis. Connects to the
disposable G2 database as nexus_app only.
"""
import os
import sys
import time
import uuid
from pathlib import Path

from celery import Celery
from celery.signals import worker_process_init, worker_process_shutdown
from sqlalchemy import URL, create_engine, event, text

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "g2-db-security" / "tests"))
import g2db  # noqa: E402

ROLE, CHILD_NAME = "nexus_app", "g2-celery-child"
DIR = Path(os.environ["G2_CELERY_DIR"])

app = Celery("g2_probe", broker="filesystem://", backend=(DIR / "results").as_uri())
app.conf.update(
    broker_transport_options={"data_folder_in": str(DIR / "queue"), "data_folder_out": str(DIR / "queue"),
                              "control_folder": str(DIR / "control")},
    worker_pool="prefork", worker_concurrency=2, worker_prefetch_multiplier=1, worker_enable_remote_control=False,
    task_serializer="json", result_serializer="json", accept_content=["json"],
    broker_connection_retry_on_startup=False)

_engine = None  # created in each child after the fork, never in the parent
_created_in_pid = None
_engine_id = None


def make_engine(application_name: str):
    return create_engine(
        URL.create("postgresql+psycopg", username=ROLE, password=g2db.password_for(ROLE), host=g2db.HOST,
                   port=g2db.PORT, database=g2db.DBNAME),
        pool_size=1, max_overflow=0, pool_pre_ping=True, hide_parameters=True,
        connect_args={"application_name": application_name})


@worker_process_init.connect
def _create_engine(**_):
    global _engine, _created_in_pid, _engine_id
    _engine, _created_in_pid, _engine_id = make_engine(CHILD_NAME), os.getpid(), str(uuid.uuid4())

    @event.listens_for(_engine, "close")
    def _record_close(dbapi_connection, _record):
        """Evidence for the test: the pool closed this connection. A process that only exits never gets here."""
        (DIR / f"closed-{os.getpid()}").write_text(str(dbapi_connection.info.backend_pid))


@worker_process_shutdown.connect
def _dispose_engine(**_):
    if _engine is not None:
        _engine.dispose()


@app.task(name="probe")
def probe(tenant_id: str | None, hold: float = 0.0) -> dict:
    """One transaction under the task's own tenant context (transaction-local, ADR-005 s2.2)."""
    with _engine.begin() as conn:
        before = conn.execute(text("SELECT current_setting('app.tenant_id', true)")).scalar_one()  # left by the last task?
        conn.execute(text("SELECT set_config('app.tenant_id', :t, true), set_config('app.user_id', '', true)"),
                     {"t": tenant_id or ""})
        backend_pid, setting, role, superuser = conn.execute(text(
            "SELECT pg_backend_pid(), current_setting('app.tenant_id', true), current_user::text, r.rolsuper "
            "FROM pg_roles r WHERE r.rolname = current_user")).one()
        visible = [str(i) for i in conn.execute(text("SELECT id FROM nexus.tasks ORDER BY id")).scalars()]
        time.sleep(hold)  # keeps this child busy, so the next probe goes to the other one
    return {"os_pid": os.getpid(), "parent_pid": os.getppid(), "engine_created_in_pid": _created_in_pid,
            "engine_id": _engine_id, "backend_pid": backend_pid, "app_tenant_setting": setting, "setting_before": before,
            "current_user": role, "superuser": superuser, "visible_task_ids": visible}
