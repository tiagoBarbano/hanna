"""Repositório de notificações in-app (asyncpg, tabela ``notifications``).

RN-007: canal exclusivamente in-app — não existe adaptador de canal
externo; a persistência em ``notifications`` é o único destino
(AC-023).
"""

# SDD: RN-007, REQ-015, AC-023
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

import asyncpg

from hanna.shared.db import DatabasePool
from hanna.shared.mapping import map_rows


@dataclass(frozen=True)
class Notification:
    """Entidade de domínio ``Notification`` (in-app apenas)."""

    id: UUID
    kind: str
    message: str
    read: bool
    created_at: datetime


_NOTIFICATION_COLUMNS = "id, kind, message, read, created_at"


class NotificationRepository:
    """Persistência de notificações in-app."""

    def __init__(self, pool: DatabasePool) -> None:
        self._pool = pool

    async def create(self, *, kind: str, message: str) -> Notification:
        """Cria uma notificação in-app (único caminho de criação)."""
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                "INSERT INTO notifications (kind, message) VALUES ($1, $2) "
                f"RETURNING {_NOTIFICATION_COLUMNS}",
                kind,
                message,
            )
        notification = _row_to_notification(row)
        if notification is None:  # pragma: no cover — INSERT RETURNING
            raise RuntimeError("INSERT em notifications não retornou linha")
        return notification

    async def get(self, notification_id: UUID) -> Notification | None:
        """Obtém uma notificação pelo id."""
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                f"SELECT {_NOTIFICATION_COLUMNS} FROM notifications WHERE id = $1",
                notification_id,
            )
        return _row_to_notification(row)

    async def list_page(
        self,
        *,
        kind: str | None = None,
        unread_only: bool = False,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Notification], int]:
        """Lista notificações paginadas (filtros opcionais de kind/leitura)."""
        conditions: list[str] = []
        params: list[object] = []
        if kind is not None:
            params.append(kind)
            conditions.append(f"kind = ${len(params)}")
        if unread_only:
            conditions.append("read = FALSE")
        where = f" WHERE {' AND '.join(conditions)}" if conditions else ""
        limit_param = len(params) + 1
        offset_param = len(params) + 2
        query = (
            f"SELECT {_NOTIFICATION_COLUMNS} FROM notifications{where} "
            f"ORDER BY created_at DESC, id DESC "
            f"LIMIT ${limit_param} OFFSET ${offset_param}"
        )
        count_query = f"SELECT COUNT(*) FROM notifications{where}"
        async with self._pool.connection() as conn:
            rows = await conn.fetch(query, *params, limit, offset)
            total = await conn.fetchval(count_query, *params)
        return map_rows(rows, _row_to_notification), int(total or 0)

    async def mark_read(self, notification_id: UUID) -> bool:
        """Marca uma notificação como lida; retorna False se inexistente."""
        async with self._pool.connection() as conn:
            result = await conn.execute(
                "UPDATE notifications SET read = TRUE WHERE id = $1",
                notification_id,
            )
        return int(result.split()[-1]) == 1


def _row_to_notification(row: asyncpg.Record | None) -> Notification | None:
    if row is None:
        return None
    return Notification(
        id=row["id"],
        kind=row["kind"],
        message=row["message"],
        read=row["read"],
        created_at=row["created_at"],
    )
