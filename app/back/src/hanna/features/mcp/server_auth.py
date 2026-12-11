"""Middleware ASGI bearer do mount MCP — fail-closed (decisão 5 do plano).

Envolvido diretamente em torno do ``StreamableHTTPASGIApp`` do SDK em
``/mcp`` (fora do ``AuthMiddleware`` de cookie — decisão 5/B1): toda
requisição ao mount passa por aqui **antes** do protocolo MCP.

Camadas de recusa (todas auditadas como ``mcp_request_denied``):

1. **Deployment** — env ``HANNA_MCP_SERVER_ENABLED`` desligado → 403;
2. **App** — toggle ``mcp_server_config.enabled`` desligado → 403 (lido a
   cada requisição; desligar tem efeito imediato, sem cache);
3. **Token** — bearer ausente/inválido/revogado → 401 + ``WWW-Authenticate``.

Falha na leitura do banco conta como desligado (fail-closed). O token
válido nunca é registrado em logs/auditoria (RNF-015); o ``user_id`` do
dono viaja no ``scope["state"]`` para as ferramentas.

# SDD: REQ-062, REQ-064, RNF-015, AC-075, AC-076, AC-077
"""

from collections.abc import Sequence
from typing import cast

from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp, Receive, Scope, Send

from hanna.features.activities.repository import AuditLogRepository
from hanna.features.auth.repository import UserRepository
from hanna.features.mcp.repository import McpServerConfigRepository
from hanna.features.mcp.service import McpTokenService
from hanna.shared.logging import get_logger

logger = get_logger(__name__)

#: Chave do ``scope["state"]`` onde o middleware grava o usuário dono
#: (RN-006: dono único — o token representa o dono, não um usuário novo).
MCP_USER_STATE_KEY = "hanna.mcp.user_id"

_UNAUTHORIZED_BODY = {
    "error": "unauthorized",
    "message": "Token bearer MCP ausente, inválido ou revogado.",
}
_FORBIDDEN_BODY = {
    "error": "forbidden",
    "message": "Servidor MCP desativado.",
}


def _extract_bearer(scope: Scope) -> str | None:
    """Extrai o token do header ``Authorization: Bearer <token>``."""
    headers: Sequence[tuple[bytes, bytes]] = scope.get("headers", [])
    for raw_name, raw_value in headers:
        if raw_name == b"authorization":
            value = raw_value.decode("latin-1")
            scheme, _, token = value.partition(" ")
            if scheme.lower() == "bearer" and token.strip():
                return token.strip()
            return None
    return None


class McpBearerAuthMiddleware:
    """Guarda fail-closed do mount MCP (decisão 5; AC-075/076/077)."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        token_service: McpTokenService,
        config_repository: McpServerConfigRepository,
        users: UserRepository,
        audit: AuditLogRepository,
        server_enabled: bool,
    ) -> None:
        self._app = app
        self._tokens = token_service
        self._config = config_repository
        self._users = users
        self._audit = audit
        #: Camada de deployment (env ``HANNA_MCP_SERVER_ENABLED``).
        self._server_enabled = server_enabled

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        # 1. Camada de deployment: env desligado → recusa auditada.
        if not self._server_enabled:
            await self._deny(scope, receive, send, reason="server_disabled_env")
            return

        # 2. Camada de app: toggle do dono (leitura por requisição).
        #    Falha de banco também recusa (fail-closed).
        try:
            config_enabled = await self._config.get_enabled()
        except Exception:
            logger.warning("mcp_config_read_failed", exc_info=True)
            config_enabled = False
        if not config_enabled:
            await self._deny(scope, receive, send, reason="server_disabled_config")
            return

        # 3. Token bearer: validação em tempo constante (RNF-015).
        token = _extract_bearer(scope)
        verified = await self._tokens.verify(token) if token is not None else None
        if verified is None:
            await self._deny(
                scope, receive, send, reason="invalid_or_missing_token", status=401
            )
            return

        # Dono autenticado: o token representa o dono único (RN-006) — as
        # ferramentas filtram memórias/conversas pelo user_id do dono, não
        # pelo id do token. Ausência de usuário → recusa (fail-closed).
        owner = await self._users.find_single_user()
        if owner is None:
            logger.warning("mcp_owner_unavailable")
            await self._deny(
                scope, receive, send, reason="owner_unavailable", status=403
            )
            return
        scope.setdefault("state", {})[MCP_USER_STATE_KEY] = owner.id
        await self._app(scope, receive, send)

    async def _deny(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
        *,
        reason: str,
        status: int = 403,
    ) -> None:
        """Responde a recusa e registra ``mcp_request_denied`` (sem segredos)."""
        try:
            await self._audit.record(
                actor="anonymous",
                action="mcp_request_denied",
                target="/mcp",
                payload={"reason": reason, "status": status},
            )
        except Exception:
            # Auditoria nunca pode mascarar a recusa (fail-closed).
            logger.warning("mcp_denied_audit_failed", reason=reason, exc_info=True)
        body = _UNAUTHORIZED_BODY if status == 401 else _FORBIDDEN_BODY
        response = cast(Response, JSONResponse(status_code=status, content=body))
        if status == 401:
            response.headers["WWW-Authenticate"] = "Bearer"
        await response(scope, receive, send)
