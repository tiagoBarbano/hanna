"""Serviço de notificações in-app (plano §4.5 — passo 11).

RN-007: notificações exclusivamente in-app (chat e dashboard). O serviço
não possui dependência de canal externo — não existe adaptador de envio
por e-mail/telegram/push em nenhum ponto do pacote (AC-023).
"""

# SDD: RN-007, REQ-015, AC-023
from uuid import UUID

from hanna.features.notifications.repository import (
    Notification,
    NotificationRepository,
)
from hanna.shared.exceptions import NotFoundError


class NotificationService:
    """Operações de notificações (criação exclusiva in-app)."""

    def __init__(self, repository: NotificationRepository) -> None:
        self._repository = repository

    async def notify(self, *, kind: str, message: str) -> Notification:
        """Cria uma notificação in-app (único canal do MVP — RN-007)."""
        return await self._repository.create(kind=kind, message=message)

    async def list_page(
        self,
        *,
        kind: str | None = None,
        unread_only: bool = False,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Notification], int]:
        """Lista notificações paginadas (filtros opcionais)."""
        return await self._repository.list_page(
            kind=kind, unread_only=unread_only, limit=limit, offset=offset
        )

    async def get(self, notification_id: UUID) -> Notification:
        """Obtém uma notificação (404 quando inexistente)."""
        notification = await self._repository.get(notification_id)
        if notification is None:
            msg = f"notificação {notification_id} não encontrada"
            raise NotFoundError(msg)
        return notification

    async def mark_read(self, notification_id: UUID) -> Notification:
        """Marca como lida (404 quando inexistente)."""
        if await self._repository.get(notification_id) is None:
            msg = f"notificação {notification_id} não encontrada"
            raise NotFoundError(msg)
        await self._repository.mark_read(notification_id)
        return await self.get(notification_id)
