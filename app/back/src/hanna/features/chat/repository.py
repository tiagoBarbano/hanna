"""Repositório do transporte SSE do chat (plano §2.10/§4.6).

O banco é a fonte de verdade das mensagens/atividades e o SSE é transporte
descartável: o tailer consulta novas linhas a partir de um cursor
``(created_at, id)`` — estável mesmo com UUIDs não ordenáveis.
"""

# SDD: REQ-002, AC-002
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import asyncpg

from hanna.shared.db import DatabasePool
from hanna.shared.mapping import map_rows

#: Cursor inicial (mais antigo possível) para o primeiro passe do tailer.
INITIAL_CURSOR_TS = datetime.min.replace(tzinfo=UTC)
INITIAL_CURSOR_ID = UUID(int=0)


@dataclass(frozen=True)
class ChatMessageRow:
    """Linha de mensagem para o stream SSE (sem entidade de domínio cheia)."""

    id: UUID
    role: str
    content: str
    created_at: datetime
    metrics: dict[str, Any] | None = None


@dataclass(frozen=True)
class ChatActivityRow:
    """Evento de atividade vinculado à conversa (payload->conversation_id)."""

    id: UUID
    activity_id: UUID
    event_type: str
    payload: dict[str, Any]
    created_at: datetime


class ConversationEventRepository:
    """Consultas de tailer: mensagens novas + eventos de atividade da conversa."""

    def __init__(self, pool: DatabasePool) -> None:
        self._pool = pool

    async def poll_messages(
        self,
        conversation_id: UUID,
        *,
        after_ts: datetime,
        after_id: UUID,
        limit: int = 100,
    ) -> list[ChatMessageRow]:
        """Mensagens da conversa posteriores ao cursor ``(after_ts, after_id)``."""
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                "SELECT id, role, content, created_at, metrics FROM messages "
                "WHERE conversation_id = $1 "
                "AND (created_at, id) > ($2, $3) "
                "ORDER BY created_at, id LIMIT $4",
                conversation_id,
                after_ts,
                after_id,
                limit,
            )
        return map_rows(rows, _row_to_chat_message)

    async def poll_activity_events(
        self,
        conversation_id: UUID,
        *,
        after_ts: datetime,
        after_id: UUID,
        limit: int = 100,
    ) -> list[ChatActivityRow]:
        """Eventos de atividades cuja ``payload->>'conversation_id'`` é a conversa."""
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                "SELECT ae.id, ae.activity_id, ae.event_type, ae.payload, "
                "ae.created_at FROM activity_events ae "
                "JOIN activities a ON a.id = ae.activity_id "
                "WHERE a.payload->>'conversation_id' = $1 "
                "AND (ae.created_at, ae.id) > ($2, $3) "
                "ORDER BY ae.created_at, ae.id LIMIT $4",
                # payload->>'conversation_id' é texto: asyncpg exige str.
                str(conversation_id),
                after_ts,
                after_id,
                limit,
            )
        return map_rows(rows, _row_to_chat_activity)


def _row_to_chat_message(row: asyncpg.Record | None) -> ChatMessageRow | None:
    if row is None:
        return None
    return ChatMessageRow(
        id=row["id"],
        role=row["role"],
        content=row["content"],
        created_at=row["created_at"],
        metrics=row["metrics"],
    )


def _row_to_chat_activity(row: asyncpg.Record | None) -> ChatActivityRow | None:
    if row is None:
        return None
    return ChatActivityRow(
        id=row["id"],
        activity_id=row["activity_id"],
        event_type=row["event_type"],
        payload=row["payload"],
        created_at=row["created_at"],
    )
