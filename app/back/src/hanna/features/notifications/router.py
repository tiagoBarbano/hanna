"""Rotas de notificações in-app (plano §4.2 — passo 11).

``GET /notifications`` • ``POST /notifications/{id}/read`` — RN-007,
AC-023. Router apenas valida contratos e chama o Service.
"""

# SDD: RN-007, REQ-015, AC-023
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from hanna.features.notifications.dependencies import get_notification_service
from hanna.features.notifications.dto import (
    NotificationListResponse,
    NotificationResponse,
)
from hanna.features.notifications.repository import Notification
from hanna.features.notifications.service import NotificationService

router = APIRouter(prefix="/notifications", tags=["notifications"])


def _to_response(notification: Notification) -> NotificationResponse:
    return NotificationResponse(
        id=notification.id,
        kind=notification.kind,
        message=notification.message,
        read=notification.read,
        created_at=notification.created_at,
    )


@router.get(
    "",
    response_model=NotificationListResponse,
    status_code=status.HTTP_200_OK,
    summary="Lista notificações in-app",
    responses={401: {"description": "Sem sessão válida"}},
)
async def list_notifications(
    service: NotificationService = Depends(get_notification_service),
    kind: Annotated[str | None, Query(max_length=100)] = None,
    unread_only: Annotated[bool, Query()] = False,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> NotificationListResponse:
    """Retorna notificações paginadas (filtros opcionais de kind/leitura)."""
    items, total = await service.list_page(
        kind=kind, unread_only=unread_only, limit=limit, offset=offset
    )
    return NotificationListResponse(
        items=[_to_response(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/{notification_id}/read",
    response_model=NotificationResponse,
    status_code=status.HTTP_200_OK,
    summary="Marca notificação como lida",
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Notificação não encontrada"},
    },
)
async def mark_notification_read(
    notification_id: UUID,
    service: NotificationService = Depends(get_notification_service),
) -> NotificationResponse:
    """Marca a notificação como lida (exclusivamente in-app — RN-007)."""
    return _to_response(await service.mark_read(notification_id))
