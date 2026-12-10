"""Detecção de propostas de ação no chat (feature ``chat-que-age``).

Após um turno persistir a resposta, o job ``chat_proposal_detect`` executa
uma segunda inferência local curta (classificação + JSON estrito) sobre o
par (última mensagem do usuário, resposta da HANNA) e, quando há intenção
de ação, cria:

1. uma solicitação de aprovação em ``approval_requests`` com
   ``operation="chat_proposal"`` (carrier sem migração — análise §2,
   Alternativa A), com TTL dedicado de 24 h (V-01 da validação do plano);
2. uma atividade ``chat_proposal`` na conversa — o tailer SSE vigente a
   entrega ao front (V-05) e é o rastro de auditoria da criação.

A detecção roda fora do streaming do turno: o TTFT não é degradado
(RN-023). Tipos de ação fora da lista fechada são descartados com registro
(REQ-041/AC-058); o parse é defensivo — JSON inválido não falha o turno e
JSON truncado/desbalanceado recebe um reparo determinístico antes do
descarte.
"""

# SDD: REQ-040, REQ-041, REQ-044, REQ-045, RN-022, RN-023, AC-058
import json
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any
from uuid import UUID

from hanna.features.activities.repository import AuditLogRepository
from hanna.features.activities.service import ActivityService
from hanna.features.approvals.service import ApprovalService
from hanna.features.chat.consult_runner import (
    CHAT_CONSULT_JOB,
    CONSULT_FASTPATH_ACTIVITY_KIND,
    MAX_QUESTION_CHARS,
)
from hanna.features.conversations.repository import MessageRepository
from hanna.features.conversations.service import ConversationService
from hanna.features.external_sites.service import ExternalSiteService
from hanna.features.jobs.service import JobService
from hanna.inference.client import InferenceClient
from hanna.integrations.ssrf import SsrfValidationError, normalize_url
from hanna.shared.logging import get_logger

logger = get_logger(__name__)

#: Operação das solicitações de aprovação de propostas (carrier).
CHAT_PROPOSAL_OPERATION = "chat_proposal"

#: Kind da atividade de criação de proposta (entregue pelo tailer SSE).
PROPOSAL_ACTIVITY_KIND = "chat_proposal"

#: Kind do job de detecção (registrado no poller do worker).
CHAT_PROPOSAL_DETECT_JOB = "chat_proposal_detect"

#: TTL dedicado das propostas (QO-017 — 24 h; V-01 da validação do plano).
#: O serviço compartilhado de aprovações usa 15 min (RN-003 do MVP); as
#: propostas usam instância dedicada com este TTL. A varredura vigente de
#: ``expire_pending`` opera sobre ``expires_at`` da linha.
CHAT_PROPOSAL_TTL = timedelta(hours=24)

#: Máximo de propostas por turno (QO-018 — RN-023).
MAX_PROPOSALS_PER_TURN = 2

#: Lista fechada de tipos de ação da v1 (REQ-041; ``consultar_site``
#: adicionado pela feature ``consulta-web-agente``, REQ-045). Tipo fora
#: daqui é descartado com registro, nunca vira solicitação (defesa em
#: profundidade).
PROPOSAL_ACTION_TYPES = frozenset(
    {"criar_agendamento", "criar_tarefa", "cadastrar_site", "consultar_site"}
)

#: Máximo de URLs por proposta de consulta (QO-021) — bounda tempo e
#: tamanho de fetches no job ``chat_consult``.
MAX_CONSULT_URLS_PER_PROPOSAL = 3

#: Prioridades aceitas em ``criar_tarefa`` (domínio fechado das tarefas).
_TASK_PRIORITIES = frozenset({"baixa", "media", "alta"})

