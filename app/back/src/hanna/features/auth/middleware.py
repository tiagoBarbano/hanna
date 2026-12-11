"""Middleware de autenticação: exige sessão válida em todas as rotas.

Rotas públicas: ``/api/v1/health``, ``/api/v1/auth/login``, a documentação
OpenAPI e ``/mcp``. Qualquer outra rota exige cookie de sessão válido
(RNF-001, AC-017).

``/mcp`` entra aqui **apenas como dispensação de cookie** (decisão 5 do
plano MCP): a autenticação real do mount é o bearer fail-closed de
``hanna.features.mcp.server_auth.McpBearerAuthMiddleware``, coberto pelo
guard dedicado ``tests/integration/test_mcp_guard.py``.
"""

from typing import Literal

from starlette.types import ASGIApp, Receive, Scope, Send

from hanna.features.auth.service import AuthService

PublicPath = Literal[
    "/api/v1/health",
    "/api/v1/auth/login",
    "/openapi.json",
    "/docs",
    "/docs/oauth2-redirect",
    "/redoc",
    "/mcp",
]

PUBLIC_PATHS: frozenset[str] = frozenset(
    {
        "/api/v1/health",
        "/api/v1/auth/login",
        "/openapi.json",
        "/docs",
        "/docs/oauth2-redirect",
        "/redoc",
        # Dispensação de cookie apenas — bearer fail-closed no mount
        # (McpBearerAuthMiddleware; guard em test_mcp_guard.py).
        "/mcp",
    }
)

USER_STATE_KEY = "hanna.auth.session"

_UNAUTHORIZED_BODY = b'{"error":"session_required","message":"Authentication required"}'


class AuthMiddleware:
    """ASGI middleware que valida o cookie de sessão antes do roteamento."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        auth_service: AuthService,
        cookie_name: str,
    ) -> None:
        self._app = app
        self._auth_service = auth_service
        self._cookie_name = cookie_name

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        path: str = scope["path"]
        if path in PUBLIC_PATHS or path.startswith("/mcp/"):
            # Subcaminhos de /mcp também são dispensados de cookie — a
            # autenticação real do mount é o bearer fail-closed
            # (McpBearerAuthMiddleware; guard em test_mcp_guard.py).
            await self._app(scope, receive, send)
            return

        token = _extract_cookie(scope, self._cookie_name)
        if token is None:
            await self._unauthorized(send)
            return

        session = await self._auth_service.resolve_session(token)
        if session is None:
            await self._unauthorized(send)
            return

        state = dict(scope.get("state") or {})
        state[USER_STATE_KEY] = session
        scope["state"] = state
        await self._app(scope, receive, send)

    async def _unauthorized(self, send: Send) -> None:
        await send(
            {
                "type": "http.response.start",
                "status": 401,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(_UNAUTHORIZED_BODY)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": _UNAUTHORIZED_BODY})


def _extract_cookie(scope: Scope, name: str) -> str | None:
    headers: list[tuple[bytes, bytes]] = scope.get("headers", [])
    for raw_key, raw_value in headers:
        if raw_key == b"cookie":
            for part in raw_value.decode("latin-1").split(";"):
                key, _, value = part.strip().partition("=")
                if key == name and value:
                    return value
    return None
