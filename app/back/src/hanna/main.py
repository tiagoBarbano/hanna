"""Fábrica da aplicação FastAPI da HANNA.

Routers → Services → Repositories (asyncpg); middlewares de correlação e
autenticação; exception handlers globais; CORS restrito ao front.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from mcp.server.streamable_http_manager import (
    StreamableHTTPASGIApp,
    StreamableHTTPSessionManager,
)

from hanna import __version__
from hanna.config.settings import Settings, get_settings
from hanna.features.activities.repository import (
    ActivityRepository,
    AuditLogRepository,
)
from hanna.features.activities.router import router as activities_router
from hanna.features.activities.service import ActivityService
from hanna.features.agents.repository import AgentRepository
from hanna.features.agents.router import router as agents_router
from hanna.features.agents.service import AgentService
from hanna.features.approvals.repository import ApprovalRequestRepository
from hanna.features.approvals.router import router as approvals_router
from hanna.features.approvals.service import ApprovalService
from hanna.features.auth.middleware import AuthMiddleware
from hanna.features.auth.repository import UserRepository, UserSessionRepository
from hanna.features.auth.router import router as auth_router
from hanna.features.auth.service import AuthService
from hanna.features.backup.router import router as backup_router
from hanna.features.backup.service import BackupService
from hanna.features.chat.repository import ConversationEventRepository
from hanna.features.chat.router import router as chat_router
from hanna.features.chat.service import ChatService
from hanna.features.commands.router import router as commands_router
from hanna.features.commands.service import CommandService
from hanna.features.conversations.repository import (
    ConversationRepository,
    MessageRepository,
)
from hanna.features.conversations.router import router as conversations_router
from hanna.features.conversations.service import ConversationService
from hanna.features.dashboard.digest_repository import DigestRepository
from hanna.features.dashboard.repository import DashboardRepository
from hanna.features.dashboard.router import router as dashboard_router
from hanna.features.dashboard.service import DashboardService
from hanna.features.external_sites.repository import (
    ExternalSiteRepository,
    RepositorySiteResolver,
)
from hanna.features.external_sites.router import router as external_sites_router
from hanna.features.external_sites.service import ExternalSiteService
from hanna.features.jobs.repository import JobRepository
from hanna.features.jobs.service import JobService
from hanna.features.mcp.repository import (
    McpServerConfigRepository,
    McpServerRepository,
    McpTokenRepository,
)
from hanna.features.mcp.router import router as mcp_router
from hanna.features.mcp.server import (
    McpMountRoute,
    McpServices,
    build_mcp_server,
)
from hanna.features.mcp.server_auth import McpBearerAuthMiddleware
from hanna.features.mcp.service import (
    McpConnectorService,
    McpServerAdminService,
    McpTokenService,
)
from hanna.features.mcp.vault import McpVault
from hanna.features.memory.repository import MemoryRepository
from hanna.features.memory.router import router as memories_router
from hanna.features.memory.service import MemoryService
from hanna.features.models.device_flow import CopilotDeviceFlow
from hanna.features.models.repository import ModelRepository
from hanna.features.models.router import router as models_router
from hanna.features.models.seed import seed_env_model
from hanna.features.models.service import ModelsService
from hanna.features.notifications.proactivity import ProactivityService
from hanna.features.notifications.repository import NotificationRepository
from hanna.features.notifications.router import router as notifications_router
from hanna.features.notifications.service import NotificationService
from hanna.features.permissions.repository import (
    ToolExecutionRepository,
    ToolPermissionRepository,
    ToolRepository,
)
from hanna.features.permissions.router import router as permissions_router
from hanna.features.permissions.service import PermissionGuard, ToolService
from hanna.features.schedules.repository import (
    ScheduleRepository,
    ScheduleRunRepository,
)
from hanna.features.schedules.router import router as schedules_router
from hanna.features.schedules.service import ScheduleService
from hanna.features.tasks.repository import TaskRepository
from hanna.features.tasks.router import router as tasks_router
from hanna.features.tasks.service import TaskService
from hanna.inference.client import InferenceClient
from hanna.inference.embeddings import LocalEmbeddingClient
from hanna.integrations.external import (
    ExternalDataGateway,
    ExternalDataPolicy,
    ExternalFetchLimits,
)
from hanna.integrations.providers import ProviderSpec
from hanna.integrations.providers.coingecko import coingecko_provider
from hanna.shared.db import DatabasePool
from hanna.shared.events import InProcessEventBus
from hanna.shared.exceptions import DomainError
from hanna.shared.logging import configure_logging, get_logger
from hanna.shared.request_context import RequestIdMiddleware
from hanna.shared.security import hash_password
from hanna.shared.vault import SecretVault
from hanna.worker.sandbox import SandboxRunner

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Inicializa o pool de banco e faz o bootstrap do usuário single-user.

    O ``session_manager`` do servidor MCP (V-03) precisa viver no lifespan:
    ``run()`` abre o task group que processa as sessões Streamable HTTP.
    """
    pool: DatabasePool = app.state.db_pool
    await pool.init()
    await _bootstrap_single_user(app)
    # Seed idempotente do modelo de ambiente no registry (QO-001):
    # compatibilidade com o comportamento vigente; ON CONFLICT (name)
    # DO NOTHING é seguro com API e worker competindo no boot.
    # SDD: REQ-075 (QO-001)
    settings: Settings = app.state.settings
    await seed_env_model(
        pool,
        base_url=settings.inference_base_url,
        model=settings.inference_model,
        api_key=settings.inference_api_key,
        vault=app.state.models_vault,
    )
    session_manager: StreamableHTTPSessionManager = app.state.mcp_session_manager
    try:
        async with session_manager.run():
            yield
    finally:
        copilot_device_flow: CopilotDeviceFlow | None = getattr(
            app.state, "copilot_device_flow", None
        )
        if copilot_device_flow is not None:
            await copilot_device_flow.aclose()
        inference_client: InferenceClient | None = getattr(
            app.state, "inference_client", None
        )
        if inference_client is not None:
            await inference_client.aclose()
        await pool.close()


