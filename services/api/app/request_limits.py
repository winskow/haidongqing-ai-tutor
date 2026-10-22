"""ASGI request-size protection that also covers chunked request bodies."""

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send


BODY_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


class RequestBodyLimitMiddleware:
    """Reject oversized write requests before application code parses them.

    Small bodies are buffered once and replayed to the downstream ASGI app. This
    keeps the limit enforceable when a client omits Content-Length and streams a
    chunked body, without ever retaining more than the configured limit.
    """

    def __init__(self, app: ASGIApp, max_body_bytes: int) -> None:
        if max_body_bytes <= 0:
            raise ValueError("max_body_bytes must be positive")
        self.app = app
        self.max_body_bytes = max_body_bytes

    async def _reject(self, scope: Scope, receive: Receive, send: Send, status_code: int, detail: str) -> None:
        response = JSONResponse(
            {"detail": detail, "max_body_bytes": self.max_body_bytes},
            status_code=status_code,
        )
        await response(scope, receive, send)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope.get("method", "").upper() not in BODY_METHODS:
            await self.app(scope, receive, send)
            return

        content_length_values = [
            value for name, value in scope.get("headers", [])
            if name.lower() == b"content-length"
        ]
        if content_length_values:
            if len(set(content_length_values)) != 1:
                await self._reject(scope, receive, send, 400, "Content-Length 请求头无效")
                return
            try:
                content_length = int(content_length_values[-1])
            except (TypeError, ValueError):
                await self._reject(scope, receive, send, 400, "Content-Length 请求头无效")
                return
            if content_length < 0:
                await self._reject(scope, receive, send, 400, "Content-Length 请求头无效")
                return
            if content_length > self.max_body_bytes:
                await self._reject(scope, receive, send, 413, "请求体超过服务器允许的大小")
                return

        buffered_messages: list[Message] = []
        received_bytes = 0
        while True:
            message = await receive()
            buffered_messages.append(message)
            if message["type"] == "http.disconnect":
                break
            if message["type"] != "http.request":
                continue
            received_bytes += len(message.get("body", b""))
            if received_bytes > self.max_body_bytes:
                await self._reject(scope, receive, send, 413, "请求体超过服务器允许的大小")
                return
            if not message.get("more_body", False):
                break

        message_index = 0

        async def replay_receive() -> Message:
            nonlocal message_index
            if message_index < len(buffered_messages):
                message = buffered_messages[message_index]
                message_index += 1
                return message
            return await receive()

        await self.app(scope, replay_receive, send)
