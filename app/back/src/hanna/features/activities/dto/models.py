"""DTOs Pydantic v2 da feature de atividades (plano §4.3)."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

ActivityStatus = Literal["EM_ANDAMENTO", "CONCLUIDA", "FALHOU", "CANCELADA"]


class ActivityResponse(BaseModel):
    """Resposta com uma atividade (estado rastreável — REQ-014)."""

    id: UUID = Field(description="Identificador da atividade.")
    kind: str = Field(description="Tipo da atividade.")
    status: ActivityStatus = Field(description="Estado rastreável da atividade.")
    summary: str = Field(description="Resumo legível da atividade.")
    payload: dict[str, Any] = Field(
        default_factory=dict, description="Detalhes estruturados."
    )
    created_at: datetime = Field(description="Instante de criação.")
    updated_at: datetime | None = Field(
        default=None, description="Instante da última mudança de estado."
    )


class ActivityEventResponse(BaseModel):
    """Evento do histórico de uma atividade (REQ-014)."""

    id: UUID
    activity_id: UUID
    event_type: str
    payload: dict[str, Any]
    created_at: datetime


class ActivityDetailResponse(ActivityResponse):
    """Detalhe da atividade com histórico de eventos (AC-015/AC-021)."""

    events: list[ActivityEventResponse] = Field(
        default_factory=list, description="Histórico da atividade."
    )


class ActivityListResponse(BaseModel):
    """Listagem paginada de atividades."""

    items: list[ActivityResponse]
    total: int
    limit: int
    offset: int
