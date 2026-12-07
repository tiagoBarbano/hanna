"""Barramento de eventos in-process (sem broker; plano §4.8).

Eventos de domínio são emitidos no processo e despachados para assinantes
registrados. A persistência em ``activities``/``audit_logs``/``notifications``
será implementada nas etapas posteriores do plano (passos 11 e 12).
"""

from collections.abc import Awaitable, Callable
from typing import TypeVar

TEvent = TypeVar("TEvent")

EventHandler = Callable[[TEvent], Awaitable[None]]


class InProcessEventBus:
    """Barramento in-process simples (fan-out síncrono-assíncrono)."""

    def __init__(self) -> None:
        self._handlers: dict[str, list[EventHandler[object]]] = {}

    def subscribe(self, event_type: str, handler: EventHandler[object]) -> None:
        """Registra um assinante para um tipo de evento."""
        self._handlers.setdefault(event_type, []).append(handler)

    async def publish(self, event_type: str, event: object) -> None:
        """Despacha um evento para os assinantes registrados."""
        for handler in self._handlers.get(event_type, []):
            await handler(event)
