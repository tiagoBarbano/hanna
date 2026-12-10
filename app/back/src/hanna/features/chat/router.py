"""Rotas SSE do chat (plano §4.2).

``GET /conversations/{id}/events`` — stream de eventos da conversa (REQ-002,
AC-002). O banco é a fonte de verdade; o SSE é transporte descartável
(plano §2.10). Router apenas valida contratos e delega ao ChatService.
"""

# SDD: REQ-002, AC-002
# SDD: REQ-040, AC-056 (leitura de propostas — chat-que-age)
from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from hanna.features.approvals.repository import (
    ApprovalRequest,
    ApprovalRequestRepository,
)
from hanna.features.auth.dependencies import get_current_session
from hanna.features.auth.service import AuthenticatedSession
from hanna.features.chat.dependencies import (
    get_chat_service,
    get_proposal_repository,
)
from hanna.features.chat.dto.proposals import (
    ChatProposalListResponse,
    ChatProposalResponse,
)
from hanna.features.chat.proposals import CHAT_PROPOSAL_OPERATION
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


@router.get(
    "/{conversation_id}/proposals",
    summary="Lista as propostas de ação da conversa",
    description=(
        "Propostas de ação derivadas de turnos do chat (REQ-040): tipo, "
        "parâmetros, justificativa e estado. Cada proposta é uma solicitação "
        "de aprovação com ``operation=chat_proposal``; as decisões usam os "
        "endpoints vigentes de aprovação (APROVAR/RECUSAR)."
    ),
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Conversa não encontrada"},
    },
)
async def list_conversation_proposals(
    conversation_id: UUID,
    service: ChatService = Depends(get_chat_service),
    session: AuthenticatedSession = Depends(get_current_session),
    proposals: ApprovalRequestRepository = Depends(get_proposal_repository),
) -> ChatProposalListResponse:
    """Lista as propostas da conversa para o usuário autenticado."""
    await service.authorize(conversation_id=conversation_id, user_id=session.user.id)
    requests = await proposals.list_by_conversation(
        operation=CHAT_PROPOSAL_OPERATION, conversation_id=conversation_id
    )
    return ChatProposalListResponse(items=[_to_proposal(r) for r in requests])


def _to_proposal(request: ApprovalRequest) -> ChatProposalResponse:
    """Projeta uma solicitação ``chat_proposal`` no contrato da conversa."""
    payload = request.payload or {}
    justification = payload.get("justification")
    params = payload.get("params")
    return ChatProposalResponse(
        id=request.id,
        action_type=str(payload.get("action_type", "")),
        params=params if isinstance(params, dict) else {},
        justification=(justification.strip() if isinstance(justification, str) else ""),
        status=request.status,  # type: ignore[arg-type]  # ApprovalStatus é `str`; o domínio garante um dos quatro estados (check de aplicação + enum do front) e ProposalStatus é Literal com os mesmos valores
        created_at=request.created_at,
        expires_at=request.expires_at,
        decided_at=request.decided_at,
    )
