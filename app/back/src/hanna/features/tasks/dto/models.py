"""DTOs Pydantic v2 da feature de tarefas (plano §4.3)."""

from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


def _validate_due_date_not_past(value: date | None) -> date | None:
    """Rejeita prazos em datas passadas (decisão do Product Owner em 2026-12-07).

    A data atual é aceita. A comparação usa a data do servidor; o fuso do
    perfil do usuário fica para a Fase 5 (decisão registrada na spec).
    """
    if value is not None and value < date.today():
        raise ValueError("O prazo não pode ser uma data passada.")
    return value


TaskPriority = Literal["baixa", "media", "alta"]
TaskStatus = Literal["ABERTA", "EM_ANDAMENTO", "CONCLUIDA", "CANCELADA"]


class TaskCreateRequest(BaseModel):
    """Corpo de criação de tarefa (REQ-011)."""

    title: str = Field(min_length=1, max_length=500)
    description: str | None = Field(
        default=None, max_length=5000, description="Detalhes opcionais."
    )
    priority: TaskPriority = Field(
        default="media", description="Prioridade baixa/media/alta."
    )
    category: str = Field(
        default="", max_length=200, description="Categoria da tarefa."
    )
    due_date: date | None = Field(default=None, description="Prazo opcional da tarefa.")
    project_id: UUID | None = Field(
        default=None, description="Projeto ao qual a tarefa pertence."
    )

    @field_validator("due_date")
    @classmethod
    def _due_date_not_past(cls, value: date | None) -> date | None:
        return _validate_due_date_not_past(value)


class TaskUpdateRequest(BaseModel):
    """Corpo de atualização parcial de tarefa (REQ-011).

    ``due_date``/``project_id`` aceitam ``null`` para limpar o campo.
    """

    title: str | None = Field(default=None, min_length=1, max_length=500)
    description: str | None = Field(default=None, max_length=5000)
    priority: TaskPriority | None = None
    category: str | None = Field(
        default=None, max_length=200, description="Categoria da tarefa."
    )
    due_date: date | None = None
    project_id: UUID | None = None
    status: TaskStatus | None = Field(
        default=None, description="Novo status (máquina da REQ-011)."
    )

    @field_validator("due_date")
    @classmethod
    def _due_date_not_past(cls, value: date | None) -> date | None:
        return _validate_due_date_not_past(value)


class TaskResponse(BaseModel):
    """Resposta com uma tarefa (projeção de leitura)."""

    id: UUID
    project_id: UUID | None
    project_name: str | None = None
    title: str
    description: str | None
    priority: TaskPriority
    category: str
    status: TaskStatus
    due_date: date | None
    created_at: datetime
    updated_at: datetime


class TaskListResponse(BaseModel):
    """Listagem de tarefas."""

    items: list[TaskResponse]
    total: int


class TaskEventResponse(BaseModel):
    """Evento do histórico imutável de uma tarefa (AC-012)."""

    id: UUID
    task_id: UUID
    event_type: str
    payload: dict[str, Any]
    created_at: datetime


class TaskHistoryResponse(BaseModel):
    """Histórico imutável de uma tarefa (AC-012)."""

    items: list[TaskEventResponse]
    total: int


class ProjectCreateRequest(BaseModel):
    """Corpo de criação de projeto mínimo (REQ-011)."""

    name: str = Field(min_length=1, max_length=200)


class ProjectResponse(BaseModel):
    """Resposta com um projeto mínimo (REQ-011)."""

    id: UUID
    name: str
    created_at: datetime


class ProjectListResponse(BaseModel):
    """Listagem de projetos."""

    items: list[ProjectResponse]
    total: int
