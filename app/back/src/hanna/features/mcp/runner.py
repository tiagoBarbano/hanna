"""Job ``external_tool_call`` — chamada de ferramenta externa no chat.

Parte da feature ``integracoes-mcp`` (plano §0 decisão 6 / §4): após a
classificação da proposta (``PermissionGuard``) ou a aprovação de uma
proposta ``PROTEGIDA`` (executor), o worker executa o job
``external_tool_call``:

1. **Revalidação no instante da execução** (V-06 — revogação imediata,
   REQ-070/AC-083): a ferramenta precisa existir na allowlist, estar
   habilitada e ser de origem MCP; o grant precisa existir; o servidor de
   origem precisa existir e estar habilitado. ``confirm_approval``/
   ``validate_use`` revalidam apenas a aprovação — este runner é a única
   camada que revalida allowlist/grant/habilitação na chamada.
2. Conexão resolvida via ``McpConnectorService.connection_for`` (bearer
   descriptografado **apenas in-memory** — REQ-068).
3. Chamada do conector (``McpConnectorService.call_tool`` — seam de
   transporte; o resultado já passa por ``redact`` com a credencial como
   segredo conhecido).
4. Resultado → mensagem do assistente na conversa (conteúdo externo entre
   delimitadores — padrão :mod:`hanna.integrations.content_guard`,
   REQ-039/AC-055) + atividade + auditoria ``mcp_tool_called`` (sem
   credencial nem corpo de conteúdo).

Falha graciosa (AC-082/REQ-069 — o núcleo não é afetado):

- revalidação reprovada (revogada/desabilitada/removida): registrada e
  propagada — o job vai a ``DEAD`` **sem reexecução** (``max_attempts=1``
  no enqueue — V-02);
- falha de transporte (inatingível/handshake/timeout/401): registrada
  (mensagem no chat + atividade ``FALHOU`` + auditoria) e propagada →
  ``DEAD`` sem retry automático;
- erro remoto da ferramenta (``ok=False``): registrado como falha sem
  propagar (o job conclui — a ferramenta respondeu; o erro é resultado,
  não falha de infraestrutura).

# SDD: REQ-067, REQ-069, REQ-070, RN-027, AC-080, AC-082, AC-083
"""

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from hanna.features.activities.repository import AuditLogRepository
from hanna.features.activities.service import ActivityService
from hanna.features.conversations.service import ConversationService
from hanna.features.mcp.connector import DEFAULT_TIMEOUT_SECONDS, McpConnectorError
from hanna.features.mcp.repository import McpServerRepository
from hanna.features.mcp.service import McpConnectorService
from hanna.features.permissions.repository import (
    ToolPermissionRepository,
    ToolRepository,
)
from hanna.integrations.content_guard import wrap_external_content
from hanna.shared.logging import get_logger

logger = get_logger(__name__)

#: Kind do job (registrado no poller do worker; ``max_attempts=1`` — V-02).
EXTERNAL_TOOL_CALL_JOB = "external_tool_call"

#: Kind da atividade de chamada (entregue pelo tailer SSE vigente).
EXTERNAL_TOOL_ACTIVITY_KIND = "external_tool_call"


@dataclass(frozen=True)
class _ToolContext:
    """Contexto revalidado da ferramenta (origem MCP confirmada)."""

    server_id: UUID
    server_name: str
    external_name: str


class _ToolUnavailable(Exception):
    """Revalidação reprovada (V-06): a chamada não deve acontecer."""


