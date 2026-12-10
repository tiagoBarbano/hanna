"""Serviço de aprovações por operação (REQ-010, RN-002..004).

Criação (``PENDENTE``), aprovação (``APROVADA``), negação (``REJEITADA`` —
decisão do plano §4.4/INC-02) e expiração de 15 min (RN-003) com falha
registrada no histórico de atividades (RN-004). Eventos in-process do plano
§4.8: ``ApprovalRequested``, ``ApprovalApproved``, ``ApprovalDenied``,
``ApprovalExpired``.

Cada solicitação possui UMA atividade no histórico (RN-004/AC-022): criada
em ``EM_ANDAMENTO`` na solicitação e levada a ``CONCLUIDA`` (aprovação),
``CANCELADA`` (negação) ou ``FALHOU`` (expiração).
"""

# SDD: RN-002, RN-003, RN-004, REQ-010, AC-010, AC-011, AC-022
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from hanna.features.activities.repository import AuditLogRepository
from hanna.features.activities.service import ActivityService
from hanna.features.approvals.repository import (
    ApprovalRequest,
    ApprovalRequestRepository,
)
from hanna.shared.events import InProcessEventBus
from hanna.shared.exceptions import ConflictError, NotFoundError
from hanna.shared.logging import get_logger
from hanna.shared.time import Clock, utc_now

logger = get_logger(__name__)

#: Prazo fixado pela Specification (RN-003); default não alterado pelo plano.
DEFAULT_APPROVAL_TTL = timedelta(minutes=15)

#: Kind da atividade de histórico de cada solicitação de aprovação.
APPROVAL_ACTIVITY_KIND = "aprovacao"

_PAYLOAD_KEY = "approval_request_id"

# Operação das propostas de ação do chat (``chat.proposals`` importa este
# módulo; literal evita import circular — espelha
# ``CHAT_PROPOSAL_OPERATION``).
_CHAT_PROPOSAL_OPERATION = "chat_proposal"


