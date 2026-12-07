"""Dependências FastAPI da feature de conversas."""

from typing import cast

from fastapi import Request

from hanna.features.conversations.service import ConversationService


def get_conversation_service(request: Request) -> ConversationService:
    """Retorna o ``ConversationService`` da aplicação."""
    return cast(ConversationService, request.app.state.conversation_service)
