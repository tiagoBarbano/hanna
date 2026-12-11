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
from hanna.features.chat.consult_runner import CHAT_CONSULT_JOB
from hanna.features.chat.proposals import CHAT_PROPOSAL_OPERATION
from hanna.features.conversations.service import ConversationService
from hanna.features.external_sites.service import ExternalSiteService
from hanna.features.jobs.service import JobService
from hanna.features.mcp.runner import EXTERNAL_TOOL_CALL_JOB
from hanna.features.schedules.service import ScheduleService
from hanna.features.tasks.service import TaskService
from hanna.integrations.external import SITE_PROVIDER
from hanna.integrations.ssrf import SsrfValidationError, normalize_url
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
        jobs: JobService,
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
        self._jobs = jobs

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
                request=request, action_type=action_type, params=params, user_id=user_id
            )
        except Exception as exc:  # noqa: BLE001 — falha vira registro, não crash
            await self._record_failure(request, conversation_id, action_type, exc)
            return

        await self._record_success(request, conversation_id, action_type, summary)

    async def _dispatch(
        self,
        *,
        request: ApprovalRequest,
        action_type: str,
        params: dict[str, Any],
        user_id: UUID,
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
        if action_type == "consultar_site":
            return await self._dispatch_consult(request, params=params, user_id=user_id)
        if action_type == "ferramenta_externa":
            return await self._dispatch_external_tool(request, params=params)
        msg = f"tipo de ação desconhecido na execução: {action_type!r}"
        raise ValueError(msg)

    async def _dispatch_consult(
        self,
        request: ApprovalRequest,
        *,
        params: dict[str, Any],
        user_id: UUID,
    ) -> str:
        """Despacha a consulta web aprovada para o job ``chat_consult``.

        ``remember`` vem da decisão humana (merge atômico no payload na
        aprovação — V-01/D-3): ``True`` cadastra o domínio na allowlist
        (reutilizando site já habilitado, se existir) e a consulta roda
        pelo caminho ``site_id``; ``False`` roda pelo caminho de URL
        única (``fetch_approved_url`` no runner). A resposta é publicada
        pelo job; aqui só se registra o efeito agendado.
        """
        payload = request.payload or {}
        urls = params.get("urls")
        if not isinstance(urls, list) or not urls:
            raise ValueError("consultar_site: urls ausente ou vazia")
        decision_options = payload.get("decision_options")
        remember = bool(
            isinstance(decision_options, dict) and decision_options.get("remember")
        )
        conversation_id = str(payload.get("conversation_id") or "")
        question = str(payload.get("question") or "")
        targets: list[dict[str, str]] = []
        for raw_url in urls:
            try:
                normalized = normalize_url(str(raw_url))
            except SsrfValidationError as exc:
                raise ValueError(f"URL inválida na consulta: {exc}") from exc
            if remember:
                site = await self._sites.find_enabled_by_host(
                    user_id=user_id, host=normalized.host
                )
                if site is None:
                    site = await self._sites.create(
                        user_id=user_id, name=normalized.host, url=normalized.url
                    )
                # R-04 (revisão independente): o alvo é o URL **do site da
                # allowlist** (criado agora ou reutilizado) — o que o
                # usuário autorizou ao marcar "lembrar"; o URL proposto
                # apenas direcionou o cadastro/casamento por host.
                targets.append({"site_id": str(site.id), "url": site.url})
            else:
                targets.append({"url": normalized.url})
        await self._jobs.enqueue(
            kind=CHAT_CONSULT_JOB,
            payload={
                "conversation_id": conversation_id,
                "question": question,
                "targets": targets,
            },
            idempotency_key=f"chat_consult:{request.id}",
        )
        return (
            "Consulta à internet aprovada; a resposta com as fontes "
            "chegará nesta conversa em instantes."
        )

    async def _dispatch_external_tool(
        self,
        request: ApprovalRequest,
        *,
        params: dict[str, Any],
    ) -> str:
        """Enfileira a chamada da ferramenta externa aprovada.

        A chamada real e a revalidação plena (V-06) ficam no runner
        ``external_tool_call`` (``features/mcp/runner.py``) — num só
        lugar; aqui só se registra o efeito agendado (precedente
        ``_dispatch_consult``). ``max_attempts=1`` (V-02): falha do
        conector vai a ``DEAD`` sem reexecução. O ``validate_use`` já
        foi feito na borda de ``_execute`` — o runner revalida
        allowlist/grant/habilitação no instante da execução.
        """
        tool_name = str(params.get("name") or "")
        if not tool_name:
            raise ValueError("ferramenta_externa: name ausente")
        payload = request.payload or {}
        conversation_id = str(payload.get("conversation_id") or "")
        if not conversation_id:
            raise ValueError("ferramenta_externa: conversation_id ausente")
        raw_tool_params = params.get("params")
        tool_params = raw_tool_params if isinstance(raw_tool_params, dict) else {}
        await self._jobs.enqueue(
            kind=EXTERNAL_TOOL_CALL_JOB,
            payload={
                "conversation_id": conversation_id,
                "tool_name": tool_name,
                "tool_params": tool_params,
                "proposal_id": str(request.id),
            },
            idempotency_key=f"external_tool_call:{request.id}",
            max_attempts=1,
        )
        return (
            f"Ferramenta externa `{tool_name}` aprovada; a resposta "
            "chegará nesta conversa em instantes."
        )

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
