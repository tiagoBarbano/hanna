"""Rotas de conversas e mensagens (plano §4.2).

``GET/POST /conversations`` • ``GET/DELETE /conversations/{id}`` •
``PATCH /conversations/{id}`` (renomear + seleção modelo/agente) •
``GET/POST /conversations/{id}/messages`` — REQ-002/004, AC-002/004;
REQ-074/076, AC-089/091 (seleção por conversa).
Router apenas valida contratos e chama o Service (regra de negócio fora).
"""

# SDD: REQ-002, REQ-004, AC-002, AC-004
# SDD: REQ-074, REQ-076, AC-089, AC-091 (PATCH parcial de seleção)
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from hanna.features.auth.dependencies import get_current_session
from hanna.features.auth.service import AuthenticatedSession
from hanna.features.conversations.dependencies import get_conversation_service
from hanna.features.conversations.dto import (
    ConversationCreateRequest,
    ConversationListResponse,
    ConversationResponse,
    ConversationUpdateRequest,
    MessageCreateRequest,
    MessageListResponse,
    MessageResponse,
)
from hanna.features.conversations.repository import Conversation, Message
from hanna.features.conversations.service import ConversationService
from hanna.shared.exceptions import NotFoundError

router = APIRouter(prefix="/conversations", tags=["conversations"])


def _to_conversation_response(conversation: Conversation) -> ConversationResponse:
    return ConversationResponse(
        id=conversation.id,
        title=conversation.title,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        model_id=conversation.model_id,
        agent_id=conversation.agent_id,
    )


def _to_message_response(message: Message) -> MessageResponse:
    return MessageResponse(
        id=message.id,
        conversation_id=message.conversation_id,
        role=message.role,  # type: ignore[arg-type]
        content=message.content,
        created_at=message.created_at,
        metrics=message.metrics,
    )


@router.get(
    "",
    response_model=ConversationListResponse,
    summary="Lista conversas do usuário",
    responses={401: {"description": "Sem sessão válida"}},
)
async def list_conversations(
    service: ConversationService = Depends(get_conversation_service),
    session: AuthenticatedSession = Depends(get_current_session),
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ConversationListResponse:
    """Retorna as conversas paginadas (mais recentes primeiro)."""
    items, total = await service.list_conversations(
        user_id=session.user.id, limit=limit, offset=offset
    )
    return ConversationListResponse(
        items=[_to_conversation_response(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Cria uma conversa",
    responses={401: {"description": "Sem sessão válida"}},
)
async def create_conversation(
    payload: ConversationCreateRequest,
    service: ConversationService = Depends(get_conversation_service),
    session: AuthenticatedSession = Depends(get_current_session),
) -> ConversationResponse:
    """Cria conversa para o usuário autenticado."""
    conversation = await service.create_conversation(
        user_id=session.user.id, title=payload.title
    )
    return _to_conversation_response(conversation)


@router.get(
    "/{conversation_id}",
    response_model=ConversationResponse,
    summary="Detalha uma conversa",
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Conversa não encontrada"},
    },
)
async def get_conversation(
    conversation_id: UUID,
    service: ConversationService = Depends(get_conversation_service),
    session: AuthenticatedSession = Depends(get_current_session),
) -> ConversationResponse:
    """Retorna a conversa pelo id."""
    await _authorize_conversation(service, conversation_id, session)
    conversation = await service.get_conversation(conversation_id)
    return _to_conversation_response(conversation)


@router.patch(
    "/{conversation_id}",
    response_model=ConversationResponse,
    summary="Renomeia e/ou seleciona modelo/agente de uma conversa",
    description=(
        "PATCH parcial (REQ-074/076): apenas os campos presentes no corpo "
        "são alterados — título (renomear continua funcionando), modelo "
        "selecionado (``null`` limpa a seleção e volta ao padrão — "
        "REQ-075) e agente/persona (``null`` limpa — REQ-077). A seleção "
        "persiste na conversa e os turnos seguintes passam a usá-la."
    ),
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Conversa não encontrada (ou modelo/agente inexistente)"},
        422: {"description": "Título inválido (vazio ou > 300 caracteres)"},
    },
)
async def update_conversation(
    conversation_id: UUID,
    payload: ConversationUpdateRequest,
    service: ConversationService = Depends(get_conversation_service),
    session: AuthenticatedSession = Depends(get_current_session),
) -> ConversationResponse:
    """Renomeia e/ou atualiza a seleção (modelo/agente) da conversa."""
    conversation = await service.update_conversation(
        conversation_id=conversation_id,
        user_id=session.user.id,
        request=payload,
    )
    return _to_conversation_response(conversation)


@router.delete(
    "/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Exclui uma conversa",
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Conversa não encontrada"},
    },
)
async def delete_conversation(
    conversation_id: UUID,
    service: ConversationService = Depends(get_conversation_service),
    session: AuthenticatedSession = Depends(get_current_session),
) -> None:
    """Exclui a conversa (mensagens em cascata)."""
    await _authorize_conversation(service, conversation_id, session)
    await service.delete_conversation(conversation_id)


@router.get(
    "/{conversation_id}/messages",
    response_model=MessageListResponse,
    summary="Lista mensagens da conversa",
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Conversa não encontrada"},
    },
)
async def list_messages(
    conversation_id: UUID,
    service: ConversationService = Depends(get_conversation_service),
    session: AuthenticatedSession = Depends(get_current_session),
    limit: Annotated[int | None, Query(ge=1, le=500)] = None,
) -> MessageListResponse:
    """Retorna as mensagens em ordem cronológica (histórico — REQ-004)."""
    await _authorize_conversation(service, conversation_id, session)
    messages = await service.list_messages(conversation_id, limit=limit)
    return MessageListResponse(
        items=[_to_message_response(message) for message in messages]
    )


@router.post(
    "/{conversation_id}/messages",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Envia mensagem do usuário e enfileira o turno do assistente",
    description=(
        "Persiste a mensagem e enfileira o turno do assistente na MESMA "
        "transação (outbox — plano §2.2); a resposta é gerada pelo worker "
        "e transmitida via SSE (REQ-002/003)."
    ),
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Conversa não encontrada"},
    },
)
async def send_message(
    conversation_id: UUID,
    payload: MessageCreateRequest,
    service: ConversationService = Depends(get_conversation_service),
    session: AuthenticatedSession = Depends(get_current_session),
) -> MessageResponse:
    """Recebe a mensagem do usuário e agenda a resposta do assistente."""
    await _authorize_conversation(service, conversation_id, session)
    message = await service.send_user_message(
        conversation_id=conversation_id,
        user_id=session.user.id,
        content=payload.content,
    )
    return _to_message_response(message)


async def _authorize_conversation(
    service: ConversationService,
    conversation_id: UUID,
    session: AuthenticatedSession,
) -> None:
    """Garante posse da conversa pelo usuário autenticado (404 se não é dele)."""
    conversation = await service.get_conversation(conversation_id)
    if conversation.user_id != session.user.id:
        raise NotFoundError("Conversation not found", code="conversation_not_found")
