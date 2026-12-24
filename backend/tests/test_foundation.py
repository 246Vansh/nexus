import importlib
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory

from nexus.platform.config.settings import Settings, get_settings

BACKEND = Path(__file__).resolve().parent.parent


def test_password_is_escaped_in_the_url_and_hidden_in_text(settings: Settings) -> None:
    assert settings.database_url.password == "p@ss/word"  # noqa: S105 (test value)
    assert "p%40ss%2Fword" in settings.database_url.render_as_string(hide_password=False)
    assert "p@ss/word" not in repr(settings)
    assert "p%40ss" not in str(settings.database_url)


def test_celery_has_no_tasks_and_an_empty_schedule(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in {
        "DB_HOST": "db",
        "DB_NAME": "nexus",
        "DB_USER": "nexus",
        "DB_PASSWORD": "unused",
        "REDIS_URL": "redis://redis:6379/0",
    }.items():
        monkeypatch.setenv(f"NEXUS_{name}", value)
    get_settings.cache_clear()
    try:
        app = importlib.import_module("nexus.workers.app").app
        assert app.conf.beat_schedule == {}
        assert [name for name in app.tasks if not name.startswith("celery.")] == []
    finally:
        get_settings.cache_clear()


def test_migrations_have_one_head() -> None:
    scripts = ScriptDirectory.from_config(Config(BACKEND / "alembic.ini"))
    assert scripts.get_heads() == ["0001"]
