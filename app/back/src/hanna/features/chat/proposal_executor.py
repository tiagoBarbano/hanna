"""Execução de propostas de ação aprovadas (feature ``chat-que-age``).

Varredura periódica no worker (padrão ``schedules_sweep`` — V-02 da
validação do plano: sem job por proposta com reenfileiramento, que
conflitaria com a idempotência ``ON CONFLICT DO NOTHING``) processa
``approval_requests`` com ``operation="chat_proposal"`` e
``status="APROVADA"``:

- ``validate_use`` na borda de uso (mesmo padrão do CommandService);
- despacho por ``action_type`` para os serviços existentes, com os mesmos
  DTOs/validações dos formulários da UI (paridade — REQ-043);
- idempotência de negócio por marcador (atividade
  ``chat_proposal_exec`` com ``approval_request_id`` — V-03): janela de
  crash entre efeito e marcação é minimizada, reprocessamento não duplica;
- resultado na conversa como mensagem do assistente + atividade (SSE);
- erro → atividade ``FALHOU`` + mensagem clara no chat (REQ-043).

Propostas ``PENDENTE`` são aguardadas (decisão humana via endpoints de
aprovação vigentes); ``REJEITADA``/``EXPIRADA`` não têm efeito (AC-057).
"""

# SDD: REQ-042, REQ-043, AC-056, AC-057
from datetime import date
from typing import Any
from uuid import UUID

from hanna.features.activities.repository import AuditLogRepository
from hanna.features.activities.service import ActivityService
from hanna.features.approvals.repository import (
    ApprovalRequest,
    ApprovalRequestRepository,
)
from hanna.features.approvals.service import ApprovalService
from hanna.features.chat.proposals import CHAT_PROPOSAL_OPERATION
from hanna.features.conversations.service import ConversationService
from hanna.features.external_sites.service import ExternalSiteService
from hanna.features.schedules.service import ScheduleService
from hanna.features.tasks.service import TaskService
from hanna.integrations.external import SITE_PROVIDER
from hanna.shared.db import DatabasePool
from hanna.shared.logging import get_logger

logger = get_logger(__name__)

#: Kind da atividade de execução (marcador de idempotência — V-03).
PROPOSAL_EXEC_ACTIVITY_KIND = "chat_proposal_exec"

#: Intervalo da varredura de propostas (similar ao de agendamentos).
PROPOSAL_SWEEP_INTERVAL_SECONDS = 30.0

#: Máximo de propostas processadas por passagem da varredura.
PROPOSAL_SWEEP_BATCH = 50


