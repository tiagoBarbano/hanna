"""Repositório de tokens e configuração do servidor MCP (asyncpg).

Cobre a tabela ``mcp_tokens`` (V014): somente o hash SHA-256 do token é
persistido (``token_hash`` UNIQUE); o token cru nunca é armazenado
(REQ-062, RNF-015). A revogação (``revoked_at``) é feita pelo dono e
torna o token inutilizável na validação (AC-076).

``McpServerConfigRepository`` cobre ``mcp_server_config`` (linha única):
o toggle do dono que, combinado com o env de deployment, decide se o
servidor responde (REQ-064).

``McpServerRepository`` cobre ``mcp_servers`` (REQ-065): servidores MCP
externos com credencial criptografada (Fernet — o banco nunca guarda o
valor em claro; REQ-068). A remoção cascateia ferramentas/grants/execuções
(``ON DELETE CASCADE`` na V014 — decisão 8 do plano).

# SDD: REQ-062, RNF-015, AC-076, REQ-064, REQ-065, REQ-068
"""

from datetime import datetime
from typing import Any
from uuid import UUID

import asyncpg

from hanna.features.mcp.models import McpServer, McpToken
from hanna.shared.db import DatabasePool
from hanna.shared.mapping import map_rows

_TOKEN_COLUMNS = "id, label, token_hash, created_at, revoked_at"

_SERVER_COLUMNS = "id, name, url, credential_encrypted, enabled, created_at, updated_at"


class _Unset:
    """Sentinela de "campo não informado" em atualizações parciais."""


UNSET = _Unset()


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


class McpServerRepository:
    """Persistência de servidores MCP externos (REQ-065).

    A credencial chega já criptografada (Fernet — vault no service); este
    repositório nunca vê o valor em claro.
    """

    def __init__(self, pool: DatabasePool) -> None:
        self._pool = pool

    async def create(
        self,
        conn: asyncpg.Connection,
        *,
        name: str,
        url: str,
        credential_encrypted: str | None,
    ) -> McpServer:
        """Insere um servidor (``enabled=TRUE`` — cadastro é ação explícita
        do dono; RN-029)."""
        row = await conn.fetchrow(
            "INSERT INTO mcp_servers (name, url, credential_encrypted) "
            f"VALUES ($1, $2, $3) RETURNING {_SERVER_COLUMNS}",
            name,
            url,
            credential_encrypted,
        )
        server = _row_to_server(row)
        if server is None:  # pragma: no cover — INSERT RETURNING sempre retorna
            raise RuntimeError("INSERT em mcp_servers não retornou linha")
        return server

    async def find_by_id(self, server_id: UUID) -> McpServer | None:
        """Busca servidor por id."""
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                f"SELECT {_SERVER_COLUMNS} FROM mcp_servers WHERE id = $1",
                server_id,
            )
        return _row_to_server(row)

    async def find_by_name(self, name: str) -> McpServer | None:
        """Busca servidor por nome (``UNIQUE``)."""
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                f"SELECT {_SERVER_COLUMNS} FROM mcp_servers WHERE name = $1", name
            )
        return _row_to_server(row)

    async def list_all(self) -> list[McpServer]:
        """Lista todos os servidores (ordem alfabética por nome)."""
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                f"SELECT {_SERVER_COLUMNS} FROM mcp_servers ORDER BY name"
            )
        return map_rows(rows, _row_to_server)

    async def update(
        self,
        conn: asyncpg.Connection,
        server_id: UUID,
        *,
        url: str | _Unset = UNSET,
        credential_encrypted: str | None | _Unset = UNSET,
        enabled: bool | _Unset = UNSET,
    ) -> McpServer | None:
        """Atualização parcial (apenas campos informados; ``updated_at``).

        ``credential_encrypted=None`` explícito **remove** a credencial
        (servidor passa a sem auth); ``UNSET`` mantém o valor atual.
        """
        sets: list[str] = ["updated_at = now()"]
        params: list[Any] = []
        if not isinstance(url, _Unset):
            params.append(url)
            sets.append(f"url = ${len(params)}")
        if not isinstance(credential_encrypted, _Unset):
            params.append(credential_encrypted)
            sets.append(f"credential_encrypted = ${len(params)}")
        if not isinstance(enabled, _Unset):
            params.append(enabled)
            sets.append(f"enabled = ${len(params)}")
        if len(params) == 0:  # pragma: no cover — router exige ≥1 campo
            raise ValueError("nenhum campo informado para atualização")
        params.append(server_id)
        row = await conn.fetchrow(
            f"UPDATE mcp_servers SET {', '.join(sets)} "
            f"WHERE id = ${len(params)} RETURNING {_SERVER_COLUMNS}",
            *params,
        )
        return _row_to_server(row)

    async def delete(self, conn: asyncpg.Connection, server_id: UUID) -> bool:
        """Remove o servidor; ferramentas/grants/execuções cascateiam
        (V014 — decisão 8). Retorna se a linha existiu."""
        result = await conn.execute("DELETE FROM mcp_servers WHERE id = $1", server_id)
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


def _row_to_server(row: asyncpg.Record | None) -> McpServer | None:
    if row is None:
        return None
    created_at: datetime = row["created_at"]
    updated_at: datetime = row["updated_at"]
    return McpServer(
        id=row["id"],
        name=row["name"],
        url=row["url"],
        credential_encrypted=row["credential_encrypted"],
        enabled=bool(row["enabled"]),
        created_at=created_at,
        updated_at=updated_at,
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
