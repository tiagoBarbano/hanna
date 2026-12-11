"""Repositório de tokens e configuração do servidor MCP (asyncpg).

Cobre a tabela ``mcp_tokens`` (V014): somente o hash SHA-256 do token é
persistido (``token_hash`` UNIQUE); o token cru nunca é armazenado
(REQ-062, RNF-015). A revogação (``revoked_at``) é feita pelo dono e
torna o token inutilizável na validação (AC-076).

``McpServerConfigRepository`` cobre ``mcp_server_config`` (linha única):
o toggle do dono que, combinado com o env de deployment, decide se o
servidor responde (REQ-064).

# SDD: REQ-062, RNF-015, AC-076, REQ-064
"""

from datetime import datetime
from uuid import UUID

import asyncpg

from hanna.features.mcp.models import McpToken
from hanna.shared.db import DatabasePool
from hanna.shared.mapping import map_rows

_TOKEN_COLUMNS = "id, label, token_hash, created_at, revoked_at"


class McpTokenRepository:
    """Persistência de tokens bearer do servidor MCP (hash only)."""

    def __init__(self, pool: DatabasePool) -> None:
        self._pool = pool

    async def create(
        self, conn: asyncpg.Connection, *, label: str, token_hash: str
    ) -> McpToken:
        """Insere um token (hash); ``created_at`` vem do default do banco."""
        row = await conn.fetchrow(
            "INSERT INTO mcp_tokens (label, token_hash) VALUES ($1, $2) "
            f"RETURNING {_TOKEN_COLUMNS}",
            label,
            token_hash,
        )
        token = _row_to_token(row)
        if token is None:  # pragma: no cover — INSERT RETURNING sempre retorna
            raise RuntimeError("INSERT em mcp_tokens não retornou linha")
        return token

    async def find_by_token_hash(self, token_hash: str) -> McpToken | None:
        """Busca por hash (inclui revogados — a revogação é decidida na
        camada de serviço, que também confirma em tempo constante)."""
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                f"SELECT {_TOKEN_COLUMNS} FROM mcp_tokens WHERE token_hash = $1",
                token_hash,
            )
        return _row_to_token(row)

    async def list_page(
        self, *, limit: int = 50, offset: int = 0
    ) -> tuple[list[McpToken], int]:
        """Lista tokens paginados (mais recentes primeiro) com total."""
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                "SELECT "
                f"{_TOKEN_COLUMNS} FROM mcp_tokens "
                "ORDER BY created_at DESC, id DESC LIMIT $1 OFFSET $2",
                limit,
                offset,
            )
            total = await conn.fetchval("SELECT COUNT(*) FROM mcp_tokens")
        return map_rows(rows, _row_to_token), int(total or 0)

    async def revoke(self, conn: asyncpg.Connection, token_id: UUID) -> bool:
        """Marca ``revoked_at = now()`` se o token ainda estiver ativo.

        Returns:
            True quando a linha transicionou de ativa para revogada
            (idempotente: token inexistente ou já revogado → False).
        """
        result = await conn.execute(
            "UPDATE mcp_tokens SET revoked_at = now() "
            "WHERE id = $1 AND revoked_at IS NULL",
            token_id,
        )
        return int(result.split()[-1]) > 0


class McpServerConfigRepository:
    """Persistência do toggle do servidor MCP da HANNA no app (REQ-064).

    Tabela ``mcp_server_config`` de linha única (``id = 1``); a V014 já
    semeia ``enabled = FALSE`` (opt-in). A leitura é feita a cada requisição
    do mount MCP para que desligar tenha efeito imediato (sem cache).
    """

    def __init__(self, pool: DatabasePool) -> None:
        self._pool = pool

    async def get_enabled(self) -> bool:
        """Estado atual do toggle; ausente no banco → ``False`` (fail-closed)."""
        async with self._pool.connection() as conn:
            row = await conn.fetchval(
                "SELECT enabled FROM mcp_server_config WHERE id = 1"
            )
        return bool(row)

    async def set_enabled(self, conn: asyncpg.Connection, enabled: bool) -> None:
        """Atualiza a linha única (``conn`` permite a transação do chamador)."""
        await conn.execute(
            "INSERT INTO mcp_server_config (id, enabled) VALUES (1, $1) "
            "ON CONFLICT (id) DO UPDATE SET enabled = $1",
            enabled,
        )


def _row_to_token(row: asyncpg.Record | None) -> McpToken | None:
    if row is None:
        return None
    created_at: datetime = row["created_at"]
    revoked_at: datetime | None = row["revoked_at"]
    return McpToken(
        id=row["id"],
        label=row["label"],
        token_hash=row["token_hash"],
        created_at=created_at,
        revoked_at=revoked_at,
    )
