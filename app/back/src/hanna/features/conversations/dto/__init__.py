"""DTOs Pydantic v2 — conversas e mensagens (plano §4.3)."""

from hanna.features.conversations.dto.models import (
    ConversationCreateRequest,
    ConversationListResponse,
    ConversationResponse,
    ConversationUpdateRequest,
    MessageCreateRequest,
    MessageListResponse,
    MessageResponse,
    Role,
)

__all__ = [
    "ConversationCreateRequest",
    "ConversationListResponse",
    "ConversationResponse",
    "ConversationUpdateRequest",
    "MessageCreateRequest",
    "MessageListResponse",
    "MessageResponse",
    "Role",
]
