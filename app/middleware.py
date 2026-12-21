from __future__ import annotations

import json

from starlette.types import ASGIApp, Receive, Scope, Send

from app.config import settings

# Multipart wrappers add a small amount of overhead on top of the file bytes.
MULTIPART_OVERHEAD_BYTES = 256 * 1024
UPLOAD_PATH = "/api/v1/uploads"


def request_limit_bytes() -> int:
    return settings.max_upload_bytes + MULTIPART_OVERHEAD_BYTES


async def _send_json(send: Send, status_code: int, error_message: str) -> None:
    body = json.dumps({"errorMessage": error_message}, ensure_ascii=False).encode("utf-8")
    await send(
        {
            "type": "http.response.start",
            "status": status_code,
            "headers": [
                (b"content-type", b"application/json; charset=utf-8"),
                (b"content-length", str(len(body)).encode("ascii")),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})


class UploadBodyLimitMiddleware:
    """Reject oversized uploads before the body is fully buffered."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope.get("method") != "POST" or scope.get("path") != UPLOAD_PATH:
            await self.app(scope, receive, send)
            return

        headers = {
            key.decode("latin-1").lower(): value.decode("latin-1")
            for key, value in scope.get("headers", [])
        }
        limit = request_limit_bytes()
        content_length = headers.get("content-length")
        if content_length is not None:
            try:
                length = int(content_length)
            except ValueError:
                await _send_json(send, 400, "请求参数不正确")
                return
            if length < 0:
                await _send_json(send, 400, "请求参数不正确")
                return
            if length > limit:
                await _send_json(send, 413, "图片超过大小上限，请重选")
                return

        received = 0
        response_started = False

        async def limited_receive() -> dict:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body") or b"")
                if received > limit:
                    raise _BodyTooLarge()
            return message

        async def tracking_send(message: dict) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, tracking_send)
        except _BodyTooLarge:
            if not response_started:
                await _send_json(send, 413, "图片超过大小上限，请重选")


class _BodyTooLarge(Exception):
    pass
