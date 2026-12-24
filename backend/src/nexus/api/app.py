"""FastAPI application factory. Run with `uvicorn --factory nexus.api.app:create_app`."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from redis.asyncio import Redis
from sqlalchemy import text
from strawberry.fastapi import GraphQLRouter

from nexus.api import health
from nexus.platform.config.settings import Settings, get_settings
from nexus.platform.db.engine import create_api_engine
from nexus.platform.graphql.schema import schema


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_api_engine(config.database_url)
        redis = Redis.from_url(str(config.redis_url))

        async def check_database() -> None:
            async with engine.connect() as connection:
                await connection.execute(text("SELECT 1"))

        async def check_redis() -> None:
            await redis.ping()

        app.state.readiness_checks = {"database": check_database, "redis": check_redis}
        try:
            yield
        finally:
            await redis.aclose()
            await engine.dispose()

    # No public OpenAPI pages: GraphQL is the application API, REST is infrastructure only.
    app = FastAPI(title="Nexus", lifespan=lifespan, openapi_url=None)
    app.include_router(health.router)
    app.include_router(
        GraphQLRouter(schema, graphql_ide=None, allow_queries_via_get=False), prefix="/graphql"
    )
    return app
