"""DTOs Pydantic v2 — propostas de ação do chat (``chat-que-age``)."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

ProposalStatus = Literal["PENDENTE", "APROVADA", "REJEITADA", "EXPIRADA"]


class ChatProposalResponse(BaseModel):
    """Uma proposta de ação derivada de um turno do chat.

    Espelha a solicitação de aprovação (``approval_requests`` com
    ``operation="chat_proposal"``); os cartões do front usam ``status``
    para exibir as ações Aprovar/Recusar (endpoints de aprovação vigentes).
    """

    id: UUID = Field(description="Identificador da solicitação de aprovação.")
    action_type: str = Field(description="Tipo de ação proposta (lista fechada).")
    params: dict[str, Any] = Field(
        default_factory=dict, description="Parâmetros estruturados da ação."
    )
    justification: str = Field(
        default="", description="Justificativa curta derivada da conversa."
    )
    status: ProposalStatus = Field(description="Estado da proposta.")
    created_at: datetime = Field(description="Instante da criação.")
    expires_at: datetime = Field(description="Prazo de expiração (24 h — QO-017).")
    decided_at: datetime | None = Field(
        default=None, description="Instante da decisão, quando houve."
    )


class ChatProposalListResponse(BaseModel):
    """Listagem de propostas de uma conversa."""

    items: list[ChatProposalResponse]