#: Prompt de detecção — instrui JSON estrito e nunca segredos (REQ-044).
#: O exemplo completo reduz a malformação de JSON por modelos locais
#: pequenos (chaves desbalanceadas); o parse continua defensivo.
_DETECTION_SYSTEM = (
    "Você é um classificador de intenções de ação. Leia a conversa e "
    "decida se o usuário pediu (ou aceita claramente) uma ação. Responda "
    "SOMENTE com JSON válido, sem texto extra, com todas as chaves e "
    "colchetes balanceados, no formato: "
    '{"proposals": [{"action_type": string, "params": object, '
    '"justification": string}]}. '
    'Exemplo: {"proposals": [{"action_type": "criar_tarefa", '
    '"params": {"title": "Comprar café"}, '
    '"justification": "Usuário pediu uma tarefa"}]}. '
    "action_type deve ser um destes: criar_agendamento (params: title, "
    "cron_expression obrigatórios; instructions, timezone, "
    "external_site_id opcionais), criar_tarefa (params: title obrigatório; "
    "description, priority, due_date opcionais), cadastrar_site (params: "
    "name e url obrigatórios), consultar_site (params: urls obrigatórios — "
    "lista de 1 a 3 URLs https://; remember opcional, booleano). "
    "USE consultar_site sempre que o usuário pedir para consultar, "
    "acessar, pesquisar ou trazer conteúdo de um site/página na internet "
    "(notícias, cotações, conteúdo de página etc.) ou quando a resposta "
    "exigir informação externa que você não possui: coloque na lista "
    "urls os URLs citados pelo usuário ou o site necessário. "
    "Exemplo de consultar_site: "
    '{"proposals": [{"action_type": "consultar_site", '
    '"params": {"urls": ["https://example.com"]}, '
    '"justification": "Usuário pediu o conteúdo da página"}]}. '
    "Sem intenção de ação, responda "
    '{"proposals": []}. Nunca inclua segredos, senhas ou chaves. '
    "Máximo de 2 propostas."
)


@dataclass(frozen=True)
class ProposalDraft:
    """Proposta validada superficialmente (pré-solicitação de aprovação)."""

    action_type: str
    params: dict[str, Any] = field(default_factory=dict)
    justification: str = ""


def build_detection_prompt(
    *, user_message: str, assistant_message: str
) -> list[dict[str, str]]:
    """Monta o prompt curto de classificação (RN-022 — só conteúdo local)."""
    return [
        {"role": "system", "content": _DETECTION_SYSTEM},
        {
            "role": "user",
            "content": (
                f"Usuário: {user_message}\n\n"
                f"Assistente: {assistant_message}\n\n"
                'Responda com {"proposals": []} se não houver ação.'
            ),
        },
    ]


def parse_proposals(raw: str) -> tuple[list[ProposalDraft], list[str]]:
    """Faz o parse defensivo da saída do modelo (REQ-041, AC-058).

    Returns:
        Tupla ``(propostas, descartes)``. JSON inválido → ``([], [motivo])``
        sem exceção (o turno não falha por proposta malformada). Quando o
        parse estrito falha, tenta-se um reparo determinístico de JSON
        truncado/desbalanceado (frequente em modelos locais pequenos);
        só se o reparo também falhar a saída vira descarte. Tipos fora da
        lista fechada e parâmetros insuficientes viram descartes com motivo
        legível.
    """
    try:
        parsed = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        if not isinstance(raw, str):
            return [], ["saída do modelo não é JSON válido"]
        repaired = _repair_json(raw)
        if repaired is None:
            return [], ["saída do modelo não é JSON válido"]
        logger.info("chat_proposal_json_repaired")
        parsed = json.loads(repaired)
    if not isinstance(parsed, dict):
        return [], ["JSON não é um objeto"]
    items = parsed.get("proposals")
    if not isinstance(items, list):
        return [], ["campo 'proposals' ausente ou não é lista"]

    proposals: list[ProposalDraft] = []
    discarded: list[str] = []
    for item in items:
        if not isinstance(item, dict):
            discarded.append("item de proposta não é objeto")
            continue
        action_type = item.get("action_type")
        if not isinstance(action_type, str) or action_type not in (
            PROPOSAL_ACTION_TYPES
        ):
            discarded.append(f"tipo de ação fora da lista fechada: {action_type!r}")
            continue
        params = item.get("params")
        if not isinstance(params, dict):
            discarded.append(f"params ausente ou não é objeto ({action_type})")
            continue
        justification = item.get("justification")
        if not isinstance(justification, str):
            # Modelos pequenos às vezes aninham a justificativa dentro de
            # ``params``; aceitamos como fallback sem mudar o contrato.
            nested = params.get("justification")
            if isinstance(nested, str):
                justification = nested
        draft = ProposalDraft(
            action_type=action_type,
            params=params,
            justification=(
                justification.strip()[:500] if isinstance(justification, str) else ""
            ),
        )
        problem = _validate_params_shallow(draft)
        if problem is not None:
            discarded.append(f"{action_type}: {problem}")
            continue
        if len(proposals) >= MAX_PROPOSALS_PER_TURN:
            # Limite por turno (QO-018): excedentes são descartados com
            # registro, nunca executados.
            discarded.append(f"limite de {MAX_PROPOSALS_PER_TURN} propostas por turno")
            continue
        proposals.append(draft)
    return proposals, discarded


