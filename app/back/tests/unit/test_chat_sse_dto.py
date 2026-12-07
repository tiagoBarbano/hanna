"""Testes de contrato do envelope SSE da conversa (plano §4.3).

O DTO ``ConversationEventResponse`` documenta o envelope emitido por
``GET /conversations/{id}/events`` (REQ-002): ``event`` (tipo) + ``data``
(carga estruturada). O teste fixa o contrato do envelope consumido pelo
frontend.
"""

# SDD: REQ-002, AC-002
from typing import Any

from hanna.features.chat.dto import ConversationEventResponse
from hanna.features.chat.dto.models import ConversationEventResponse as ModelsImport


def test_event_envelope_contract() -> None:
    """Envelope SSE: ``event`` str + ``data`` dict (qualquer carga JSON)."""
    payload: dict[str, Any] = {"message_id": "abc", "role": "assistant"}
    event = ConversationEventResponse(event="message", data=payload)
    assert event.event == "message"
    assert event.data == payload
    assert event.model_dump() == {"event": "message", "data": payload}


def test_event_types_from_plan_are_accepted() -> None:
    """Tipos do plano (connected/message/activity) são aceitos."""
    for event_type in ("connected", "message", "activity"):
        event = ConversationEventResponse(event=event_type, data={})
        assert event.event == event_type


def test_dto_module_reexports_models() -> None:
    """``dto/__init__`` reexporta o modelo (superfície estável)."""
    assert ConversationEventResponse is ModelsImport
