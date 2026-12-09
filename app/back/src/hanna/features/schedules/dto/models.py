"""DTOs Pydantic v2 da feature de agendamentos (plano §4.1)."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

ScheduleTaskKind = Literal["analise_local", "comando_local"]
ScheduleStatus = Literal["ATIVO", "PAUSADO", "CANCELADO"]
ScheduleRunStatus = Literal[
    "PENDENTE", "EM_ANDAMENTO", "CONCLUIDA", "FALHOU", "CANCELADA"
]

#: Provedores externos declaráveis (registro fechado — §2.2/V-03).
#: SDD: REQ-025 ("site" adicionado pela V012, R-06 — coordenado com zod + CHECK).
ExternalProviderName = Literal["coingecko", "site"]


class ScheduleCreateRequest(BaseModel):
    """Corpo de criação de agendamento (REQ-016/RN-012)."""

    title: str = Field(min_length=1, max_length=500)
    instructions: str = Field(
        default="", max_length=5000, description="Instruções para a execução."
    )
    task_kind: ScheduleTaskKind = Field(
        default="analise_local",
        description="Tipo da tarefa (enum fechado — decisão V-02).",
    )
    cron_expression: str = Field(min_length=1, max_length=120)
    timezone: str | None = Field(
        default=None,
        max_length=64,
        description="Timezone IANA; default da configuração quando omitido.",
    )
    external_provider: ExternalProviderName | None = Field(
        default=None,
        description="Acesso externo opt-in por agendamento (AC-028/AC-029).",
    )
    external_config: dict[str, Any] | None = Field(
        default=None, description="Parâmetros declarativos do provedor."
    )


class ScheduleUpdateRequest(BaseModel):
    """Corpo de edição de agendamento (premissa P5/V-01)."""

    title: str | None = Field(default=None, min_length=1, max_length=500)
    instructions: str | None = Field(default=None, max_length=5000)
    task_kind: ScheduleTaskKind | None = None
    cron_expression: str | None = Field(default=None, min_length=1, max_length=120)
    timezone: str | None = Field(default=None, max_length=64)
    external_provider: ExternalProviderName | None = Field(default=None)
    external_config: dict[str, Any] | None = Field(default=None)


class ScheduleResponse(BaseModel):
    """Agendamento retornado pela API (entidade de banco nunca exposta)."""

    id: UUID
    title: str
    instructions: str
    task_kind: ScheduleTaskKind
    cron_expression: str
    timezone: str
    external_provider: ExternalProviderName | None
    external_config: dict[str, Any]
    status: ScheduleStatus
    next_run_at: datetime | None
    last_run_at: datetime | None
    created_at: datetime
    updated_at: datetime | None


class ScheduleListResponse(BaseModel):
    """Página de agendamentos com total."""

    items: list[ScheduleResponse]
    total: int


class ScheduleRunResponse(BaseModel):
    """Execução de agendamento (estado rastreável — REQ-020)."""

    id: UUID
    schedule_id: UUID
    scheduled_at: datetime
    status: ScheduleRunStatus
    result: dict[str, Any] | None
    error: str | None
    activity_id: UUID | None
    job_id: UUID | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime
    updated_at: datetime | None


class ScheduleRunListResponse(BaseModel):
    """Página de execuções com total."""

    items: list[ScheduleRunResponse]
    total: int
