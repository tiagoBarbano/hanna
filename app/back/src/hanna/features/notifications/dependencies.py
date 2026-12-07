"""Dependências FastAPI da feature de notificações."""

from typing import cast

from fastapi import Request

from hanna.features.notifications.service import NotificationService


def get_notification_service(request: Request) -> NotificationService:
    """Retorna o ``NotificationService`` da aplicação."""
    return cast(NotificationService, request.app.state.notification_service)
