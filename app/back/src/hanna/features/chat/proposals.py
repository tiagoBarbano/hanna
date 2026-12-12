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
# SDD: REQ-067, RN-027, AC-080 (integracoes-mcp — decisão 6)
import json
from collections.abc import Sequence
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
from hanna.features.mcp.runner import EXTERNAL_TOOL_CALL_JOB
from hanna.features.permissions.repository import ToolRepository
from hanna.features.permissions.service import PermissionGuard, ToolAction
from hanna.inference.client import InferenceClient
from hanna.integrations.ssrf import SsrfValidationError, normalize_url
from hanna.shared.exceptions import ApprovalRequiredError, PermissionDeniedError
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
#: adicionado pela feature ``consulta-web-agente``, REQ-045;
#: ``ferramenta_externa`` adicionado pela feature ``integracoes-mcp``,
#: REQ-067/decisão 6). Tipo fora daqui é descartado com registro, nunca
#: vira solicitação (defesa em profundidade).
PROPOSAL_ACTION_TYPES = frozenset(
    {
        "criar_agendamento",
        "criar_tarefa",
        "cadastrar_site",
        "consultar_site",
        "ferramenta_externa",
    }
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
    *,
    user_message: str,
    assistant_message: str,
    external_tools: Sequence[tuple[str, str]] = (),
) -> list[dict[str, str]]:
    """Monta o prompt curto de classificação (RN-022 — só conteúdo local).

    Args:
        user_message: Última mensagem do usuário do turno.
        assistant_message: Resposta persistida da assistente.
        external_tools: Pares ``(nome, descrição)`` das ferramentas MCP
            externas disponíveis (decisão 6 — integracoes-mcp). Quando
            presentes, o prompt instrui o modelo a usar
            ``ferramenta_externa`` apenas com os nomes listados.

    Returns:
        Mensagens ``(system, user)`` prontas para a inferência local.
    """
    system = _DETECTION_SYSTEM
    if external_tools:
        listed = "\n".join(
            f'- "{name}": {description.strip()[:300]}'
            for name, description in external_tools
        )
        system += (
            "\n\nFerramentas externas disponíveis (servidores MCP "
            "cadastrados pelo dono). Quando o usuário pedir para usar uma "
            "delas, emita uma proposta com action_type "
            '"ferramenta_externa" e params {"name": "<nome exato da lista '
            'abaixo>", "params": {...}} (argumentos da ferramenta; pode ser '
            "objeto vazio). Use somente os nomes listados abaixo:\n"
            f"{listed}"
        )
    return [
        {"role": "system", "content": system},
        {
            "role": "user",
            "content": (
                f"Usuário: {user_message}\n\n"
                f"Assistente: {assistant_message}\n\n"
                'Responda com {"proposals": []} se não houver ação.'
            ),
        },
    ]


