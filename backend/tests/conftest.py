import pytest
from fastapi import FastAPI
from pydantic import RedisDsn, SecretStr

from nexus.api.app import create_app
from nexus.platform.config.settings import Settings


@pytest.fixture
def settings() -> Settings:
    # Nothing listens on port 1: unit tests must not depend on running services.
    return Settings(
        db_host="127.0.0.1",
        db_port=1,
        db_name="nexus",
        db_user="nexus",
        db_password=SecretStr("p@ss/word"),
        redis_url=RedisDsn("redis://127.0.0.1:1/0"),
    )


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    return create_app(settings)