def _repair_json(raw: str) -> str | None:
    """Tenta reparo determinístico de JSON truncado/desbalanceado.

    Modelos locais pequenos às vezes omituem fechadores no fim da resposta
    (ex.: o ``}`` do objeto de proposta) ou embrulham o JSON em prosa. A
    estratégia é conservadora: extrai o substring entre a primeira ``{`` e
    a última ``}``, faz uma varredura com estado de string e fecha
    implicitamente aberturas omitidas; só devolve a cadeia se ela parseia
    como JSON. Caso contrário devolve ``None`` — o chamador descarta com
    registro e o turno nunca falha (REQ-041).

    Args:
        raw: saída bruta do modelo.

    Returns:
        JSON reparado (string parseável) ou ``None`` se irrecuperável.
    """
    start = raw.find("{")
    end = raw.rfind("}")
    if start == -1 or end <= start:
        return None
    candidate = raw[start : end + 1]
    closers = {"{": "}", "[": "]"}
    out: list[str] = []
    stack: list[str] = []
    in_string = False
    escaped = False
    for ch in candidate:
        if in_string:
            out.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
            out.append(ch)
        elif ch in "{[":
            stack.append(ch)
            out.append(ch)
        elif ch in "}]":
            matching = "{" if ch == "}" else "["
            if stack and stack[-1] == ch:
                stack.pop()
                out.append(ch)
            elif matching in stack:
                # O modelo omitiu fechadores intermediários: fecha-os
                # implicitamente até o par correspondente (ex.: objeto de
                # proposta sem ``}`` antes do ``]``).
                while len(stack) > 1 and stack[-1] != matching:
                    out.append(closers[stack.pop()])
                stack.pop()
                out.append(ch)
            else:
                return None
        else:
            out.append(ch)
    if in_string:
        out.append('"')
    for opener in reversed(stack):
        out.append(closers[opener])
    repaired = "".join(out)
    try:
        json.loads(repaired)
    except json.JSONDecodeError:
        return None
    return repaired


def _validate_params_shallow(draft: ProposalDraft) -> str | None:
    """Validação superficial de parâmetros (revalidação plena na execução).

    Returns:
        ``None`` se aceitável; mensagem legível do problema caso contrário.
    """
    params = draft.params
    if draft.action_type == "criar_agendamento":
        if not _non_empty_str(params.get("title")):
            return "title obrigatório (string não vazia)"
        if not _non_empty_str(params.get("cron_expression")):
            return "cron_expression obrigatório (string não vazia)"
        for optional in ("instructions", "timezone", "external_site_id"):
            value = params.get(optional)
            if value is not None and not isinstance(value, str):
                return f"{optional} deve ser string"
        return None
    if draft.action_type == "criar_tarefa":
        if not _non_empty_str(params.get("title")):
            return "title obrigatório (string não vazia)"
        priority = params.get("priority")
        if priority is not None and (
            not isinstance(priority, str) or priority not in _TASK_PRIORITIES
        ):
            return f"priority deve ser uma de {sorted(_TASK_PRIORITIES)}"
        for optional in ("description", "due_date"):
            value = params.get(optional)
            if value is not None and not isinstance(value, str):
                return f"{optional} deve ser string"
        return None
    if draft.action_type == "consultar_site":
        urls = params.get("urls")
        if not isinstance(urls, list) or not urls:
            return "urls obrigatório (lista com 1 a 3 URLs)"
        if len(urls) > MAX_CONSULT_URLS_PER_PROPOSAL:
            return (
                f"urls deve ter no máximo "
                f"{MAX_CONSULT_URLS_PER_PROPOSAL} itens"
            )
        for url in urls:
            if not isinstance(url, str) or not url.startswith("https://"):
                return "urls deve conter apenas URLs https://"
        remember = params.get("remember")
        if remember is not None and not isinstance(remember, bool):
            return "remember deve ser booleano"
        return None
    # cadastrar_site
    if not _non_empty_str(params.get("name")):
        return "name obrigatório (string não vazia)"
    if not _non_empty_str(params.get("url")):
        return "url obrigatório (string não vazia)"
    return None


