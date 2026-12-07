"""DTOs Pydantic v2 da feature de notificações (plano §4.3)."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class NotificationResponse(BaseModel):
    """Resposta com uma notificação in-app (RN-007)."""

    id: UUID = Field(description="Identificador da notificação.")
    kind: str = Field(description="Tipo da notificação (ex.: ``suggestion``).")
    message: str = Field(description="Mensagem exibida no chat/dashboard.")
    read: bool = Field(description="Situação de leitura.")
    created_at: datetime = Field(description="Instante de criação.")


class NotificationListResponse(BaseModel):
    """Listagem paginada de notificações."""

    items: list[NotificationResponse]
    total: int
    limit: int
    offset: int
