"""DTOs Pydantic v2 — chat/SSE (plano §4.3 ``ConversationEventsResponse``)."""

from typing import Any

from pydantic import BaseModel, Field


class ConversationEventResponse(BaseModel):
    """Envelope de um evento do stream SSE da conversa (REQ-002).

    Tipos emitidos: ``connected`` (abertura), ``message`` (mensagem nova no
    banco) e ``activity`` (evento de atividade vinculado à conversa).
    """

    event: str = Field(description="Tipo do evento SSE.")
    data: dict[str, Any] = Field(description="Carga estruturada do evento.")
