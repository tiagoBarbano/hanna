"""Montagem do servidor MCP da HANNA (SDK oficial ``mcp`` v2 — decisão 4).

``build_mcp_server`` cria o ``MCPServer`` com as cinco ferramentas
somente leitura (REQ-061/AC-078) e **invoca ``streamable_http_app()``**
para materializar o ``session_manager`` (a propriedade ``server.session_manager``
só existe depois dessa chamada — verificado no SDK v2.3). O Starlette
retornado é **descartado**: a montagem em ``/mcp`` usa o
``StreamableHTTPASGIApp(session_manager)`` diretamente (o ASGI app do SDK
não checa o path — a checagem é da rota Starlette interna, que geraria
307; experimento registrado no run).

Wiring obrigatório (V-03): o ``session_manager.run()`` precisa viver no
lifespan da API (``main.lifespan`` usa ``app.state.mcp_session_manager``)
e o ``transport_security`` é construído com os loopbacks sempre permitidos
+ hosts extras de ``mcp_allowed_hosts`` (cenário LAN documentado no README;
proteção contra DNS rebinding — 421 Host inválido, 403 Origin inválido).

Auditoria ``mcp_tool_called`` (REQ-063): middleware de contexto do SDK
(``Server.middleware``) observa ``tools/call`` — registra ferramenta e
sucesso/falha **sem** os argumentos do chamada (podem conter dados do
dono) e sem o token.

# SDD: REQ-061, REQ-063, RNF-016, AC-078
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from mcp.server.context import CallNext, HandlerResult, ServerRequestContext
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.context import Context
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.mcpserver.tools import Tool
from mcp.server.transport_security import TransportSecuritySettings
from mcp_types import CallToolResult, ToolAnnotations
from starlette.routing import BaseRoute, Match
from starlette.types import ASGIApp, Receive, Scope, Send

from hanna.features.activities.repository import AuditLogRepository
from hanna.features.conversations.service import ConversationService
from hanna.features.mcp import tools as mcp_tools
from hanna.features.mcp.server_auth import MCP_USER_STATE_KEY
from hanna.features.memory.service import MemoryService
from hanna.features.schedules.service import ScheduleService
from hanna.features.tasks.service import TaskService
from hanna.shared.logging import get_logger

logger = get_logger(__name__)

#: Nome do servidor MCP na handshake ``initialize``.
SERVER_NAME = "hanna"
SERVER_VERSION = "0.1.0"


@dataclass(frozen=True)
class McpServices:
    """Serviços reusados pelas cinco ferramentas (sem regra nova — §1)."""

    memory: MemoryService
    conversations: ConversationService
    schedules: ScheduleService
    tasks: TaskService


def _current_user_id(ctx: Context) -> UUID:
    """Dono do token bearer corrente (gravado pelo middleware em ``scope``).

    Raises:
        ToolError: quando o contexto não traz dono — fail-closed (a requisição
            deveria ter sido barrada pelo middleware bearer antes do SDK).
    """
    request = ctx.request_context.request
    state = getattr(request, "state", None)
    user_id = getattr(state, MCP_USER_STATE_KEY, None) if state is not None else None
    if not isinstance(user_id, UUID):
        raise ToolError("não autenticado")
    return user_id


class _ToolCallAuditMiddleware:
    """Audita ``tools/call`` como ``mcp_tool_called`` (REQ-063/RNF-015).

    Middleware de contexto do SDK (``Server.middleware``): observa método e
    params crus. O payload leva apenas o nome da ferramenta e o resultado —
    nunca os argumentos (dados do dono) nem o token.
    """

    def __init__(self, audit: AuditLogRepository) -> None:
        self._audit = audit

    async def __call__(
        self,
        ctx: ServerRequestContext[Any, Any],
        call_next: CallNext,
    ) -> HandlerResult:
        if ctx.method != "tools/call":
            return await call_next(ctx)
        name = _tool_name(ctx.params)
        try:
            result = await call_next(ctx)
        except Exception as exc:
            await self._record(name, ok=False, error=type(exc).__name__)
            raise
        await self._record(name, ok=not _is_error_result(result))
        return result

    async def _record(self, name: str, *, ok: bool, error: str | None = None) -> None:
        payload: dict[str, Any] = {"tool": name, "ok": ok}
        if error is not None:
            payload["error"] = error
        try:
            await self._audit.record(
                actor="user",
                action="mcp_tool_called",
                target=name,
                payload=payload,
            )
        except Exception:
            # Auditoria nunca derruba a resposta MCP (melhor esforço).
            logger.warning("mcp_tool_audit_failed", tool=name, exc_info=True)


def _tool_name(params: Mapping[str, Any] | None) -> str:
    """Nome da ferramenta em ``tools/call`` (params crus, sem validação)."""
    if isinstance(params, dict):
        name = params.get("name")
        if isinstance(name, str):
            return name
    return "<unknown>"


def _is_error_result(result: HandlerResult) -> bool:
    """Um resultado de ``tools/call`` é erro quando ``is_error`` está ativo."""
    return isinstance(result, CallToolResult) and bool(result.is_error)


def _read_only() -> ToolAnnotations:
    """Annotations de somente leitura (AC-078; snake_case do SDK v2)."""
    return ToolAnnotations(
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    )


def _normalize_allowed_hosts(
    allowed_hosts: str | Sequence[str] | None,
) -> list[str]:
    """Normaliza ``mcp_allowed_hosts`` (string CSV ou lista) em entradas."""
    if allowed_hosts is None:
        return []
    if isinstance(allowed_hosts, str):
        return [entry.strip() for entry in allowed_hosts.split(",") if entry.strip()]
    return [entry.strip() for entry in allowed_hosts if entry.strip()]


def build_transport_security(
    allowed_hosts: str | Sequence[str] | None = None,
) -> TransportSecuritySettings:
    """Proteção contra DNS rebinding (V-03): loopbacks + hosts extras.

    Args:
        allowed_hosts: valor de ``mcp_allowed_hosts`` (CSV ou lista; ex.:
            ``192.168.1.50:8001``). Cada entrada vira Host exato e, quando
            sem porta, Origin com curinga de porta. Loopbacks permanecem.
    """
    hosts = ["127.0.0.1:*", "localhost:*", "[::1]:*"]
    origins = [
        "http://127.0.0.1:*",
        "http://localhost:*",
        "http://[::1]:*",
    ]
    for entry in _normalize_allowed_hosts(allowed_hosts):
        hosts.append(entry)
        origins.append(f"http://{entry}")
        # Revisão independente (SUGGESTION 2): API atrás de proxy HTTPS na
        # LAN também é cenário válido — clientes de navegador enviam
        # Origin https; clientes MCP não enviam Origin (sem impacto).
        origins.append(f"https://{entry}")
        if ":" not in entry:
            origins.append(f"http://{entry}:*")
            origins.append(f"https://{entry}:*")
    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=hosts,
        allowed_origins=origins,
    )


def build_mcp_server(
    services: McpServices,
    *,
    audit: AuditLogRepository | None = None,
    allowed_hosts: str | Sequence[str] | None = None,
) -> MCPServer[Any]:
    """Constrói o ``MCPServer`` com as cinco ferramentas + auditoria.

    Chama ``streamable_http_app()`` de lado a lado para materializar o
    ``session_manager`` (V-03); o Starlette retornado é descartado — quem
    monta o ASGI app em ``/mcp`` é ``mount_mcp_asgi_app``.
    """
    memory_services = services.memory
    conversation_services = services.conversations
    schedule_services = services.schedules
    task_services = services.tasks

    async def search_memory(ctx: Context, query: str, limit: int = 5) -> str:
        return await mcp_tools.hanna_search_memory(
            memory_services, _current_user_id(ctx), query, limit
        )

    async def list_conversations(ctx: Context, limit: int = 20) -> str:
        return await mcp_tools.hanna_list_conversations(
            conversation_services, _current_user_id(ctx), limit
        )

    async def get_conversation(ctx: Context, conversation_id: str) -> str:
        return await mcp_tools.hanna_get_conversation(
            conversation_services, _current_user_id(ctx), conversation_id
        )

    async def list_schedules(
        ctx: Context, status: str | None = None, limit: int = 20
    ) -> str:
        return await mcp_tools.hanna_list_schedules(
            schedule_services, _current_user_id(ctx), status, limit
        )

    async def list_tasks(ctx: Context, status: str | None = None) -> str:
        return await mcp_tools.hanna_list_tasks(
            task_services, _current_user_id(ctx), status
        )

    tool_specs = [
        Tool.from_function(
            search_memory,
            name="hanna_search_memory",
            description=(
                "Busca semântica nas memórias do usuário (fatos, preferências, "
                "episódios). Args: query (texto da busca), limit (1–100, default 5)."
            ),
            annotations=_read_only(),
        ),
        Tool.from_function(
            list_conversations,
            name="hanna_list_conversations",
            description=(
                "Lista as conversas do usuário (mais recentes primeiro). "
                "Args: limit (1–100, default 20)."
            ),
            annotations=_read_only(),
        ),
        Tool.from_function(
            get_conversation,
            name="hanna_get_conversation",
            description=(
                "Retorna uma conversa do usuário com suas mensagens em ordem "
                "cronológica. Args: conversation_id (UUID)."
            ),
            annotations=_read_only(),
        ),
        Tool.from_function(
            list_schedules,
            name="hanna_list_schedules",
            description=(
                "Lista os agendamentos do usuário. Args: status (filtro opcional), "
                "limit (1–100, default 20)."
            ),
            annotations=_read_only(),
        ),
        Tool.from_function(
            list_tasks,
            name="hanna_list_tasks",
            description=(
                "Lista as tarefas do usuário. Args: status (filtro opcional)."
            ),
            annotations=_read_only(),
        ),
    ]

    middleware: list[Any] = []
    if audit is not None:
        middleware.append(_ToolCallAuditMiddleware(audit))

    server: MCPServer[Any] = MCPServer(
        name=SERVER_NAME,
        title="HANNA",
        description=(
            "Assistente pessoal HANNA — leitura somente de memória, conversas, "
            "agendamentos e tarefas do dono."
        ),
        version=SERVER_VERSION,
        tools=tool_specs,
        middleware=middleware or None,
    )
    # Materializa o session_manager (a propriedade só existe depois); o
    # Starlette retornado é descartado pela montagem direta em /mcp.
    server.streamable_http_app(
        transport_security=build_transport_security(allowed_hosts),
        json_response=True,
    )
    return server


class McpMountRoute(BaseRoute):
    """Rota ASGI do mount MCP (``/mcp`` e ``/mcp/...``) sem redirecionamento.

    O ``Mount`` do Starlette só casaria ``/mcp/`` (regex ``^/mcp/``) e
    devolveria **307** para ``/mcp`` — o que quebraria clientes MCP reais,
    que POSTam exatamente na URL configurada. Esta rota aceita o prefixo e
    os subcaminhos; o ASGI app do SDK (``StreamableHTTPASGIApp``) não
    inspeciona o path (verificado no experimento do run integracoes-mcp).

    Herda ``BaseRoute`` para ser aceita pelo ``Router`` do Starlette
    (``app.router.routes``) e por tipagem do mypy.
    """

    prefix = "/mcp"

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    def matches(self, scope: Scope) -> tuple[Match, Scope]:
        if scope["type"] != "http":
            return Match.NONE, {}
        path: str = scope["path"]
        if path == self.prefix or path.startswith(f"{self.prefix}/"):
            return Match.FULL, {}
        return Match.NONE, {}

    async def handle(self, scope: Scope, receive: Receive, send: Send) -> None:
        await self.app(scope, receive, send)
