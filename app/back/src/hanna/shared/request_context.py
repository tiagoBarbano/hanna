"""Middleware de correlação: ``request_id`` em logs e resposta."""

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from hanna.shared.logging import new_request_id, request_context


class RequestIdMiddleware:
    """Atribui um ``request_id`` a cada requisição HTTP.

    O id é registrado nos logs estruturados e devolvido no header
    ``X-Request-Id`` (``python-api-guidelines.md`` §10).
    """

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        request_id = new_request_id()
        with request_context(request_id):

            async def send_with_request_id(message: Message) -> None:
                if message["type"] == "http.response.start":
                    headers = MutableHeaders(scope=message)
                    headers["X-Request-Id"] = request_id
                await send(message)

            await self._app(scope, receive, send_with_request_id)
