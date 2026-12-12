"""DTOs Pydantic v2 — conversas e mensagens (plano §4.3)."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

Role = Literal["user", "assistant", "system"]


class ConversationCreateRequest(BaseModel):
    """Corpo de criação de conversa."""

    title: str = Field(
        default="", max_length=300, description="Título opcional da conversa."
    )


class ConversationUpdateRequest(BaseModel):
    """Corpo de PATCH parcial de conversa (renomear + seleção).

    Todos os campos são opcionais (PATCH parcial — REQ-074/076): apenas os
    campos presentes no corpo são alterados. ``model_id``/``agent_id``
    aceitam ``null`` para limpar a seleção (a conversa volta ao modelo
    padrão — REQ-075 — e ao comportamento sem persona — REQ-077).
    """

    title: str | None = Field(
        default=None,
        min_length=1,
        max_length=300,
        description="Novo título da conversa (opcional).",
    )
    model_id: UUID | None = Field(
        default=None, description="Modelo selecionado; ``null`` limpa a seleção."
    )
    agent_id: UUID | None = Field(
        default=None, description="Agente (persona); ``null`` limpa a seleção."
    )


class ConversationResponse(BaseModel):
    """Resposta com uma conversa."""

    id: UUID = Field(description="Identificador da conversa.")
    title: str = Field(description="Título da conversa.")
    created_at: datetime = Field(description="Instante de criação.")
    updated_at: datetime | None = Field(
        default=None, description="Última atualização, quando houver."
    )
    model_id: UUID | None = Field(
        default=None,
        description="Modelo selecionado (``null`` = modelo padrão — REQ-075).",
    )
    agent_id: UUID | None = Field(
        default=None,
        description="Agente/persona selecionado (``null`` = sem persona).",
    )


class ConversationListResponse(BaseModel):
    """Listagem paginada de conversas."""

    items: list[ConversationResponse]
    total: int
    limit: int
    offset: int


class MessageCreateRequest(BaseModel):
    """Corpo de envio de mensagem do usuário."""

    content: str = Field(
        min_length=1, max_length=32_000, description="Texto da mensagem."
    )


class MessageResponse(BaseModel):
    """Resposta com uma mensagem."""

    id: UUID = Field(description="Identificador da mensagem.")
    conversation_id: UUID = Field(description="Conversa da mensagem.")
    role: Role = Field(description="Papéis: user/assistant/system.")
    content: str = Field(description="Conteúdo da mensagem.")
    created_at: datetime = Field(description="Instante de criação.")
    metrics: dict[str, Any] | None = Field(
        default=None,
        description=(
            "Métricas de geração (apenas assistente): tokens_per_second, "
            "ttft_seconds, elapsed_seconds, completion_tokens, characters."
        ),
    )


class MessageListResponse(BaseModel):
    """Listagem de mensagens da conversa."""

    items: list[MessageResponse]
