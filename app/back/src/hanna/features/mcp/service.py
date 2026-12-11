"""Serviços da feature MCP: tokens e configuração do servidor.

``McpTokenService`` — regras de tokens bearer do servidor MCP (REQ-062):
- geração com segredo ``secrets.token_urlsafe(32)``, exibido **uma única
  vez** na criação; o banco guarda apenas o hash SHA-256;
- validação em tempo constante (hash primeiro; confirmação final com
  ``hmac.compare_digest``); token desconhecido/revogado → ``None``;
- revogação pelo dono (idempotente) e auditoria de criação/revogação —
  **sem** token nem hash nos payloads/logs (REQ-063, RNF-015).

``McpServerAdminService`` — toggle do servidor no app (REQ-064): linha
única de ``mcp_server_config``, auditada como ``mcp_server_config_updated``
(sem segredos); o servidor só responde com este toggle **e** o env
``HANNA_MCP_SERVER_ENABLED`` ligados (decisão 1 do plano).

# SDD: REQ-062, REQ-063, REQ-064, RNF-015, AC-076, AC-077, AC-078
"""

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from hanna.features.activities.repository import AuditLogRepository
from hanna.features.mcp.models import McpServerConfigState, McpToken
from hanna.features.mcp.repository import McpServerConfigRepository, McpTokenRepository
from hanna.shared.db import DatabasePool
from hanna.shared.logging import get_logger

logger = get_logger(__name__)

#: Bytes do segredo do token bearer (32 bytes → ~43 chars urlsafe).
_TOKEN_BYTES = 32


def generate_token() -> str:
    """Gera o segredo do token bearer (exibido uma única vez na criação)."""
    return secrets.token_urlsafe(_TOKEN_BYTES)


def hash_token(token: str) -> str:
    """SHA-256 (hexdigest) do token — o banco nunca guarda o token cru."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class CreatedMcpToken:
    """Resultado da criação: token persistido + segredo (exibido 1×)."""

    token: McpToken
    plaintext: str


@dataclass(frozen=True)
class McpTokenSummary:
    """Projeção segura para listagem — **sem** hash (AC-076/RNF-015)."""

    id: UUID
    label: str
    created_at: datetime
    revoked: bool


class McpTokenService:
    """Regras de tokens bearer do servidor MCP (REQ-062)."""

    def __init__(
        self,
        pool: DatabasePool,
        tokens: McpTokenRepository,
        audit: AuditLogRepository,
    ) -> None:
        self._pool = pool
        self._tokens = tokens
        self._audit = audit

    async def create(self, *, label: str, actor: str = "user") -> CreatedMcpToken:
        """Gera e persiste um token (hash only); retorna o segredo 1×.

        A criação e a auditoria são atômicas (mesma transação). O payload
        de auditoria leva apenas o ``label`` — nunca o token nem o hash
        (REQ-063/RNF-015).
        """
        plaintext = generate_token()
        token_hash = hash_token(plaintext)
        async with self._pool.transaction() as conn:
            token = await self._tokens.create(conn, label=label, token_hash=token_hash)
            await self._audit.record(
                actor=actor,
                action="mcp_token_created",
                target=str(token.id),
                payload={"label": label},
                conn=conn,
            )
        logger.info("mcp_token_created", token_id=str(token.id))
        return CreatedMcpToken(token=token, plaintext=plaintext)

    async def list_tokens(
        self, *, limit: int = 100, offset: int = 0
    ) -> list[McpTokenSummary]:
        """Lista tokens (id/label/created/revoked) — sem hash (AC-076)."""
        tokens, _total = await self._tokens.list_page(limit=limit, offset=offset)
        return [
            McpTokenSummary(
                id=token.id,
                label=token.label,
                created_at=token.created_at,
                revoked=token.revoked_at is not None,
            )
            for token in tokens
        ]

    async def verify(self, plaintext: str) -> McpToken | None:
        """Valida um bearer apresentado (tempo constante; RNF-015).

        O token é hasheado antes da comparação (o segredo nunca é comparado
        em claro) e a confirmação final usa :func:`hmac.compare_digest`.

        Returns:
            O token quando ativo; ``None`` quando desconhecido/revogado/vazio.
        """
        if not plaintext:
            return None
        token_hash = hash_token(plaintext)
        token = await self._tokens.find_by_token_hash(token_hash)
        if token is None or token.revoked_at is not None:
            return None
        if not hmac.compare_digest(token.token_hash, token_hash):
            return None
        return token

    async def revoke(self, token_id: UUID, *, actor: str = "user") -> bool:
        """Revoga um token pelo dono (AC-076); idempotente.

        Returns:
            True quando o token transicionou de ativo para revogado.
        """
        async with self._pool.transaction() as conn:
            revoked = await self._tokens.revoke(conn, token_id)
            if revoked:
                await self._audit.record(
                    actor=actor,
                    action="mcp_token_revoked",
                    target=str(token_id),
                    conn=conn,
                )
        logger.info("mcp_token_revoked", token_id=str(token_id), revoked=revoked)
        return revoked


class McpServerAdminService:
    """Toggle do servidor MCP da HANNA no app (REQ-064).

    O toggle é a camada de app; a camada de deployment é o env
    ``HANNA_MCP_SERVER_ENABLED``. O mount MCP só responde com ambas
    ligadas (decisão 1 do plano); toda alteração é auditada
    (``mcp_server_config_updated`` — sem segredos no payload).
    """

    def __init__(
        self,
        pool: DatabasePool,
        config: McpServerConfigRepository,
        audit: AuditLogRepository,
    ) -> None:
        self._pool = pool
        self._config = config
        self._audit = audit

    async def get_state(self) -> McpServerConfigState:
        """Estado atual do toggle no app."""
        return McpServerConfigState(enabled=await self._config.get_enabled())

    async def set_enabled(
        self, enabled: bool, *, actor: str = "user"
    ) -> McpServerConfigState:
        """Liga/desliga o servidor no app (toggle do dono) e audita."""
        async with self._pool.transaction() as conn:
            await self._config.set_enabled(conn, enabled)
            await self._audit.record(
                actor=actor,
                action="mcp_server_config_updated",
                target="1",
                payload={"enabled": enabled},
                conn=conn,
            )
        logger.info("mcp_server_config_updated", enabled=enabled)
        return McpServerConfigState(enabled=enabled)