async def _bootstrap_single_user(app: FastAPI) -> None:
    """Cria o usuário single-user a partir da configuração/ambiente (RN-006).

    A senha inicial vem de ``HANNA_SINGLE_USER_PASSWORD``; nenhum segredo é
    hardcoded. Sem a senha configurada, o boot apenas registra um alerta.
    """
    settings: Settings = app.state.settings
    users: UserRepository = app.state.users
    existing = await users.find_single_user()
    if existing is not None:
        return
    if settings.single_user_password is None:
        logger.warning("single_user_not_bootstrapped", reason="password_not_configured")
        return
    user = await users.create(
        username=settings.single_user_username,
        password_hash=hash_password(settings.single_user_password),
    )
    logger.info("single_user_bootstrapped", user_id=str(user.id))


def create_app(settings: Settings | None = None) -> FastAPI:
    """Cria a aplicação FastAPI com todas as camadas e middlewares."""
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    if not settings.database_url:
        raise RuntimeError(
            "HANNA_DATABASE_URL must be set (ver .env.example); "
            "nenhum DSN padrão é aceito."
        )

    pool = DatabasePool(settings.database_url)
    users = UserRepository(pool)
    sessions = UserSessionRepository(pool)
    auth_service = AuthService(
        users,
        sessions,
        token_ttl=timedelta(hours=settings.session_ttl_hours),
    )

    # Atividades/auditoria (mínimo dos passos 3–5; completo no passo 11).
    event_bus = InProcessEventBus()
    activity_service = ActivityService(ActivityRepository(pool))
    audit_repository = AuditLogRepository(pool)

    # Aprovações por operação (passo 4 — RN-002..004).
    approval_service = ApprovalService(
        ApprovalRequestRepository(pool),
        activity_service,
        audit_repository,
        event_bus=event_bus,
        ttl=timedelta(minutes=settings.approval_ttl_minutes),
    )

    # Permissões e guarda de autorização (passo 3 — RN-001, REQ-009).
    tools = ToolRepository(pool)
    tool_permissions = ToolPermissionRepository(pool)
    tool_service = ToolService(tools, tool_permissions, audit_repository)
    permission_guard = PermissionGuard(
        tools,
        tool_permissions,
        activity_service,
        audit_repository,
        approval_service,
        event_bus=event_bus,
    )

    # Comandos locais em sandbox (passo 8 — RNF-002/RN-008/AC-018).
    # SDD: RNF-002, RN-008, AC-018, AC-025
    tool_executions = ToolExecutionRepository(pool)
    sandbox_runner = SandboxRunner(
        image=settings.sandbox_image,
        timeout_seconds=settings.sandbox_timeout_seconds,
        cpus=settings.sandbox_cpus,
        memory_limit=settings.sandbox_memory_limit,
        pids_limit=settings.sandbox_pids_limit,
    )
    command_service = CommandService(
        pool,
        tools,
        tool_executions,
        permission_guard,
        approval_service,
        activity_service,
        audit_repository,
        sandbox_runner,
    )

    # Jobs/outbox (base do passo 5; turno do assistente no passo 7).
    job_service = JobService(
        pool,
        JobRepository(pool),
        audit_repository,
        default_max_attempts=settings.worker_job_max_attempts,
        retry_base_seconds=settings.worker_job_retry_base_seconds,
    )

    # Agentes e execuções (passo 9 — REQ-007/008).
    # SDD: REQ-007, REQ-008, AC-007, AC-008
    agent_service = AgentService(pool, AgentRepository(pool), job_service)

    # Tarefas, histórico e projetos mínimos (passo 10 — REQ-011/012).
    # SDD: REQ-011, REQ-012, AC-011, AC-012, AC-013
    task_service = TaskService(pool, TaskRepository(pool), job_service)

    # Notificações in-app e sugestões proativas (passo 11 — RN-007/REQ-015).
    # SDD: RN-007, REQ-015, AC-016, AC-023
    notification_service = NotificationService(NotificationRepository(pool))
    proactivity_service = ProactivityService(notification_service, audit_repository)

    # Dashboard — cinco elementos do REQ-013 (passo 12).
    # SDD: REQ-013, AC-014
    # SDD: REQ-051, AC-065 (digest-diario-mural — campo aditivo)
    dashboard_service = DashboardService(
        DashboardRepository(pool),
        username=settings.single_user_username,
        digests=DigestRepository(pool),
    )

    # Ponto único de divulgação de dados externos (passo 12).
    # SDD: RNF-004, RN-009, AC-020, AC-026
    # SDD: REQ-018, RN-011, AC-028, AC-029 (fetch_json — provedores fechados)
    # SDD: REQ-025, RN-016, RN-017, RNF-005 (provider "site" + allowlist)
    external_sites_repository = ExternalSiteRepository(pool)
    external_site_service = ExternalSiteService(pool, external_sites_repository)
    external_providers: dict[str, ProviderSpec] = {
        "coingecko": coingecko_provider(settings.coingecko_base_url)
    }
    external_gateway = ExternalDataGateway(
        ExternalDataPolicy(enabled=settings.external_enabled),
        audit_repository,
        event_bus=event_bus,
        providers=external_providers,
        site_resolver=RepositorySiteResolver(external_sites_repository),
        limits=ExternalFetchLimits(
            timeout_seconds=settings.external_timeout_seconds,
            connect_timeout_seconds=settings.external_connect_timeout_seconds,
            max_retries=settings.external_max_retries,
            max_response_bytes=settings.external_max_response_bytes,
            min_request_interval_seconds=(
                settings.external_min_request_interval_seconds
            ),
        ),
    )

    # Agendamentos de tarefas (agendamentos-tarefas — plano §4.1). A criação
    # só existe no router autenticado (RN-012); a varredura vive no worker.
    # SDD: REQ-016, REQ-017, RN-012, AC-027
    schedule_service = ScheduleService(
        pool,
        ScheduleRepository(pool),
        ScheduleRunRepository(pool),
        job_service,
        audit_repository,
        default_timezone=settings.schedules_default_timezone,
        commands_enabled=settings.schedules_commands_enabled,
        catchup_max_occurrences=settings.schedules_catchup_max_occurrences,
        sites=external_sites_repository,
    )

    # Conversas, memória e chat (passo 7 — REQ-002..006).
    # SDD: REQ-002, REQ-004, REQ-005, REQ-006, RN-009
    embedding_client = LocalEmbeddingClient(
        settings.embeddings_model, device=settings.embeddings_device
    )
    memory_service = MemoryService(pool, MemoryRepository(pool), embedding_client)
    conversation_service = ConversationService(
        pool,
        ConversationRepository(pool),
        MessageRepository(pool),
        job_service,
        memory_service,
        context_messages=settings.inference_context_messages,
        memory_limit=settings.inference_memory_limit,
        event_bus=event_bus,
        # Persona por conversa (REQ-077): agente selecionado entra no
        # contexto do turno (RN-035: não altera permissões).
        agents=AgentRepository(pool),
    )
    chat_service = ChatService(
        ConversationEventRepository(pool),
        conversation_service,
        poll_interval_seconds=settings.chat_sse_poll_interval_seconds,
    )

    # Servidor MCP da HANNA (passo 3 — REQ-061..064; decisões 1/4/5).
    # O servidor é sempre construído e montado em /mcp; quem responde é a
    # guarda fail-closed (env ∧ toggle no app ∧ token bearer ativo).
    # SDD: REQ-061, REQ-062, REQ-063, REQ-064, AC-075, AC-076, AC-077, AC-078
    mcp_token_service = McpTokenService(
        pool, McpTokenRepository(pool), audit_repository
    )
    mcp_config_repository = McpServerConfigRepository(pool)
    mcp_admin_service = McpServerAdminService(
        pool, mcp_config_repository, audit_repository
    )
    # Conectores MCP externos (passo 4 — REQ-065/066): credencial no vault
    # Fernet (fail-closed sem chave — REQ-068); importação classifica por
    # annotation (decisão 8 do plano).
    mcp_connector_service = McpConnectorService(
        pool,
        McpServerRepository(pool),
        tools,
        tool_permissions,
        McpVault(settings.mcp_credential_key),
        audit_repository,
    )
    mcp_server = build_mcp_server(
        McpServices(
            memory=memory_service,
            conversations=conversation_service,
            schedules=schedule_service,
            tasks=task_service,
        ),
        audit=audit_repository,
        allowed_hosts=settings.mcp_allowed_hosts,
    )
    # Cliente de inferência: a construção valida loopback (RN-009) e falha
    # no boot se a configuração apontar para fora da rede local, salvo
    # opt-in explícito do dono (``inference_allow_non_loopback``).
    inference_client = InferenceClient(
        settings.inference_base_url,
        model=settings.inference_model,
        timeout_seconds=settings.inference_timeout_seconds,
        connect_timeout_seconds=settings.inference_connect_timeout_seconds,
        max_retries=settings.inference_max_retries,
        max_tokens=settings.inference_max_tokens,
        api_key=settings.inference_api_key,
        allow_non_loopback=settings.inference_allow_non_loopback,
    )

    # Registry de modelos de inferência (ux-navegacao-selecao-modelo —
    # REQ-072/073): vault DEDICADO (``HANNA_MODELS_CREDENTIAL_KEY``; blast
    # radius separado da chave MCP) com fail-closed ao salvar chave
    # (QA-004/RNF-017); RN-034 reusa o opt-in vigente de inferência
    # não-loopback (sem novo mecanismo de política).
    # SDD: REQ-072, REQ-073, RNF-017, RN-034
    models_vault = SecretVault(
        settings.models_credential_key,
        env_var="HANNA_MODELS_CREDENTIAL_KEY",
        label="credencial do modelo",
    )
    models_service = ModelsService(
        pool,
        ModelRepository(pool),
        audit_repository,
        vault=models_vault,
        allow_non_loopback=settings.inference_allow_non_loopback,
    )
    # Device flow GitHub do preset Copilot (REQ-080 — Marco 10): grant
    # pendente em memória (QA-002), token criptografado na linha do modelo
    # (QA-003/RNF-019), opt-in dedicado de egress de autenticação
    # (fail-closed; separado do desvio de inferência RN-034).
    # SDD: REQ-080, RNF-019, RN-037, AC-097, QA-002, QA-003
    # SDD: REQ-080, RNF-019, RN-037, AC-097, QA-002, QA-003
    copilot_device_flow = CopilotDeviceFlow(
        pool,
        repository=ModelRepository(pool),
        audit=audit_repository,
        vault=models_vault,
        client_id=settings.copilot_github_client_id,
        enabled=settings.copilot_device_flow_enabled,
    )

    app = FastAPI(
        title="HANNA API",
        version=__version__,
        description="Assistente pessoal de IA local-first (MVP).",
        lifespan=lifespan,
    )

    app.state.settings = settings
    app.state.db_pool = pool
    app.state.users = users
    app.state.sessions = sessions
    app.state.auth_service = auth_service
    app.state.event_bus = event_bus
    app.state.activity_service = activity_service
    app.state.audit_repository = audit_repository
    app.state.approval_service = approval_service
    app.state.tool_service = tool_service
    app.state.permission_guard = permission_guard
    app.state.tool_executions = tool_executions
    app.state.sandbox_runner = sandbox_runner
    app.state.command_service = command_service
    app.state.agent_service = agent_service
    app.state.task_service = task_service
    app.state.notification_service = notification_service
    app.state.proactivity_service = proactivity_service
    app.state.dashboard_service = dashboard_service
    app.state.backup_service = BackupService(
        backup_dir=settings.backup_dir,
        activities=ActivityRepository(pool),
        audit=audit_repository,
        jobs=job_service,
        backup_enabled=settings.backup_enabled,
    )
    app.state.external_gateway = external_gateway
    app.state.external_site_service = external_site_service
    app.state.schedule_service = schedule_service
    app.state.job_service = job_service
    app.state.embedding_client = embedding_client
    app.state.memory_service = memory_service
    app.state.conversation_service = conversation_service
    app.state.chat_service = chat_service
    app.state.inference_client = inference_client
    app.state.models_service = models_service
    app.state.models_vault = models_vault
    app.state.copilot_device_flow = copilot_device_flow
    app.state.mcp_token_service = mcp_token_service
    app.state.mcp_admin_service = mcp_admin_service
    app.state.mcp_connector_service = mcp_connector_service
    app.state.mcp_server_config = mcp_config_repository
    app.state.mcp_session_manager = mcp_server.session_manager

    # Ordem de empilhamento (o último adicionado fica mais externo):
    # request_id → CORS → autenticação. O CORS fica FORA do Auth: o
    # preflight OPTIONS (sem cookie) e as respostas 401/403 do Auth só
    # alcançam o browser se passarem pelo CORSMiddleware, que adiciona os
    # headers de CORS — sem isso o browser bloqueia a leitura da resposta
    # (RNF-001/AC-017).
    app.add_middleware(
        AuthMiddleware,
        auth_service=auth_service,
        cookie_name=settings.session_cookie_name,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type"],
    )
    app.add_middleware(RequestIdMiddleware)

    # Montagem do servidor MCP em /mcp: rota ASGI dedicada (o ``Mount`` do
    # Starlette devolveria 307 para /mcp — ver McpMountRoute); o ASGI app do
    # SDK é envolvido pelo bearer fail-closed (decisão 5) e ``/mcp`` é
    # dispensado de cookie no AuthMiddleware (PUBLIC_PATHS).
    # SDD: REQ-061, REQ-062, REQ-064, AC-075, AC-077
    app.router.routes.append(
        McpMountRoute(
            McpBearerAuthMiddleware(
                StreamableHTTPASGIApp(mcp_server.session_manager),
                token_service=mcp_token_service,
                config_repository=mcp_config_repository,
                users=users,
                audit=audit_repository,
                server_enabled=settings.mcp_server_enabled,
            )
        )
    )

    @app.exception_handler(DomainError)
    async def domain_error_handler(request: Request, exc: DomainError) -> JSONResponse:
        content: dict[str, object] = {"error": exc.code, "message": exc.message}
        if exc.details:
            content["details"] = exc.details
        return JSONResponse(status_code=exc.status_code, content=content)

    app.include_router(auth_router, prefix="/api/v1")
    app.include_router(permissions_router, prefix="/api/v1")
    app.include_router(approvals_router, prefix="/api/v1")
    app.include_router(conversations_router, prefix="/api/v1")
    app.include_router(memories_router, prefix="/api/v1")
    app.include_router(chat_router, prefix="/api/v1")
    app.include_router(commands_router, prefix="/api/v1")
    app.include_router(agents_router, prefix="/api/v1")
    app.include_router(tasks_router, prefix="/api/v1")
    app.include_router(activities_router, prefix="/api/v1")
    app.include_router(notifications_router, prefix="/api/v1")
    app.include_router(dashboard_router, prefix="/api/v1")
    app.include_router(schedules_router, prefix="/api/v1")
    app.include_router(external_sites_router, prefix="/api/v1")
    app.include_router(backup_router, prefix="/api/v1")
    app.include_router(mcp_router, prefix="/api/v1")
    app.include_router(models_router, prefix="/api/v1")

    @app.get(
        "/api/v1/health",
        tags=["health"],
        summary="Health check local (RNF-005)",
    )
    async def health() -> dict[str, str]:
        """Health check público do processo API."""
        return {"status": "ok", "version": __version__}

    return app
