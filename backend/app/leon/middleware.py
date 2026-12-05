"""The request body size limit for the Leon routes.

FastAPI reads a request body into memory before it checks anything else, so a
large body has to be refused before the application sees it. This middleware
reads the body of a Leon request itself, up to the limit, and then hands it to
the application in one piece; a larger body is answered with 413 without ever
being buffered in full.

Only requests to ``/api/leon`` that can carry a body are handled. Every other
request passes straight through.
"""

from __future__ import annotations

from typing import Any, Awaitable, Callable

from fastapi.responses import JSONResponse

from .config import load_config

LEON_PATH_PREFIX = "/api/leon"
_BODY_METHODS = {"POST", "PUT", "PATCH"}


class LeonBodyLimitMiddleware:
    """Refuse a Leon request whose body is larger than the configured limit."""

    def __init__(self, app: Any):
        self.app = app

    async def __call__(
        self,
        scope: dict[str, Any],
        receive: Callable[[], Awaitable[dict[str, Any]]],
        send: Callable[[dict[str, Any]], Awaitable[None]],
    ) -> None:
        if scope.get("type") != "http" or not scope.get("path", "").startswith(LEON_PATH_PREFIX):
            await self.app(scope, receive, send)
            return

        limit = load_config().max_request_bytes

        # A declared length over the limit is refused without reading anything.
        for name, value in scope.get("headers", ()):
            if name == b"content-length" and value.isdigit() and int(value) > limit:
                await self._reject(scope, send)
                return

        if scope.get("method", "").upper() not in _BODY_METHODS:
            await self.app(scope, receive, send)
            return

        # Buffer the body up to the limit. A client that sends no body (or
        # disconnects) is passed on to the application unchanged.
        body = b""
        while True:
            message = await receive()
            if message.get("type") != "http.request":
                await self.app(scope, receive, send)
                return
            body += message.get("body", b"")
            if len(body) > limit:
                await self._reject(scope, send)
                return
            if not message.get("more_body", False):
                break

        delivered = False

        async def replay() -> dict[str, Any]:
            nonlocal delivered
            if not delivered:
                delivered = True
                return {"type": "http.request", "body": body, "more_body": False}
            # After the body, the application only waits for a disconnect.
            return await receive()

        await self.app(scope, replay, send)

    @staticmethod
    async def _reject(
        scope: dict[str, Any],
        send: Callable[[dict[str, Any]], Awaitable[None]],
    ) -> None:
        response = JSONResponse(
            status_code=413,
            content={"detail": "The request is too large. Shorten your message and try again."},
        )
        await response(scope, None, send)  # type: ignore[arg-type]
