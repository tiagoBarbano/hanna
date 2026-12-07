"""DTOs Pydantic v2 — agentes e execuções (plano §4.3)."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

RunStatus = Literal["QUEUED", "RUNNING", "SUCCEEDED", "FAILED", "CANCELLED"]
LogLevel = Literal["debug", "info", "warning", "error"]


class AgentCreateRequest(BaseModel):
    """Corpo de criação de agente (REQ-007)."""

    name: str = Field(min_length=1, max_length=200)
    specialty: str = Field(
        default="", max_length=500, description="Especialidade do agente."
    )
    instructions: str = Field(
        default="", max_length=5000, description="Instruções do sistema."
    )
    settings: dict[str, Any] = Field(
        default_factory=dict, description="Configurações livres do agente."
    )


class AgentUpdateRequest(BaseModel):
    """Corpo de atualização parcial de agente (REQ-007)."""

    name: str | None = Field(default=None, min_length=1, max_length=200)
    specialty: str | None = Field(default=None, max_length=500)
    instructions: str | None = Field(default=None, max_length=5000)
    settings: dict[str, Any] | None = None


class AgentResponse(BaseModel):
    """Resposta com um agente (REQ-007)."""

    id: UUID
    name: str
    specialty: str
    instructions: str
    settings: dict[str, Any]
    created_at: datetime
    updated_at: datetime | None


class AgentListResponse(BaseModel):
    """Listagem de agentes."""

    items: list[AgentResponse]
    total: int


class AgentRunCreateRequest(BaseModel):
    """Corpo de disparo de execução de agente (REQ-008)."""

    input: dict[str, Any] = Field(
        default_factory=dict, description="Entrada da execução (ex.: ``input``)."
    )


class AgentRunResponse(BaseModel):
    """Resposta com uma execução de agente (REQ-008)."""

    id: UUID
    agent_id: UUID
    status: RunStatus
    input: dict[str, Any]
    result: dict[str, Any] | None
    error: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class AgentRunListResponse(BaseModel):
    """Listagem de execuções."""

    items: list[AgentRunResponse]
    total: int


class AgentRunLogResponse(BaseModel):
    """Linha de log de uma execução (observabilidade — REQ-008)."""

    id: UUID
    agent_run_id: UUID
    level: LogLevel
    message: str
    created_at: datetime


class AgentRunLogsResponse(BaseModel):
    """Logs de uma execução."""

    items: list[AgentRunLogResponse]
    total: int
