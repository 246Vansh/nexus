"""Calls an ASGI app directly, so these tests need no HTTP client library.

`httpx2` is not approved, and `httpx` is approved only for the breach check (TESTING §14).
"""

import json
from collections.abc import MutableMapping
from dataclasses import dataclass
from typing import Any

from fastapi import FastAPI


@dataclass(frozen=True)
class AsgiResponse:
    status: int
    body: bytes

    def json(self) -> Any:
        return json.loads(self.body)


async def call(app: FastAPI, method: str, path: str, payload: object = None) -> AsgiResponse:
    status = 0
    chunks: list[bytes] = []
    body = b"" if payload is None else json.dumps(payload).encode()

    async def receive() -> MutableMapping[str, Any]:
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(message: MutableMapping[str, Any]) -> None:
        nonlocal status
        if message["type"] == "http.response.start":
            status = message["status"]
        elif message["type"] == "http.response.body":
            chunks.append(message.get("body", b""))

    target, _, query = path.partition("?")
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.4"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": target,
        "raw_path": target.encode(),
        "root_path": "",
        "query_string": query.encode(),
        "headers": [(b"host", b"test"), (b"content-type", b"application/json")],
        "client": ("test", 1),
        "server": ("test", 80),
    }
    await app(scope, receive, send)
    return AsgiResponse(status, b"".join(chunks))
