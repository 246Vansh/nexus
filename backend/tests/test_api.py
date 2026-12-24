import pytest
from fastapi import FastAPI

from asgi import call

pytestmark = pytest.mark.asyncio


async def _ok() -> None:
    return None


async def _fail() -> None:
    raise ConnectionError("host db.internal user nexus")


async def test_live_does_not_check_dependencies(app: FastAPI) -> None:
    response = await call(app, "GET", "/health/live")
    assert (response.status, response.json()) == (200, {"status": "ok"})


async def test_ready_when_every_dependency_answers(app: FastAPI) -> None:
    app.state.readiness_checks = {"database": _ok, "redis": _ok}
    response = await call(app, "GET", "/health/ready")
    assert response.status == 200
    assert response.json() == {"status": "ok", "checks": {"database": "ok", "redis": "ok"}}


async def test_not_ready_names_the_failed_dependency_without_details(app: FastAPI) -> None:
    app.state.readiness_checks = {"database": _fail, "redis": _ok}
    response = await call(app, "GET", "/health/ready")
    assert response.status == 503
    assert response.json() == {
        "status": "unavailable",
        "checks": {"database": "unavailable", "redis": "ok"},
    }
    assert b"db.internal" not in response.body


async def test_real_checks_report_unreachable_services(app: FastAPI) -> None:
    async with app.router.lifespan_context(app):
        response = await call(app, "GET", "/health/ready")
    assert response.status == 503
    assert response.json()["checks"] == {"database": "unavailable", "redis": "unavailable"}


async def test_graphql_ping(app: FastAPI) -> None:
    response = await call(app, "POST", "/graphql", {"query": "{ ping }"})
    assert (response.status, response.json()) == (200, {"data": {"ping": "pong"}})


async def test_graphql_rejects_queries_over_get(app: FastAPI) -> None:
    response = await call(app, "GET", "/graphql?query=%7Bping%7D")
    assert response.status >= 400
    assert b"pong" not in response.body


@pytest.mark.parametrize("path", ["/docs", "/openapi.json"])
async def test_api_description_is_not_public(app: FastAPI, path: str) -> None:
    assert (await call(app, "GET", path)).status == 404