class ProposalExecutor:
    """Executa propostas aprovadas nos serviços de destino."""

    def __init__(
        self,
        *,
        pool: DatabasePool,
        approvals: ApprovalRequestRepository,
        approval_service: ApprovalService,
        activities: ActivityService,
        audit: AuditLogRepository,
        conversations: ConversationService,
        schedules: ScheduleService,
        tasks: TaskService,
        sites: ExternalSiteService,
    ) -> None:
        self._pool = pool
        self._approvals = approvals
        self._approval_service = approval_service
        self._activities = activities
        self._audit = audit
        self._conversations = conversations
        self._schedules = schedules
        self._tasks = tasks
        self._sites = sites

    async def sweep(self) -> int:
        """Processa propostas aprovadas pendentes de execução.

        A consulta já exclui no banco as solicitações com marcador de
        execução (``exclude_marked_by``): o batch nunca fica ocupado por
        propostas já processadas e propostas novas além do limite são
        alcançadas nos ciclos seguintes (R-01 da revisão independente).

        Returns:
            Quantidade de propostas processadas nesta passagem (executadas
            ou com falha registrada).
        """
        approved = await self._approvals.list_by_operation_status(
            operation=CHAT_PROPOSAL_OPERATION,
            status="APROVADA",
            limit=PROPOSAL_SWEEP_BATCH,
            exclude_marked_by=(PROPOSAL_EXEC_ACTIVITY_KIND, "approval_request_id"),
        )
        processed = 0
        for request in approved:
            await self._execute(request)
            processed += 1
        return processed

    # -------------------------------------------------------------- internos

    async def _execute(self, request: ApprovalRequest) -> None:
        """Valida na borda, executa e registra o resultado.

        Payload malformado (chaves ausentes/inválidas) cai no mesmo
        tratamento de falha: a varredura nunca é interrompida por uma
        solicitação corrompida (R-02 da revisão independente).
        """
        payload = request.payload or {}
        action_type = str(payload.get("action_type", ""))
        conversation_id: UUID | None = None
        try:
            conversation_id = UUID(str(payload["conversation_id"]))
            user_id = UUID(str(payload["user_id"]))
            params: dict[str, Any] = payload.get("params") or {}
            # Borda de uso: revalida posse da operação e vigência (RN-003).
            await self._approval_service.validate_use(
                request.id, CHAT_PROPOSAL_OPERATION
            )
            summary = await self._dispatch(
                action_type=action_type, params=params, user_id=user_id
            )
        except Exception as exc:  # noqa: BLE001 — falha vira registro, não crash
            await self._record_failure(request, conversation_id, action_type, exc)
            return

        await self._record_success(request, conversation_id, action_type, summary)

    async def _dispatch(
        self, *, action_type: str, params: dict[str, Any], user_id: UUID
    ) -> str:
        """Despacha para os serviços existentes (mesmos DTOs dos formulários).

        Raises:
            Exception: qualquer erro de validação/negócio do serviço de
                destino (revalidação plena — REQ-043), convertido em
                falha registrada por ``_execute``.
        """
        if action_type == "criar_agendamento":
            external_site_id = params.get("external_site_id")
            external_config: dict[str, Any] | None = None
            external_provider: str | None = None
            if external_site_id:
                external_provider = SITE_PROVIDER
                external_config = {"site_id": str(external_site_id)}
            schedule = await self._schedules.create_schedule(
                user_id=user_id,
                title=str(params["title"]),
                instructions=str(params.get("instructions") or ""),
                cron_expression=str(params["cron_expression"]),
                timezone=params.get("timezone") or None,
                external_provider=external_provider,
                external_config=external_config,
            )
            next_run = (
                schedule.next_run_at.isoformat()
                if schedule.next_run_at is not None
                else "a definir"
            )
            return (
                f"Agendamento criado: {schedule.title} (próxima execução {next_run})."
            )
        if action_type == "criar_tarefa":
            due_raw = params.get("due_date")
            due_date = date.fromisoformat(str(due_raw)) if due_raw else None
            task = await self._tasks.create(
                title=str(params["title"]),
                description=params.get("description") or None,
                priority=str(params.get("priority") or "media"),
                due_date=due_date,
            )
            return f"Tarefa criada: {task.task.title}."
        if action_type == "cadastrar_site":
            site = await self._sites.create(
                user_id=user_id,
                name=str(params["name"]),
                url=str(params["url"]),
            )
            return f"Site cadastrado na allowlist: {site.name} ({site.url})."
        msg = f"tipo de ação desconhecido na execução: {action_type!r}"
        raise ValueError(msg)

    async def _record_success(
        self,
        request: ApprovalRequest,
        conversation_id: UUID | None,
        action_type: str,
        summary: str,
    ) -> None:
        activity = await self._activities.start(
            PROPOSAL_EXEC_ACTIVITY_KIND,
            summary=f"Proposta executada: {action_type}",
            payload={
                "conversation_id": str(conversation_id),
                "approval_request_id": str(request.id),
                "action_type": action_type,
                "status": "sucesso",
            },
            event_type="PropostaExecutada",
        )
        await self._activities.complete(activity.activity.id, summary=summary)
        if conversation_id is not None:
            await self._conversations.persist_assistant_message(
                conversation_id=conversation_id,
                content=summary,
            )
        await self._audit.record(
            actor="system",
            action="chat_proposal_executed",
            target=str(request.id),
            payload={
                "conversation_id": str(conversation_id),
                "action_type": action_type,
            },
        )
        logger.info(
            "chat_proposal_executed",
            approval_request_id=str(request.id),
            action_type=action_type,
        )

    async def _record_failure(
        self,
        request: ApprovalRequest,
        conversation_id: UUID | None,
        action_type: str,
        exc: Exception,
    ) -> None:
        reason = str(exc) or exc.__class__.__name__
        activity = await self._activities.start(
            PROPOSAL_EXEC_ACTIVITY_KIND,
            summary=f"Proposta falhou: {action_type}",
            payload={
                "conversation_id": str(conversation_id) if conversation_id else "",
                "approval_request_id": str(request.id),
                "action_type": action_type,
                "status": "falha",
            },
            event_type="PropostaFalhou",
        )
        await self._activities.fail(activity.activity.id, summary=reason)
        if conversation_id is not None:
            await self._conversations.persist_assistant_message(
                conversation_id=conversation_id,
                content=(
                    "Não foi possível executar a proposta aprovada "
                    f"({action_type}): {reason}"
                ),
            )
        await self._audit.record(
            actor="system",
            action="chat_proposal_failed",
            target=str(request.id),
            payload={
                "conversation_id": str(conversation_id),
                "action_type": action_type,
                "reason": reason,
            },
        )
        logger.warning(
            "chat_proposal_failed",
            approval_request_id=str(request.id),
            action_type=action_type,
            reason=reason,
        )


__all__ = [
    "PROPOSAL_EXEC_ACTIVITY_KIND",
    "PROPOSAL_SWEEP_BATCH",
    "PROPOSAL_SWEEP_INTERVAL_SECONDS",
    "ProposalExecutor",
]
