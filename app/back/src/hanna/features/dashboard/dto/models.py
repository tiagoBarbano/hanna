"""DTOs Pydantic v2 do dashboard (plano §4.3 — ``DashboardResponse``)."""

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, Field


class DashboardActivityResponse(BaseModel):
    """Atividade em andamento (REQ-013)."""

    id: UUID
    kind: str
    summary: str
    status: str
    created_at: datetime


class DashboardTaskResponse(BaseModel):
    """Tarefa prioritária (REQ-013)."""

    id: UUID
    title: str
    priority: str
    status: str
    due_date: date | None
    created_at: datetime


class DashboardNotificationResponse(BaseModel):
    """Notificação in-app pendente (REQ-013/RN-007)."""

    id: UUID
    kind: str
    message: str
    created_at: datetime


class DashboardAgentResponse(BaseModel):
    """Agente com execução ativa (REQ-013)."""

    id: UUID
    name: str
    run_id: UUID
    run_status: str


class DashboardResponse(BaseModel):
    """Resposta do dashboard — cinco elementos do REQ-013/AC-014."""

    greeting: str = Field(description="Saudação contextual.")
    activities_in_progress: list[DashboardActivityResponse] = Field(
        default_factory=list, description="Atividades em andamento."
    )
    priority_tasks: list[DashboardTaskResponse] = Field(
        default_factory=list, description="Tarefas prioritárias."
    )
    notifications: list[DashboardNotificationResponse] = Field(
        default_factory=list, description="Notificações in-app pendentes."
    )
    active_agents: list[DashboardAgentResponse] = Field(
        default_factory=list, description="Agentes com execução ativa."
    )
