"""Liveness and readiness endpoints."""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Mapping
from typing import Literal

from fastapi import APIRouter, Request, Response, status
from pydantic import BaseModel

logger = logging.getLogger(__name__)

CHECK_TIMEOUT_SECONDS = 3.0

type ReadinessCheck = Callable[[], Awaitable[None]]
type CheckState = Literal["ok", "unavailable"]


class Liveness(BaseModel):
    status: Literal["ok"] = "ok"


class Readiness(BaseModel):
    status: CheckState
    checks: dict[str, CheckState]


router = APIRouter(prefix="/health", tags=["health"])


async def _run(name: str, check: ReadinessCheck) -> CheckState:
    try:
        async with asyncio.timeout(CHECK_TIMEOUT_SECONDS):
            await check()
    except Exception as error:
        # The class name only: driver messages can contain host names and user names.
        logger.warning("readiness check %s failed: %s", name, type(error).__name__)
        return "unavailable"
    return "ok"


@router.get("/live")
async def live() -> Liveness:
    """The process answers. Dependencies are not checked."""
    return Liveness()


@router.get("/ready")
async def ready(request: Request, response: Response) -> Readiness:
    """The process and the services it depends on answer."""
    checks: Mapping[str, ReadinessCheck] = request.app.state.readiness_checks
    states = await asyncio.gather(*(_run(name, check) for name, check in checks.items()))
    results = dict(zip(checks, states, strict=True))
    overall: CheckState = "ok" if all(s == "ok" for s in states) else "unavailable"
    if overall != "ok":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return Readiness(status=overall, checks=results)
