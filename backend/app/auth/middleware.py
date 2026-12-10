"""Pure-ASGI middleware (no BaseHTTPMiddleware):

- ``SecurityHeadersMiddleware``: contract security headers plus the ``X-Request-ID`` correlation id
  on every HTTP response. An incoming id is reused only if it matches ``^[A-Za-z0-9-]{8,64}$``;
  otherwise a fresh UUID is generated. The id is placed in a contextvar for the audit log.
- ``BodySizeLimitMiddleware``: rejects request bodies over 64 KiB with ``413 payload_too_large``
  before anything parses them (Content-Length is checked first; chunked bodies are counted).
"""

from __future__ import annotations

import json
import logging
import re
import uuid

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .audit import request_id_var

_log = logging.getLogger("mbaretrade.api")

MAX_BODY_BYTES = 64 * 1024
REQUEST_ID_HEADER = "X-Request-ID"
_REQUEST_ID = re.compile(r"^[A-Za-z0-9-]{8,64}$")

SECURITY_HEADERS: tuple[tuple[bytes, bytes], ...] = (
    (b"cache-control", b"no-store"),
    (b"x-content-type-options", b"nosniff"),
    (b"referrer-policy", b"no-referrer"),
    (b"x-frame-options", b"DENY"),
    (b"content-security-policy", b"default-src 'none'; frame-ancestors 'none'"),
)
_OWNED = {n for n, _ in SECURITY_HEADERS} | {b"x-request-id"}


def pick_request_id(raw: str | None) -> str:
    if raw is not None and _REQUEST_ID.fullmatch(raw):
        return raw
    return str(uuid.uuid4())


def _header(scope: Scope, name: bytes) -> str | None:
    for k, v in scope.get("headers", []):
        if k.lower() == name:
            try:
                return v.decode("latin-1")
            except UnicodeDecodeError:  # pragma: no cover - latin-1 decodes any byte
                return None
    return None


class SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        rid = pick_request_id(_header(scope, b"x-request-id"))
        token = request_id_var.set(rid)
        extra = [*SECURITY_HEADERS, (b"x-request-id", rid.encode("ascii"))]

        started = False

        async def send_wrapper(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                headers = [(k, v) for k, v in message.get("headers", []) if k.lower() not in _OWNED]
                message["headers"] = headers + extra
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception as exc:
            # Review M8 (L4): an unhandled error used to be answered by Starlette's outermost
            # ServerErrorMiddleware, outside this one, so the 503 lacked every security header and
            # the request id. Answer it here (same contract body, type-only log line), then re-raise
            # so the server still sees the failure; the outer layer won't send a second response.
            if not started:
                _log.error("unhandled error: %s", type(exc).__name__)
                body = json.dumps({"error": "engine_unavailable",
                                   "detail": "Temporary failure; please retry."}).encode()
                await send_wrapper({"type": "http.response.start", "status": 503,
                                    "headers": [(b"content-type", b"application/json"),
                                                (b"content-length", str(len(body)).encode())]})
                await send_wrapper({"type": "http.response.body", "body": body})
            raise
        finally:
            request_id_var.reset(token)


async def _send_413(send: Send) -> None:
    body = json.dumps({"error": "payload_too_large", "detail": "Request body is too large."}).encode()
    await send({"type": "http.response.start", "status": 413,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode()),
                            (b"connection", b"close")]})
    await send({"type": "http.response.body", "body": body})


class BodySizeLimitMiddleware:
    def __init__(self, app: ASGIApp, max_bytes: int = MAX_BODY_BYTES) -> None:
        self.app, self.max = app, max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        declared = _header(scope, b"content-length")
        if declared is not None:
            try:
                if int(declared) > self.max:
                    await _send_413(send)
                    return
            except ValueError:
                await _send_413(send)  # malformed length: refuse rather than guess
                return
        # Buffer (at most max bytes) so nothing downstream ever sees an oversize body.
        chunks, total, more = [], 0, True
        while more:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            total += len(chunk)
            if total > self.max:
                await _send_413(send)
                return
            chunks.append(chunk)
            more = message.get("more_body", False)
        body, sent = b"".join(chunks), False

        async def replay() -> Message:
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        await self.app(scope, replay, send)
