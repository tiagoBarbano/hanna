"""DTOs Pydantic v2 — aprovações por operação (plano §4.3)."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

ApprovalStatus = Literal["PENDENTE", "APROVADA", "REJEITADA", "EXPIRADA"]


class ApprovalRequestResponse(BaseModel):
    """Resposta com uma solicitação de aprovação."""

    id: UUID = Field(description="Identificador da solicitação.")
    operation: str = Field(description="Operação protegida solicitada.")
    status: ApprovalStatus = Field(description="Estado da solicitação.")
    payload: dict[str, Any] = Field(
        default_factory=dict, description="Detalhes da operação."
    )
    created_at: datetime = Field(description="Instante de criação.")
    expires_at: datetime = Field(description="Prazo de expiração (RN-003).")
    decided_at: datetime | None = Field(
        default=None, description="Instante da decisão, quando houve."
    )


class ApprovalRequestListResponse(BaseModel):
    """Listagem paginada de solicitações."""

    items: list[ApprovalRequestResponse]
    total: int
    limit: int
    offset: int


class ApprovalDecisionRequest(BaseModel):
    """Corpo opcional das decisões approve/deny."""

    reason: str | None = Field(
        default=None,
        max_length=2000,
        description="Justificativa opcional registrada no histórico.",
    )
    remember: bool = Field(
        default=False,
        description=(
            "Só surte efeito em ``operation=chat_proposal`` (consultar_site): "
            "cadastra o(s) domínio(s) na allowlist quando aprovado (D-3)."
        ),
    )
