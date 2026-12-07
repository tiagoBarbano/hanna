"""Rotas SSE do chat (plano §4.2).

``GET /conversations/{id}/events`` — stream de eventos da conversa (REQ-002,
AC-002). O banco é a fonte de verdade; o SSE é transporte descartável
(plano §2.10). Router apenas valida contratos e delega ao ChatService.
"""

# SDD: REQ-002, AC-002
from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from hanna.features.auth.dependencies import get_current_session
from hanna.features.auth.service import AuthenticatedSession
from hanna.features.chat.dependencies import get_chat_service
from hanna.features.chat.service import ChatService

router = APIRouter(prefix="/conversations", tags=["chat"])

_SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


@router.get(
    "/{conversation_id}/events",
    summary="Stream SSE de eventos da conversa",
    description=(
        "Stream Server-Sent Events com mensagens novas e eventos de atividade "
        "da conversa (REQ-002). Eventos: ``connected``, ``message``, "
        "``activity``; heartbeats como comentários SSE."
    ),
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Conversa não encontrada"},
    },
)
async def conversation_events(
    conversation_id: UUID,
    service: ChatService = Depends(get_chat_service),
    session: AuthenticatedSession = Depends(get_current_session),
) -> StreamingResponse:
    """Abre o stream SSE da conversa para o usuário autenticado."""
    await service.authorize(conversation_id=conversation_id, user_id=session.user.id)
    return StreamingResponse(
        service.event_stream(conversation_id=conversation_id),
        media_type="text/event-stream",
        headers=_SSE_HEADERS,
    )