class ApprovalService:
    """Criação, decisão, expiração e revalidação de aprovações."""

    def __init__(
        self,
        repository: ApprovalRequestRepository,
        activities: ActivityService,
        audit_repository: AuditLogRepository,
        *,
        event_bus: InProcessEventBus | None = None,
        clock: Clock | None = None,
        ttl: timedelta = DEFAULT_APPROVAL_TTL,
    ) -> None:
        self._repository = repository
        self._activities = activities
        self._audit = audit_repository
        self._events = event_bus
        self._clock: Clock = clock or utc_now
        self._ttl = ttl

    async def create_request(
        self, *, operation: str, payload: dict[str, Any] | None = None
    ) -> ApprovalRequest:
        """Cria solicitação ``PENDENTE`` com expiração em ``ttl`` (RN-003)."""
        now = self._clock()
        request = await self._repository.create(
            operation=operation,
            payload=payload,
            expires_at=now + self._ttl,
        )
        await self._activities.start(
            APPROVAL_ACTIVITY_KIND,
            summary=f"Aprovação solicitada: {operation}",
            payload={_PAYLOAD_KEY: str(request.id)},
            event_type="ApprovalRequested",
        )
        await self._emit("ApprovalRequested", {"approval_request_id": str(request.id)})
        logger.info(
            "approval_requested",
            approval_request_id=str(request.id),
            operation=operation,
            expires_at=request.expires_at.isoformat(),
        )
        return request

    async def approve(
        self,
        request_id: UUID,
        *,
        reason: str | None = None,
        remember: bool = False,
    ) -> ApprovalRequest:
        """Aprova uma solicitação pendente e válida (RN-002).

        ``remember`` (D-3 — consulta web): gravado no ``payload`` no mesmo
        UPDATE da decisão (merge atômico, V-01) e só consumido pelo
        executor quando ``operation="chat_proposal"``; para outras
        operações é ignorado silenciosamente.
        """
        return await self._decide(
            request_id, "APROVADA", "ApprovalApproved", reason, remember=remember
        )

    async def deny(
        self, request_id: UUID, *, reason: str | None = None
    ) -> ApprovalRequest:
        """Nega uma solicitação pendente e válida (plano §4.4, INC-02)."""
        return await self._decide(request_id, "REJEITADA", "ApprovalDenied", reason)

    async def get_request(self, request_id: UUID) -> ApprovalRequest:
        """Retorna a solicitação pelo id; 404 se inexistente."""
        request = await self._repository.find_by_id(request_id)
        if request is None:
            raise NotFoundError("Approval request not found", code="approval_not_found")
        return request

    async def list_page(
        self,
        *,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[ApprovalRequest], int]:
        """Lista solicitações paginadas (filtro opcional por estado)."""
        return await self._repository.list_page(
            status=status,
            limit=limit,
            offset=offset,
        )

    async def expire_pending(self) -> list[ApprovalRequest]:
        """Expira pendências vencidas e registra falha no histórico (RN-004).

        Chamado pelo APScheduler do worker a cada 30 s (``worker/scheduler.py``)
        e pela reconciliação no boot (``worker/bootstrap.py``).

        Returns:
            Solicitações transicionadas para ``EXPIRADA`` nesta passagem.
        """
        expired = await self._repository.expire_pending(now=self._clock())
        for request in expired:
            await self._fail_expired(request)
        if expired:
            logger.info("approvals_expired", count=len(expired))
        return expired

    async def validate_use(
        self, request_id: UUID, operation: str, *, now: datetime | None = None
    ) -> ApprovalRequest:
        """Revalidação preguiçosa na borda de uso (plano §1.3/§2.3).

        Uma aprovação só é válida para a operação exata (RN-003), no estado
        ``APROVADA`` e dentro do prazo. A operação **não** é executada sem
        aprovação válida; o uso revalida estado e prazo a cada chamada
        (defesa em profundidade mesmo se o agendador atrasar).
        """
        current = now or self._clock()
        request = await self._repository.find_by_id(request_id)
        if request is None:
            raise NotFoundError("Approval request not found", code="approval_not_found")
        if request.status != "APROVADA":
            raise ConflictError(
                f"Approval is not approved (status={request.status})",
                code="approval_not_approved",
            )
        if request.expires_at <= current:
            raise ConflictError("Approval expired", code="approval_expired")
        if request.operation != operation:
            raise ConflictError(
                "Approval is valid only for its original operation",
                code="approval_operation_mismatch",
            )
        return request

    async def _decide(
        self,
        request_id: UUID,
        new_status: str,
        event_type: str,
        reason: str | None = None,
        *,
        remember: bool = False,
    ) -> ApprovalRequest:
        existing = await self._repository.find_by_id(request_id)
        if existing is None:
            raise NotFoundError("Approval request not found", code="approval_not_found")
        decision_options: dict[str, Any] | None = None
        if remember:
            if existing.operation != _CHAT_PROPOSAL_OPERATION:
                # D-3: "lembrar este domínio" só vale para propostas de
                # consulta no chat; em outras operações é ignorado.
                # Literal: ``chat.proposals`` importa este módulo (evita
                # import circular); o valor espelha
                # ``CHAT_PROPOSAL_OPERATION``.
                logger.info(
                    "approval_remember_ignored",
                    approval_request_id=str(request_id),
                    operation=existing.operation,
                )
            else:
                decision_options = {"remember": True}
        decided = await self._repository.decide(
            request_id,
            new_status,
            now=self._clock(),
            # Aninha sob ``decision_options``: o executor consome a opção
            # de "lembrar" a partir daqui (D-3).
            payload_patch={"decision_options": decision_options}
            if decision_options
            else None,
        )
        if decided is None:
            raise ConflictError(
                f"Approval is not pending/valid (status={existing.status})",
                code="approval_not_pending",
            )
        await self._update_history(
            decided,
            status="CONCLUIDA" if new_status == "APROVADA" else "CANCELADA",
            summary=f"Aprovação {new_status.lower()}: {decided.operation}",
            event_type=event_type,
            reason=reason,
        )
        await self._audit.record(
            actor="user",
            action=f"approval_{new_status.lower()}",
            target=str(decided.id),
            payload={"operation": decided.operation, "status": new_status},
        )
        await self._emit(event_type, {"approval_request_id": str(decided.id)})
        logger.info(
            "approval_decided", approval_request_id=str(decided.id), status=new_status
        )
        return decided

    async def _fail_expired(self, request: ApprovalRequest) -> None:
        """RN-004: expiração sem aprovação vira falha no histórico."""
        await self._update_history(
            request,
            status="FALHOU",
            summary=f"Aprovação expirada sem autorização: {request.operation}",
            event_type="ApprovalExpired",
        )
        await self._audit.record(
            actor="system",
            action="approval_expired",
            target=str(request.id),
            payload={"operation": request.operation},
        )
        await self._emit("ApprovalExpired", {"approval_request_id": str(request.id)})

    async def _update_history(
        self,
        request: ApprovalRequest,
        *,
        status: str,
        summary: str,
        event_type: str,
        reason: str | None = None,
    ) -> None:
        activity = await self._activities.find(
            APPROVAL_ACTIVITY_KIND, _PAYLOAD_KEY, str(request.id)
        )
        if activity is None:  # pragma: no cover — atividade criada junto do pedido
            return
        payload: dict[str, Any] = {"operation": request.operation}
        if reason:
            payload["reason"] = reason
        await self._activities.add_event(activity.id, event_type, payload=payload)
        await self._activities.set_status(activity.id, status, summary=summary)

    async def _emit(self, event_type: str, payload: dict[str, Any]) -> None:
        if self._events is not None:
            await self._events.publish(event_type, payload)
