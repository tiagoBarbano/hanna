"""DTOs Pydantic v2 — ferramentas e permissões (plano §4.3)."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

PermissionLevel = Literal["LIVRE", "CONDICIONADA", "PROTEGIDA"]


class ToolPermissionResponse(BaseModel):
    """Grant de permissão de uma ferramenta."""

    id: UUID = Field(description="Identificador do grant.")
    tool_id: UUID = Field(description="Ferramenta do grant.")
    agent_id: UUID | None = Field(
        default=None, description="Agente do grant (None = grant global)."
    )
    permission: PermissionLevel = Field(description="Nível de autonomia (RN-001).")


class ToolResponse(BaseModel):
    """Ferramenta da allowlist com seus grants."""

    id: UUID = Field(description="Identificador da ferramenta.")
    name: str = Field(description="Nome único da ferramenta.")
    description: str = Field(description="Descrição da ferramenta.")
    enabled: bool = Field(description="Se a ferramenta está habilitada.")
    permissions: list[ToolPermissionResponse] = Field(
        default_factory=list, description="Grants de permissão da ferramenta."
    )


class ToolListResponse(BaseModel):
    """Listagem paginada de ferramentas."""

    items: list[ToolResponse]
    total: int
    limit: int
    offset: int


class ToolPermissionUpdateRequest(BaseModel):
    """Corpo do PATCH de permissão (RN-001/008, AC-009/024/025)."""

    permission: PermissionLevel = Field(
        description="Novo nível de autonomia da ferramenta."
    )
    agent_id: UUID | None = Field(
        default=None,
        description=(
            "Agente alvo da permissão; None define o grant global. "
            "Permite revogação/ajuste por agente ou ferramenta."
        ),
    )