def parse_proposals(
    raw: str,
    *,
    external_tool_names: frozenset[str] | None = None,
) -> tuple[list[ProposalDraft], list[str]]:
    """Faz o parse defensivo da saída do modelo (REQ-041, AC-058).

    Returns:
        Tupla ``(propostas, descartes)``. JSON inválido → ``([], [motivo])``
        sem exceção (o turno não falha por proposta malformada). Quando o
        parse estrito falha, tenta-se um reparo determinístico de JSON
        truncado/desbalanceado (frequente em modelos locais pequenos);
        só se o reparo também falhar a saída vira descarte. Tipos fora da
        lista fechada e parâmetros insuficientes viram descartes com motivo
        legível.

    Args:
        raw: saída bruta do modelo.
        external_tool_names: nomes das ferramentas externas disponíveis
            (integracoes-mcp — decisão 6); quando informado, propostas
            ``ferramenta_externa`` com nome fora da lista são descartadas.
            ``None`` desliga a verificação de lista (revalidação plena
            fica com o detector/runner).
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
        # Normalização defensiva (validação ao vivo com GitHub MCP real):
        # modelos locais pequenos às vezes emitem o nome da ferramenta
        # externa diretamente como ``action_type`` em vez do contrato
        # ``ferramenta_externa`` + ``params.name``. Quando o valor é um
        # nome da lista de ferramentas externas, normalizamos para o
        # contrato (sem ampliar a lista fechada — a revalidação plena fica
        # com o detector/runner).
        if (
            isinstance(action_type, str)
            and action_type not in PROPOSAL_ACTION_TYPES
            and external_tool_names is not None
            and action_type in external_tool_names
        ):
            logger.info("chat_proposal_external_name_normalized")
            params = item.get("params")
            normalized_params: dict[str, object] = (
                dict(params) if isinstance(params, dict) else {}
            )
            normalized_params.setdefault("name", action_type)
            item = {
                **item,
                "action_type": "ferramenta_externa",
                "params": normalized_params,
            }
            action_type = "ferramenta_externa"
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
        problem = _validate_params_shallow(draft, external_tool_names)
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


def _validate_params_shallow(
    draft: ProposalDraft,
    external_tool_names: frozenset[str] | None = None,
) -> str | None:
    """Validação superficial de parâmetros (revalidação plena na execução).

    Args:
        draft: proposta parseada.
        external_tool_names: nomes das ferramentas externas disponíveis
            (``None`` desliga a verificação de lista — decisão 6).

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
    if draft.action_type == "ferramenta_externa":
        name = params.get("name")
        if not _non_empty_str(name):
            return "name obrigatório (string não vazia)"
        if external_tool_names is not None and name not in external_tool_names:
            return f"ferramenta externa não disponível: {name!r}"
        tool_params = params.get("params")
        if tool_params is not None and not isinstance(tool_params, dict):
            return "params deve ser objeto"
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
        tools: ToolRepository | None = None,
        permission_guard: PermissionGuard | None = None,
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
        # Ferramentas externas no chat (integracoes-mcp — decisão 6);
        # ausentes, propostas ``ferramenta_externa`` são descartadas e o
        # catálogo não aparece no prompt.
        self._tools = tools
        self._permission_guard = permission_guard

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

        # Ferramentas externas disponíveis para o prompt e para a
        # validação de nomes (integracoes-mcp — decisão 6).
        external_tools = await self._tools.list_external_tools() if self._tools else []
        prompt = build_detection_prompt(
            user_message=user_content,
            assistant_message=assistant.content,
            external_tools=[
                (item.tool.name, item.tool.description) for item in external_tools
            ],
        )
        chunks: list[str] = []
        async for chunk in self._inference.stream(prompt):
            if chunk.text is not None:
                chunks.append(chunk.text)
        raw = "".join(chunks)

        proposals, discarded = parse_proposals(
            raw,
            external_tool_names=(
                frozenset(item.tool.name for item in external_tools)
                if external_tools
                else None
            ),
        )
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
            if draft.action_type == "ferramenta_externa":
                # Decisão 6: classificação consciente via PermissionGuard
                # na proposta — negado → descarta + audita; PROTEGIDA →
                # cartão de aprovação; LIVRE/CONDICIONADA → job
                # ``external_tool_call`` (max_attempts=1 — V-02).
                await self._handle_external_tool(
                    conversation_id=conversation_id,
                    user_id=conversation.user_id,
                    assistant_message_id=assistant_message_id,
                    draft=draft,
                )
                continue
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

    async def _handle_external_tool(
        self,
        *,
        conversation_id: UUID,
        user_id: UUID,
        assistant_message_id: UUID,
        draft: ProposalDraft,
    ) -> None:
        """Roteia a proposta ``ferramenta_externa`` (decisão 6 do plano).

        - ferramenta desconhecida/indisponível na allowlist → descarte
          registrado (mesmo caminho dos tipos inválidos — REQ-041);
        - :meth:`PermissionGuard.authorize` é o ponto único de
          classificação (RN-027):
          - negado → a guarda já auditou (``tool_action_denied`` —
            AC-009); nenhum cartão nem job;
          - ``PROTEGIDA`` → a guarda cria a solicitação de aprovação
            (operação ``chat_proposal``, TTL de 24 h do serviço de
            propostas) e só falta a atividade/cartão na conversa;
          - ``LIVRE``/``CONDICIONADA`` → job ``external_tool_call`` com
            ``max_attempts=1`` (V-02 — sem reexecução; a CONDICIONADA já
            registrou atividade dentro da guarda). O runner revalida
            allowlist/grant/habilitação no instante da execução (V-06).
        """
        tool_name = str(draft.params.get("name") or "")
        info = await self._tools.find_mcp_tool(tool_name) if self._tools else None
        if info is None or info.mcp_server_id is None:
            await self._record_discard(
                conversation_id=conversation_id,
                assistant_message_id=assistant_message_id,
                reason=f"ferramenta externa indisponível: {tool_name}",
            )
            return
        if self._permission_guard is None or self._jobs is None:
            # Sem guarda/job (composição parcial): fluxo normal de
            # aprovação — a execução continua passando pela guarda na
            # borda do executor.
            await self._create_proposal(
                conversation_id=conversation_id,
                user_id=user_id,
                assistant_message_id=assistant_message_id,
                draft=draft,
            )
            return
        action = ToolAction(
            tool_id=info.tool.id,
            operation=CHAT_PROPOSAL_OPERATION,
            payload={
                "conversation_id": str(conversation_id),
                "message_id": str(assistant_message_id),
                "user_id": str(user_id),
                "action_type": "ferramenta_externa",
                "params": draft.params,
                "justification": draft.justification,
            },
        )
        try:
            await self._permission_guard.authorize(action)
        except PermissionDeniedError:
            # A guarda já auditou a negação (AC-009); a proposta não gera
            # cartão nem job (AC-080).
            logger.info(
                "external_tool_proposal_denied",
                tool=tool_name,
                conversation_id=str(conversation_id),
            )
            return
        except ApprovalRequiredError as exc:
            # PROTEGIDA: a guarda já criou a solicitação; resta a
            # atividade/cartão na conversa (entregue pelo tailer SSE).
            request_id = str((exc.details or {}).get("approval_request_id") or "")
            await self._activities.start(
                PROPOSAL_ACTIVITY_KIND,
                summary=f"Proposta de ação: {draft.action_type}",
                payload={
                    "conversation_id": str(conversation_id),
                    "approval_request_id": request_id,
                    "action_type": draft.action_type,
                    "justification": draft.justification,
                },
                event_type="PropostaCriada",
            )
            logger.info(
                "external_tool_proposal_approval_required",
                approval_request_id=request_id,
                tool=tool_name,
                conversation_id=str(conversation_id),
            )
            return
        # LIVRE/CONDICIONADA: executa imediato (RN-027/AC-080). A chave de
        # idempotência inclui a ferramenta: duas propostas externas no
        # mesmo turno não colidem (ON CONFLICT DO NOTHING descartaria a
        # segunda).
        await self._jobs.enqueue(
            kind=EXTERNAL_TOOL_CALL_JOB,
            payload={
                "conversation_id": str(conversation_id),
                "tool_name": tool_name,
                "tool_params": draft.params.get("params") or {},
            },
            idempotency_key=(
                f"external_tool_call:{assistant_message_id}:{tool_name}"
            ),
            max_attempts=1,
        )
        logger.info(
            "external_tool_call_enqueued",
            tool=tool_name,
            conversation_id=str(conversation_id),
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
