"""Dependências FastAPI da feature de chat."""

from typing import cast

from fastapi import Request

from hanna.features.approvals.repository import ApprovalRequestRepository
from hanna.features.chat.service import ChatService


def get_chat_service(request: Request) -> ChatService:
    """Retorna o ``ChatService`` da aplicação."""
    return cast(ChatService, request.app.state.chat_service)


def get_proposal_repository(request: Request) -> ApprovalRequestRepository:
    """Repositório de solicitações (leitura de propostas do chat)."""
    return ApprovalRequestRepository(request.app.state.db_pool)