def _non_empty_str(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


class ProposalDetector:
    """Handler do job ``chat_proposal_detect`` (registrado no worker).

    Fluxo: mensagens do turno → inferência local de classificação →
    parse defensivo → solicitações de aprovação (TTL 24 h) + atividades
    de criação na conversa. Falhas de inferência propagam para o job
    (retry/DEAD via JobService); propostas não são criadas duas vezes
    porque o job é idempotente por mensagem do assistente.
    """

    def __init__(
        self,
        *,
        messages: MessageRepository,
        conversations: ConversationService,
        inference: InferenceClient,
        proposal_approvals: ApprovalService,
        activities: ActivityService,
        audit: AuditLogRepository,
        sites: ExternalSiteService | None = None,
        jobs: JobService | None = None,
    ) -> None:
        self._messages = messages
        self._conversations = conversations
        self._inference = inference
        self._approvals = proposal_approvals
        self._activities = activities
        self._audit = audit
        # Dependências do fast path da consulta web (QO-020); ausentes, o
        # fluxo normal de aprovação permanece o único caminho.
        self._sites = sites
        self._jobs = jobs

    async def run(self, payload: dict[str, Any]) -> None:
        """Executa a detecção de propostas de um turno."""
        conversation_id = UUID(str(payload["conversation_id"]))
        assistant_message_id = UUID(str(payload["assistant_message_id"]))

        assistant = await self._messages.find_by_id(assistant_message_id)
        if assistant is None or str(assistant.conversation_id) != str(conversation_id):
            logger.info(
                "chat_proposal_detect_message_missing",
                assistant_message_id=str(assistant_message_id),
            )
            return
        history = await self._messages.list_by_conversation(conversation_id, limit=10)
        user_content = _last_user_content_before(history, assistant_message_id)
        if user_content is None:
            logger.info(
                "chat_proposal_detect_no_user_message",
                conversation_id=str(conversation_id),
            )
            return

        prompt = build_detection_prompt(
            user_message=user_content, assistant_message=assistant.content
        )
        chunks: list[str] = []
        async for chunk in self._inference.stream(prompt):
            if chunk.text is not None:
                chunks.append(chunk.text)
        raw = "".join(chunks)

        proposals, discarded = parse_proposals(raw)
        for reason in discarded:
            await self._record_discard(
                conversation_id=conversation_id,
                assistant_message_id=assistant_message_id,
                reason=reason,
            )
        if not proposals:
            logger.info(
                "chat_proposal_detect_none",
                conversation_id=str(conversation_id),
                discarded=len(discarded),
            )
            return

        conversation = await self._conversations.get_conversation(conversation_id)
        for draft in proposals:
            if draft.action_type == "consultar_site":
                # Fast path (QO-020): host já na allowlist habilitada não
                # precisa de novo cartão — enfileira a consulta direto e
                # registra o atalho para auditoria.
                handled = await self._try_allowlist_fastpath(
                    conversation_id=conversation_id,
                    user_id=conversation.user_id,
                    assistant_message_id=assistant_message_id,
                    draft=draft,
                    question=user_content,
                )
                if handled:
                    continue
            await self._create_proposal(
                conversation_id=conversation_id,
                user_id=conversation.user_id,
                assistant_message_id=assistant_message_id,
                draft=draft,
                question=(
                    user_content if draft.action_type == "consultar_site" else None
                ),
            )

    async def _try_allowlist_fastpath(
        self,
        *,
        conversation_id: UUID,
        user_id: UUID,
        assistant_message_id: UUID,
        draft: ProposalDraft,
        question: str,
    ) -> bool:
        """Executa a consulta sem cartão quando todos os hosts estão na allowlist.

        Returns:
            ``True`` quando o fast path foi aplicado (job ``chat_consult``
            enfileirado + atividade auditável); ``False`` quando qualquer
            URL não pôde ser casado com um site habilitado — o fluxo
            normal de aprovação continua.
        """
        if self._sites is None or self._jobs is None:
            return False
        targets: list[dict[str, str]] = []
        hosts: list[str] = []
        for raw_url in draft.params.get("urls") or []:
            if not isinstance(raw_url, str):
                return False
            try:
                normalized = normalize_url(raw_url)
            except SsrfValidationError:
                return False
            site = await self._sites.find_enabled_by_host(
                user_id=user_id, host=normalized.host
            )
            if site is None:
                return False
            # R-04 (revisão independente): o alvo é o URL **do site da
            # allowlist** — exatamente o conteúdo que o usuário aprovou ao
            # cadastrar/habilitar o site; o URL proposto apenas direcionou
            # o casamento por host. O gateway revalida SSRF no fetch.
            targets.append({"site_id": str(site.id), "url": site.url})
            hosts.append(normalized.host)
        if not targets:
            return False
        # Atividade auditável do atalho ANTES do enfileiramento (R-03):
        # uma consulta executada nunca fica sem registro do atalho.
        await self._activities.start(
            CONSULT_FASTPATH_ACTIVITY_KIND,
            summary="Consulta à internet sem novo cartão (allowlist)",
            payload={
                "conversation_id": str(conversation_id),
                "assistant_message_id": str(assistant_message_id),
                "hosts": hosts,
                "site_ids": [t["site_id"] for t in targets],
            },
            event_type="ConsultaFastPath",
        )
        await self._jobs.enqueue(
            kind=CHAT_CONSULT_JOB,
            payload={
                "conversation_id": str(conversation_id),
                "question": question[:MAX_QUESTION_CHARS],
                "targets": targets,
            },
            # Idempotente por mensagem do assistente: reprocessamento do
            # job de detecção não duplica a consulta.
            idempotency_key=f"chat_consult:{assistant_message_id}",
        )
        logger.info(
            "chat_consult_fastpath",
            conversation_id=str(conversation_id),
            hosts=hosts,
        )
        return True

    async def _create_proposal(
        self,
        *,
        conversation_id: UUID,
        user_id: UUID,
        assistant_message_id: UUID,
        draft: ProposalDraft,
        question: str | None = None,
    ) -> None:
        payload: dict[str, Any] = {
            "conversation_id": str(conversation_id),
            "message_id": str(assistant_message_id),
            # V-04: os serviços de destino exigem user_id na execução.
            "user_id": str(user_id),
            "action_type": draft.action_type,
            "params": draft.params,
            "justification": draft.justification,
        }
        if question is not None:
            # Consulta web: a pergunta original guia a resposta do job
            # ``chat_consult`` (truncada — V-04 da validação do plano).
            payload["question"] = question[:MAX_QUESTION_CHARS]
        request = await self._approvals.create_request(
            operation=CHAT_PROPOSAL_OPERATION,
            payload=payload,
        )
        # Atividade na conversa: o tailer SSE a entrega ao front (V-05).
        await self._activities.start(
            PROPOSAL_ACTIVITY_KIND,
            summary=f"Proposta de ação: {draft.action_type}",
            payload={
                "conversation_id": str(conversation_id),
                "approval_request_id": str(request.id),
                "action_type": draft.action_type,
                "justification": draft.justification,
            },
            event_type="PropostaCriada",
        )
        logger.info(
            "chat_proposal_created",
            approval_request_id=str(request.id),
            action_type=draft.action_type,
            conversation_id=str(conversation_id),
        )

    async def _record_discard(
        self, *, conversation_id: UUID, assistant_message_id: UUID, reason: str
    ) -> None:
        """Registro de descarte (REQ-041/AC-058) — sem conteúdo de proposta.

        O descarte não vira atividade na conversa (não polui o SSE nem o
        histórico); fica na auditoria com o motivo, sem os parâmetros.
        """
        await self._audit.record(
            actor="system",
            action="chat_proposal_discarded",
            target=str(assistant_message_id),
            payload={"conversation_id": str(conversation_id), "reason": reason},
        )
        logger.info(
            "chat_proposal_discarded",
            conversation_id=str(conversation_id),
            reason=reason,
        )


def _last_user_content_before(
    history: list[Any], assistant_message_id: UUID
) -> str | None:
    """Conteúdo da última mensagem do usuário anterior à resposta."""
    for message in reversed(history):
        if message.id == assistant_message_id:
            continue
        if message.role == "user":
            content = message.content.strip()
            return content or None
    return None


__all__ = [
    "CHAT_PROPOSAL_DETECT_JOB",
    "CHAT_PROPOSAL_OPERATION",
    "CHAT_PROPOSAL_TTL",
    "MAX_CONSULT_URLS_PER_PROPOSAL",
    "MAX_PROPOSALS_PER_TURN",
    "PROPOSAL_ACTION_TYPES",
    "PROPOSAL_ACTIVITY_KIND",
    "ProposalDetector",
    "ProposalDraft",
    "build_detection_prompt",
    "parse_proposals",
]
