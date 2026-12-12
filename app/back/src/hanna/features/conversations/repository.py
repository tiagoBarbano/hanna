"""Repositório de conversas e mensagens (asyncpg; plano §4.6).

Tabelas ``conversations``/``messages`` da migration V003 (REQ-002/004):
histórico de conversas e recuperação de contexto persistente.
"""

# SDD: REQ-002, REQ-004, AC-002, AC-004
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

import asyncpg

from hanna.shared.db import DatabasePool
from hanna.shared.mapping import map_rows

_CONVERSATION_COLUMNS = (
    "id, user_id, title, created_at, updated_at, model_id, agent_id"
)
_MESSAGE_COLUMNS = "id, conversation_id, role, content, created_at, metrics"

#: Colunas editáveis por PATCH parcial (seleção — REQ-074/076).
_CONVERSATION_PATCH_COLUMNS = frozenset({"title", "model_id", "agent_id"})


@dataclass(frozen=True)
class Conversation:
    """Entidade de domínio ``Conversation`` (REQ-004).

    ``model_id``/``agent_id`` são a seleção da conversa (V015): ``None``
    significa "sem seleção" — o turno usa o modelo padrão (REQ-075) e
    nenhuma persona (comportamento atual — REQ-077).
    """

    id: UUID
    user_id: UUID
    title: str
    created_at: datetime
    updated_at: datetime | None
    model_id: UUID | None = None
    agent_id: UUID | None = None


@dataclass(frozen=True)
class Message:
    """Entidade de domínio ``Message`` (entrada/saída de conversa)."""

    id: UUID
    conversation_id: UUID
    role: str  # "user" | "assistant" | "system"
    content: str
    created_at: datetime
    metrics: dict[str, Any] | None = None


class ConversationRepository:
    """Persistência de conversas do usuário single-user (RN-006)."""

    def __init__(self, pool: DatabasePool) -> None:
        self._pool = pool

    async def create(
        self, *, user_id: UUID, title: str = "", conn: asyncpg.Connection | None = None
    ) -> Conversation:
        """Cria uma conversa; ``conn`` permite criar na transação do chamador."""
        query = (
            "INSERT INTO conversations (user_id, title) VALUES ($1, $2) "
            f"RETURNING {_CONVERSATION_COLUMNS}"
        )
        if conn is not None:
            row = await conn.fetchrow(query, user_id, title)
        else:
            async with self._pool.connection() as c:
                row = await c.fetchrow(query, user_id, title)
        conversation = _row_to_conversation(row)
        if conversation is None:  # pragma: no cover — INSERT RETURNING sempre retorna
            raise RuntimeError("INSERT em conversations não retornou linha")
        return conversation

    async def find_by_id(self, conversation_id: UUID) -> Conversation | None:
        """Busca conversa por id."""
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                f"SELECT {_CONVERSATION_COLUMNS} FROM conversations WHERE id = $1",
                conversation_id,
            )
        return _row_to_conversation(row)

    async def list_for_user(
        self, user_id: UUID, *, limit: int = 50, offset: int = 0
    ) -> tuple[list[Conversation], int]:
        """Lista conversas do usuário (mais recentes primeiro) com total."""
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                f"SELECT {_CONVERSATION_COLUMNS} FROM conversations "
                "WHERE user_id = $1 "
                "ORDER BY COALESCE(updated_at, created_at) DESC "
                "LIMIT $2 OFFSET $3",
                user_id,
                limit,
                offset,
            )
            total = await conn.fetchval(
                "SELECT COUNT(*) FROM conversations WHERE user_id = $1", user_id
            )
        return map_rows(rows, _row_to_conversation), int(total or 0)

    async def delete(self, conversation_id: UUID) -> bool:
        """Exclui a conversa (mensagens caem em cascata — V003)."""
        async with self._pool.connection() as conn:
            result = await conn.execute(
                "DELETE FROM conversations WHERE id = $1", conversation_id
            )
        return int(result.split()[-1]) == 1

    async def set_title(
        self,
        conversation_id: UUID,
        title: str,
        *,
        conn: asyncpg.Connection | None = None,
    ) -> bool:
        """Renomeia a conversa (``conn`` permite usar a transação do chamador).

        Returns:
            ``True`` se a conversa existia e foi renomeada.
        """
        query = "UPDATE conversations SET title = $2, updated_at = now() WHERE id = $1"
        if conn is not None:
            result: str = await conn.execute(query, conversation_id, title)
        else:
            async with self._pool.connection() as acquired:
                result = await acquired.execute(query, conversation_id, title)
        return result.split()[-1] != "0"

    async def touch(self, conversation_id: UUID, *, conn: asyncpg.Connection) -> None:
        """Atualiza ``updated_at`` da conversa (dentro da transação)."""
        await conn.execute(
            "UPDATE conversations SET updated_at = now() WHERE id = $1",
            conversation_id,
        )

    async def update_fields(
        self, conversation_id: UUID, fields: dict[str, Any]
    ) -> bool:
        """Aplica um PATCH parcial (título e/ou seleção — REQ-074/076).

        Args:
            conversation_id: Conversa alvo.
            fields: Coluna → valor (apenas ``title``/``model_id``/``agent_id``;
                ``model_id``/``agent_id`` aceitam ``None`` para limpar a
                seleção). Validação de existência das referências é feita
                pelo serviço antes de chamar este método.

        Returns:
            ``True`` se a conversa existia e foi atualizada.
        """
        if not fields:
            return True
        unknown = set(fields) - _CONVERSATION_PATCH_COLUMNS
        if unknown:
            raise ValueError(f"colunas não editáveis: {sorted(unknown)}")
        sets: list[str] = []
        args: list[Any] = []
        for column, value in fields.items():
            args.append(value)
            sets.append(f"{column} = ${len(args)}")
        query = (
            f"UPDATE conversations SET {', '.join(sets)}, updated_at = now() "
            f"WHERE id = ${len(args) + 1}"
        )
        async with self._pool.connection() as conn:
            result: str = await conn.execute(query, *args, conversation_id)
        return result.split()[-1] != "0"