class ExternalToolRunner:
    """Handler do job ``external_tool_call`` (registrado no worker).

    Fluxo: revalidação plena (V-06) → conexão (bearer in-memory) →
    chamada do conector → resultado como mensagem do assistente na
    conversa + atividade + auditoria ``mcp_tool_called``.

    O bearer nunca aparece em mensagens, atividades ou auditoria
    (RNF-015/AC-081); resultados e erros já passam por ``redact`` no
    conector com a credencial como segredo conhecido.
    """

    def __init__(
        self,
        *,
        conversations: ConversationService,
        activities: ActivityService,
        audit: AuditLogRepository,
        tools: ToolRepository,
        permissions: ToolPermissionRepository,
        servers: McpServerRepository,
        connectors: McpConnectorService,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        self._conversations = conversations
        self._activities = activities
        self._audit = audit
        self._tools = tools
        self._permissions = permissions
        self._servers = servers
        self._connectors = connectors
        self._timeout_seconds = timeout_seconds

    async def run(self, payload: dict[str, Any]) -> None:
        """Executa uma chamada de ferramenta externa aprovada.

        Raises:
            McpConnectorError: revalidação reprovada ou falha de
                transporte — registrada antes de propagar; o poller leva
                o job a ``DEAD`` sem reexecução (``max_attempts=1`` —
                V-02). Erro remoto da ferramenta **não** propaga.
        """
        # Payload malformado não é corrigível por retry: registra e
        # encerra sem atividade pendurada (mesmo padrão do
        # ``consult_runner`` — R-01 da revisão independente).
        try:
            conversation_id = UUID(str(payload["conversation_id"]))
            tool_name = str(payload["tool_name"])
        except (KeyError, ValueError, TypeError):
            logger.error(
                "external_tool_call_invalid_payload", payload=sorted(payload)
            )
            return
        raw_params = payload.get("tool_params")
        tool_params = raw_params if isinstance(raw_params, dict) else {}
        raw_proposal_id = payload.get("proposal_id")
        proposal_id = str(raw_proposal_id) if raw_proposal_id is not None else None

        activity = await self._activities.start(
            EXTERNAL_TOOL_ACTIVITY_KIND,
            summary=f"Ferramenta externa em andamento: {tool_name}",
            payload={
                "conversation_id": str(conversation_id),
                "tool_name": tool_name,
            },
            event_type="ExternalToolIniciada",
        )
        activity_id = activity.activity.id

        # V-06: revalidação plena no instante da execução — revogação
        # entre proposta/aprovação e execução tem efeito imediato
        # (REQ-070/AC-083).
        try:
            context = await self._revalidate(tool_name)
        except _ToolUnavailable as exc:
            await self._record_failure(
                activity_id=activity_id,
                conversation_id=conversation_id,
                tool_name=tool_name,
                server_name=None,
                message=str(exc),
                audit_error="tool_not_available",
            )
            raise McpConnectorError(str(exc), code="tool_not_available") from exc

        connection = await self._connectors.connection_for(context.server_id)
        try:
            result = await self._connectors.call_tool(
                connection,
                context.external_name,
                tool_params,
                timeout_seconds=self._timeout_seconds,
            )
        except McpConnectorError as exc:
            # Falha de transporte: registra (chat + atividade + auditoria
            # sem segredos) e propaga → DEAD sem retry (V-02/AC-082).
            await self._record_failure(
                activity_id=activity_id,
                conversation_id=conversation_id,
                tool_name=tool_name,
                server_name=context.server_name,
                message=exc.message,
                audit_error=exc.code,
            )
            raise

        if not result.ok:
            # A ferramenta respondeu com erro: resultado de negócio, não
            # falha de infraestrutura — registra e conclui o job.
            await self._record_failure(
                activity_id=activity_id,
                conversation_id=conversation_id,
                tool_name=tool_name,
                server_name=context.server_name,
                message=result.text,
                audit_error="remote_tool_error",
            )
            return

        await self._conversations.persist_assistant_message(
            conversation_id=conversation_id,
            content=(
                f"Ferramenta externa `{tool_name}` ({context.server_name}) "
                f"retornou:\n\n{wrap_external_content(result.text)}"
            ),
        )
        await self._activities.complete(
            activity_id, summary=f"Ferramenta externa {tool_name} executada"
        )
        await self._audit.record(
            actor="user",
            action="mcp_tool_called",
            target=tool_name,
            payload=self._audit_payload(
                conversation_id=conversation_id,
                tool_name=tool_name,
                context=context,
                ok=True,
                proposal_id=proposal_id,
            ),
        )
        logger.info(
            "external_tool_called",
            tool=tool_name,
            server=context.server_name,
            conversation_id=str(conversation_id),
        )

    # -------------------------------------------------------------- internos

    async def _revalidate(self, tool_name: str) -> _ToolContext:
        """Revalida allowlist/grant/habilitação no instante da execução.

        Raises:
            _ToolUnavailable: ferramenta inexistente/não-MCP/desabilitada,
                grant ausente (revogado) ou servidor ausente/desabilitado.
        """
        info = await self._tools.find_mcp_tool(tool_name)
        if info is None or info.mcp_server_id is None:
            raise _ToolUnavailable("ferramenta fora da allowlist de externas")
        if not info.tool.enabled:
            raise _ToolUnavailable("ferramenta desabilitada")
        grant = await self._permissions.find(info.tool.id, None)
        if grant is None:
            raise _ToolUnavailable("permissão revogada")
        server = await self._servers.find_by_id(info.mcp_server_id)
        if server is None:
            raise _ToolUnavailable("servidor de origem removido")
        if not server.enabled:
            raise _ToolUnavailable("servidor desabilitado")
        return _ToolContext(
            server_id=server.id,
            server_name=server.name,
            external_name=info.external_name or tool_name,
        )

    async def _record_failure(
        self,
        *,
        activity_id: UUID,
        conversation_id: UUID,
        tool_name: str,
        server_name: str | None,
        message: str,
        audit_error: str,
    ) -> None:
        """Registra falha de chamada (chat + atividade + auditoria).

        A mensagem é segura: erros do conector já vêm sem stack/segredos
        (:func:`_connection_error`) e o texto remoto já passou por
        ``redact`` com a credencial como segredo conhecido (AC-081/082).
        """
        await self._conversations.persist_assistant_message(
            conversation_id=conversation_id,
            content=(
                f"Não foi possível executar a ferramenta externa "
                f"`{tool_name}`: {message}"
            ),
        )
        await self._activities.fail(
            activity_id,
            summary=f"Ferramenta externa {tool_name} falhou: {message}",
        )
        await self._audit.record(
            actor="user",
            action="mcp_tool_called",
            target=tool_name,
            payload={
                "tool": tool_name,
                "server": server_name,
                "conversation_id": str(conversation_id),
                "ok": False,
                "error": audit_error,
            },
        )
        logger.warning(
            "external_tool_call_failed",
            tool=tool_name,
            error=audit_error,
        )

    @staticmethod
    def _audit_payload(
        *,
        conversation_id: UUID,
        tool_name: str,
        context: _ToolContext,
        ok: bool,
        proposal_id: str | None,
    ) -> dict[str, Any]:
        """Payload de auditoria da chamada (metadados — sem corpo)."""
        payload: dict[str, Any] = {
            "tool": tool_name,
            "server": context.server_name,
            "server_id": str(context.server_id),
            "conversation_id": str(conversation_id),
            "ok": ok,
        }
        if proposal_id is not None:
            payload["proposal_id"] = proposal_id
        return payload


__all__ = [
    "EXTERNAL_TOOL_ACTIVITY_KIND",
    "EXTERNAL_TOOL_CALL_JOB",
    "ExternalToolRunner",
]
