"""Serviço de atividades (plano §4.5 — passo 11).

Registro rastreável com histórico e cancelamento quando aplicável
(REQ-014/AC-015), consultas com filtros para acompanhamento de operações
(AC-021) e primitivas usadas pelos demais módulos (RN-001, RN-004).
"""

# SDD: REQ-014, RNF-005, RN-001, RN-004, AC-015, AC-021
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from hanna.features.activities.repository import (
    Activity,
    ActivityEvent,
    ActivityRepository,
)
from hanna.shared.exceptions import ConflictError, NotFoundError

#: Statuses finais: não aceitam mais mudanças (REQ-014).
_FINAL_STATUSES = frozenset({"CONCLUIDA", "FALHOU", "CANCELADA"})


@dataclass(frozen=True)
class ActivityRecord:
    """Atividade criada com seu evento inicial no histórico."""

    activity: Activity
    event_id: UUID


@dataclass(frozen=True)
class ActivityDetail:
    """Atividade com seu histórico de eventos (REQ-014)."""

    activity: Activity
    events: list[ActivityEvent]


class ActivityService:
    """Registro, histórico, cancelamento e consulta de atividades."""

    def __init__(self, repository: ActivityRepository) -> None:
        self._repository = repository

    # ------------------------------------------------------------------ escrita

    async def start(
        self,
        kind: str,
        *,
        summary: str,
        payload: dict[str, Any] | None = None,
        event_type: str = "Criada",
    ) -> ActivityRecord:
        """Cria atividade em andamento com evento inicial no histórico."""
        activity = await self._repository.create(kind, summary=summary, payload=payload)
        event = await self._repository.add_event(
            activity.id, event_type, payload=payload
        )
        return ActivityRecord(activity=activity, event_id=event.id)

    async def complete(self, activity_id: UUID, *, summary: str | None = None) -> bool:
        """Marca a atividade como concluída (CONCLUIDA)."""
        return await self._repository.set_status(
            activity_id, "CONCLUIDA", summary=summary
        )

    async def fail(self, activity_id: UUID, *, summary: str) -> bool:
        """Marca a atividade como falha (FALHOU) — RN-004."""
        return await self._repository.set_status(activity_id, "FALHOU", summary=summary)

    async def cancel(
        self, activity_id: UUID, *, summary: str | None = None
    ) -> Activity:
        """Cancela uma atividade em andamento (AC-015 — cancelamento).

        Raises:
            NotFoundError (404): atividade inexistente.
            ConflictError (409): atividade já terminal (não cancelável).
        """
        activity = await self._repository.get(activity_id)
        if activity is None:
            msg = f"atividade {activity_id} não encontrada"
            raise NotFoundError(msg)
        if activity.status in _FINAL_STATUSES:
            msg = f"atividade {activity_id} já está terminal ({activity.status})"
            raise ConflictError(msg)
        updated = await self._repository.set_status(
            activity_id, "CANCELADA", summary=summary
        )
        if not updated:  # pragma: no cover — get acima garante existência
            raise NotFoundError(f"atividade {activity_id} não encontrada")
        await self._repository.add_event(activity_id, "Cancelada")
        return await self._get_or_raise(activity_id)

    async def add_event(
        self,
        activity_id: UUID,
        event_type: str,
        *,
        payload: dict[str, Any] | None = None,
    ) -> None:
        """Acrescenta um evento ao histórico da atividade."""
        await self._repository.add_event(activity_id, event_type, payload=payload)

    async def set_status(
        self, activity_id: UUID, status: str, *, summary: str | None = None
    ) -> bool:
        """Atualiza o estado da atividade (CONCLUIDA/CANCELADA/FALHOU)."""
        return await self._repository.set_status(activity_id, status, summary=summary)

    # ------------------------------------------------------------------ leitura

    async def list_page(
        self,
        *,
        kind: str | None = None,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Activity], int]:
        """Lista atividades paginadas com filtros opcionais (AC-021)."""
        return await self._repository.list_page(
            kind=kind, status=status, limit=limit, offset=offset
        )

    async def get(self, activity_id: UUID) -> ActivityDetail:
        """Detalhe da atividade com histórico de eventos (REQ-014).

        Raises:
            NotFoundError (404): atividade inexistente.
        """
        return ActivityDetail(
            activity=await self._get_or_raise(activity_id),
            events=await self._repository.events(activity_id),
        )

    async def find(
        self, kind: str, payload_key: str, payload_value: str
    ) -> Activity | None:
        """Busca a atividade mais recente de ``kind`` com ``payload_key=value``."""
        return await self._repository.find_by_payload_key(
            kind, payload_key, payload_value
        )

    async def _get_or_raise(self, activity_id: UUID) -> Activity:
        activity = await self._repository.get(activity_id)
        if activity is None:
            msg = f"atividade {activity_id} não encontrada"
            raise NotFoundError(msg)
        return activity