class MessageRepository:
    """Persistência de mensagens (histórico e contexto — REQ-004)."""

    def __init__(self, pool: DatabasePool) -> None:
        self._pool = pool

    async def create(
        self,
        conn: asyncpg.Connection,
        *,
        conversation_id: UUID,
        role: str,
        content: str,
        metrics: dict[str, Any] | None = None,
    ) -> Message:
        """Cria mensagem DENTRO da transação recebida (outbox consistente).

        Args:
            metrics: Métricas de geração persistidas junto (apenas assistente;
                ``None`` para mensagens sem métricas — user/system).
        """
        row = await conn.fetchrow(
            "INSERT INTO messages (conversation_id, role, content, metrics) "
            "VALUES ($1, $2, $3, $4) "
            f"RETURNING {_MESSAGE_COLUMNS}",
            conversation_id,
            role,
            content,
            metrics,
        )
        message = _row_to_message(row)
        if message is None:  # pragma: no cover — INSERT RETURNING sempre retorna
            raise RuntimeError("INSERT em messages não retornou linha")
        return message

    async def list_by_conversation(
        self, conversation_id: UUID, *, limit: int | None = None
    ) -> list[Message]:
        """Lista mensagens da conversa em ordem cronológica.

        Args:
            conversation_id: Conversa alvo.
            limit: Quando informado, retorna as ``limit`` mensagens mais
                recentes em ordem cronológica (janela de contexto).
        """
        query = (
            f"SELECT {_MESSAGE_COLUMNS} FROM messages "
            "WHERE conversation_id = $1 ORDER BY created_at, id"
        )
        params: list[Any] = [conversation_id]
        if limit is not None:
            # Subconsulta inverte a ordem para pegar as últimas e re-inverte.
            query = (
                f"SELECT {_MESSAGE_COLUMNS} FROM ("
                f"SELECT {_MESSAGE_COLUMNS} FROM messages "
                "WHERE conversation_id = $1 "
                "ORDER BY created_at DESC, id DESC LIMIT $2"
                ") recent ORDER BY created_at, id"
            )
            params.append(limit)
        async with self._pool.connection() as conn:
            rows = await conn.fetch(query, *params)
        return map_rows(rows, _row_to_message)

    async def find_by_id(self, message_id: UUID) -> Message | None:
        """Busca mensagem por id."""
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                f"SELECT {_MESSAGE_COLUMNS} FROM messages WHERE id = $1", message_id
            )
        return _row_to_message(row)


def _row_to_conversation(row: asyncpg.Record | None) -> Conversation | None:
    if row is None:
        return None
    return Conversation(
        id=row["id"],
        user_id=row["user_id"],
        title=row["title"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        model_id=row["model_id"],
        agent_id=row["agent_id"],
    )


def _row_to_message(row: asyncpg.Record | None) -> Message | None:
    if row is None:
        return None
    return Message(
        id=row["id"],
        conversation_id=row["conversation_id"],
        role=row["role"],
        content=row["content"],
        created_at=row["created_at"],
        metrics=row["metrics"],
    )
