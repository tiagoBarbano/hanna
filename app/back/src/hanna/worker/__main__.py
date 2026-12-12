"""Processo worker da HANNA (passos 4–5 do plano §7).

Composição: reconciliações no boot (``bootstrap.py``), APScheduler de
expirações a cada 30 s (``scheduler.py``) e poller de jobs com
``FOR UPDATE SKIP LOCKED`` (``poller.py``). O runner de agentes e o executor
de sandbox entram nos passos 8–9.

A composição é extraída em ``compose_worker`` (testável sem event loop de
produção); ``main`` apenas inicializa o pool, executa o ciclo de vida e
faz a limpeza (cancelamento gracioso do poller, scheduler, cliente de
inferência e pool).
"""

# SDD: AC-008, AC-015 (base), RN-003, RN-004
import asyncio
import contextlib
from dataclasses import dataclass
from pathlib import Path

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from hanna.config.settings import Settings, get_settings
from hanna.features.activities.repository import ActivityRepository, AuditLogRepository
from hanna.features.activities.service import ActivityService
from hanna.features.agents.repository import AgentRepository
from hanna.features.agents.runner import AgentRunRunner
from hanna.features.agents.service import (
    AGENT_RUN_JOB,
    AgentService,
)
from hanna.features.approvals.repository import ApprovalRequestRepository
from hanna.features.approvals.service import ApprovalService
from hanna.features.backup.restore_runner import BACKUP_RESTORE_JOB, RestoreRunner
from hanna.features.backup.runner import BackupRunner
from hanna.features.chat.consult_runner import CHAT_CONSULT_JOB, ConsultRunner
from hanna.features.chat.proposal_executor import ProposalExecutor
from hanna.features.chat.proposals import (
    CHAT_PROPOSAL_DETECT_JOB,
    CHAT_PROPOSAL_TTL,
    ProposalDetector,
)
from hanna.features.chat.service import AssistantTurnRunner
from hanna.features.conversations.repository import (
    ConversationRepository,
    MessageRepository,
)
from hanna.features.conversations.service import (
    ASSISTANT_TURN_JOB_KIND,
    ConversationService,
)
from hanna.features.dashboard.digest_repository import DigestRepository
from hanna.features.dashboard.digest_runner import DigestRunner
from hanna.features.external_sites.repository import (
    ExternalSiteRepository,
    RepositorySiteResolver,
)
from hanna.features.external_sites.service import ExternalSiteService
from hanna.features.jobs.repository import JobRepository
from hanna.features.jobs.service import JobService
from hanna.features.mcp.repository import McpServerRepository
from hanna.features.mcp.runner import EXTERNAL_TOOL_CALL_JOB, ExternalToolRunner
from hanna.features.mcp.service import McpConnectorService
from hanna.features.mcp.vault import McpVault
from hanna.features.memory.repository import MemoryRepository
from hanna.features.memory.service import MemoryService
from hanna.features.models.seed import seed_env_model
from hanna.features.notifications.repository import NotificationRepository
from hanna.features.notifications.service import NotificationService
from hanna.features.permissions.repository import (
    ToolPermissionRepository,
    ToolRepository,
)
from hanna.features.permissions.service import PermissionGuard
from hanna.features.schedules.repository import (
    ScheduleRepository,
    ScheduleRunRepository,
)
from hanna.features.schedules.runner import ScheduleRunRunner
from hanna.features.schedules.service import SCHEDULE_RUN_JOB, ScheduleService
from hanna.features.tasks.repository import TaskRepository
from hanna.features.tasks.runner import TaskCreateRunner
from hanna.features.tasks.service import (
    TASK_CREATE_JOB,
    TaskService,
)
from hanna.inference.client import InferenceClient
from hanna.inference.embeddings import LocalEmbeddingClient
from hanna.inference.factory import ModelClientFactory
from hanna.integrations.external import (
    ExternalDataGateway,
    ExternalDataPolicy,
    ExternalFetchLimits,
)
from hanna.integrations.providers import ProviderSpec
from hanna.integrations.providers.coingecko import coingecko_provider
from hanna.shared.db import DatabasePool
from hanna.shared.logging import configure_logging, get_logger
from hanna.shared.vault import SecretVault
from hanna.worker.bootstrap import bootstrap_worker
from hanna.worker.poller import JobHandler, Poller
from hanna.worker.scheduler import build_scheduler

logger = get_logger(__name__)

#: Caminhos candidatos do ``backup.sh`` dentro do contêiner (a imagem
#: instala o pacote via pip — o layout de árvore de origem não se aplica).
#: Fonte de verdade no contêiner: ``/app/scripts`` (``COPY scripts`` do
#: Dockerfile); o fallback mantém a execução a partir da árvore do repo.
_BACKUP_SCRIPT_CANDIDATES = (
    Path("/app/scripts/backup.sh"),
    Path(__file__).resolve().parents[3] / "scripts" / "backup.sh",
)


def _default_backup_script() -> Path:
    """Resolve o caminho de ``backup.sh`` disponível neste ambiente."""
    for candidate in _BACKUP_SCRIPT_CANDIDATES:
        if candidate.is_file():
            return candidate
    # Sem candidato: mantém o primeiro para a falha ficar explícita
    # (fail-closed com FALHOU + notificação — AC-070).
    return _BACKUP_SCRIPT_CANDIDATES[0]


@dataclass(frozen=True)
class WorkerComponents:
    """Componentes compostos do processo worker (superfície testável)."""

    settings: Settings
    pool: DatabasePool
    approval_service: ApprovalService
    job_service: JobService
    agent_service: AgentService
    task_service: TaskService
    memory_service: MemoryService
    conversation_service: ConversationService
    inference_client: InferenceClient
    model_factory: ModelClientFactory
    schedule_service: ScheduleService | None
    proposal_detector: ProposalDetector
    proposal_executor: ProposalExecutor
    poller: Poller
    scheduler: AsyncIOScheduler


def compose_worker(settings: Settings, pool: DatabasePool) -> WorkerComponents:
    """Compõe serviços/repositórios do worker (construção, sem I/O).

    Handlers registrados no poller:

    - ``assistant_turn`` — turno do assistente via inferência local
      (SDD: REQ-002, REQ-003, AC-002, AC-003);
    - ``agent_run`` — runner de agentes via inferência local
      (SDD: REQ-007, REQ-008, AC-008);
    - ``task_create`` — criação de tarefa via conversa (SDD: REQ-011,
      REQ-012, AC-013);
    - ``chat_proposal_detect`` — detecção de propostas de ação após o
      turno (SDD: REQ-040, RN-023; chat-que-age).
    - ``external_tool_call`` — chamada de ferramenta MCP externa após
      classificação ``PermissionGuard``/aprovação (SDD: REQ-067,
      RN-027; integracoes-mcp — decisão 6).
    """
    activity_service = ActivityService(ActivityRepository(pool))
    audit_repository = AuditLogRepository(pool)
    approval_service = ApprovalService(
        ApprovalRequestRepository(pool),
        activity_service,
        audit_repository,
    )
    job_service = JobService(
        pool,
        JobRepository(pool),
        audit_repository,
        default_max_attempts=settings.worker_job_max_attempts,
        retry_base_seconds=settings.worker_job_retry_base_seconds,
    )

    # Agentes e tarefas (passos 9–10).
    agent_service = AgentService(pool, AgentRepository(pool), job_service)
    task_service = TaskService(pool, TaskRepository(pool), job_service)

    # Stack de conversas/memória para o turno do assistente (passo 7):
    # contexto = histórico + busca semântica de memória (embeddings locais).
    # SDD: REQ-002, REQ-004, REQ-005, RN-009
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
        # Persona por conversa (REQ-077): agente selecionado entra no
        # contexto do turno (RN-035: não altera permissões).
        agents=AgentRepository(pool),
    )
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
    # Fábrica de clientes por modelo do registry (RN-033): o turno, a
    # detecção de propostas e a consulta resolvem o modelo da conversa
    # (fallback ao padrão — REQ-075). O adaptador é escolhido pelo
    # protocolo do modelo (RN-036); o cliente fica em cache LRU e é
    # fechado no shutdown (sem vazamento de fd).
    # SDD: REQ-075, REQ-079, RN-033, RN-036, AC-089, AC-090
    model_factory = ModelClientFactory(
        pool,
        vault=SecretVault(
            settings.models_credential_key,
            env_var="HANNA_MODELS_CREDENTIAL_KEY",
            label="credencial do modelo",
        ),
        allow_non_loopback=settings.inference_allow_non_loopback,
        timeout_seconds=settings.inference_timeout_seconds,
        connect_timeout_seconds=settings.inference_connect_timeout_seconds,
        max_retries=settings.inference_max_retries,
        max_tokens=settings.inference_max_tokens,
    )
    turn_runner = AssistantTurnRunner(
        pool,
        conversation_service,
        inference_client,
        activity_service,
        job_service=job_service,
        model_resolver=model_factory,
    )
    agent_runner = AgentRunRunner(
        pool,
        AgentRepository(pool),
        agent_service,
        inference_client,
        activity_service,
    )
    task_create_runner = TaskCreateRunner(task_service)

    # Agendamentos de tarefas (agendamentos-tarefas — plano §4.4): serviço,
    # runner do job ``schedule_run`` e varredura opcional (opt-in via
    # ``HANNA_SCHEDULES_ENABLED``).
    # SDD: REQ-016, REQ-017, RN-012, AC-027
    # SDD: REQ-025 (provider "site" — allowlist no gateway do worker)
    schedules_repository = ScheduleRepository(pool)
    schedule_runs_repository = ScheduleRunRepository(pool)
    external_sites_repository = ExternalSiteRepository(pool)
    schedule_service = ScheduleService(
        pool,
        schedules_repository,
        schedule_runs_repository,
        job_service,
        audit_repository,
        default_timezone=settings.schedules_default_timezone,
        commands_enabled=settings.schedules_commands_enabled,
        catchup_max_occurrences=settings.schedules_catchup_max_occurrences,
        sites=external_sites_repository,
    )
    providers: dict[str, ProviderSpec] = {
        "coingecko": coingecko_provider(settings.coingecko_base_url)
    }
    # Gateway de acesso externo: criado sempre — a política
    # ``external_enabled`` bloqueia o tráfego quando desligado (RN-011),
    # então consultas web funcionam independentemente de agendamentos.
    external_fetch_gateway = ExternalDataGateway(
        ExternalDataPolicy(enabled=settings.external_enabled),
        audit_repository,
        providers=providers,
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
    schedule_run_runner = ScheduleRunRunner(
        schedule_service,
        schedule_runs_repository,
        activity_service,
        NotificationService(NotificationRepository(pool)),
        inference_client,
        gateway=external_fetch_gateway,
    )

    # Propostas de ação no chat (chat-que-age — plano §2, Alternativa A):
    # detecção por job (segunda inferência local, TTFT intacto — RN-023)
    # e execução por varredura periódica com revalidação na borda de uso.
    # TTL dedicado de 24 h (V-01 da validação do plano — QO-017).
    # SDD: REQ-040..043, RN-022/023, AC-056..058
    proposal_approvals = ApprovalService(
        ApprovalRequestRepository(pool),
        activity_service,
        audit_repository,
        ttl=CHAT_PROPOSAL_TTL,
    )

    # Ferramentas externas no chat (integracoes-mcp — decisão 6): a
    # guarda de permissões é o ponto único de classificação (RN-027 —
    # mesma allowlist dos agentes) e o runner ``external_tool_call``
    # revalida allowlist/grant/habilitação no instante da execução
    # (V-06 — revogação imediata, REQ-070/AC-083). O credencial do
    # conector sai do vault Fernet apenas in-memory (REQ-068).
    # SDD: REQ-067, REQ-069, REQ-070, RN-027, AC-080, AC-082, AC-083
    tools_repository = ToolRepository(pool)
    tool_permissions_repository = ToolPermissionRepository(pool)
    permission_guard = PermissionGuard(
        tools_repository,
        tool_permissions_repository,
        activity_service,
        audit_repository,
        proposal_approvals,
    )
    mcp_servers_repository = McpServerRepository(pool)
    mcp_connector_service = McpConnectorService(
        pool,
        mcp_servers_repository,
        tools_repository,
        tool_permissions_repository,
        McpVault(settings.mcp_credential_key),
        audit_repository,
    )
    external_tool_runner = ExternalToolRunner(
        conversations=conversation_service,
        activities=activity_service,
        audit=audit_repository,
        tools=tools_repository,
        permissions=tool_permissions_repository,
        servers=mcp_servers_repository,
        connectors=mcp_connector_service,
    )

    proposal_detector = ProposalDetector(
        messages=MessageRepository(pool),
        conversations=conversation_service,
        inference=inference_client,
        proposal_approvals=proposal_approvals,
        activities=activity_service,
        audit=audit_repository,
        # Fast path da consulta web (QO-020): lookup por host + enfileira
        # o job ``chat_consult`` sem cartão quando o host já está na
        # allowlist habilitada.
        sites=ExternalSiteService(pool, external_sites_repository),
        jobs=job_service,
        # Ferramentas externas no chat (decisão 6): catálogo no prompt +
        # classificação via PermissionGuard na proposta.
        tools=tools_repository,
        permission_guard=permission_guard,
        # RN-033: detecção usa o modelo da conversa (fallback padrão).
        model_resolver=model_factory,
    )
    proposal_executor = ProposalExecutor(
        pool=pool,
        approvals=ApprovalRequestRepository(pool),
        approval_service=approval_service,
        activities=activity_service,
        audit=audit_repository,
        conversations=conversation_service,
        schedules=schedule_service,
        tasks=task_service,
        sites=ExternalSiteService(pool, external_sites_repository),
        jobs=job_service,
    )
    # Consulta à internet no chat (consulta-web-agente — REQ-047): job
    # ``chat_consult`` fetcha os alvos aprovados e responde via inferência
    # local (RN-024), citando as origens.
    consult_runner = ConsultRunner(
        conversations=conversation_service,
        inference=inference_client,
        activities=activity_service,
        gateway=external_fetch_gateway,
        # RN-033: consulta usa o modelo da conversa (fallback padrão).
        model_resolver=model_factory,
    )

    # Digest diário no mural (digest-diario-mural — REQ-051): regenera o
    # resumo do dia por inferência local (RN-024) a cada hora (QO-002).
    digest_runner = DigestRunner(
        digests=DigestRepository(pool),
        inference=inference_client,
        activities=activity_service,
        audit=audit_repository,
    )

    # Backup agendado (backup-restauracao — REQ-054): job ``backup_daily``
    # no worker (opt-in ``HANNA_BACKUP_ENABLED``; QO-001 default 6 h). O
    # lock compartilhado garante exclusão mútua backup×restore no mesmo
    # processo (decisão 5/C2 do plano).
    backup_runner: BackupRunner | None = None
    restore_runner: RestoreRunner | None = None
    if settings.backup_enabled:
        backup_lock = asyncio.Lock()
        backup_runner = BackupRunner(
            script_path=_default_backup_script(),
            backup_dir=settings.backup_dir,
            passphrase_file=settings.backup_passphrase_file,
            config_file=settings.backup_config_file,
            retention_days=settings.backup_retention_days,
            activities=activity_service,
            audit=audit_repository,
            notifications=NotificationService(NotificationRepository(pool)),
            lock=backup_lock,
        )
        # Restore (REQ-059/RN-026): job ``backup_restore`` na fila — só é
        # enfileirado pelo endpoint autenticado (guard dedicado em
        # test_restore_no_autonomous_creation.py).
        restore_runner = RestoreRunner(
            backup_dir=settings.backup_dir,
            passphrase_file=settings.backup_passphrase_file,
            database_url=settings.database_url,
            restore_timeout_seconds=settings.backup_restore_timeout_seconds,
            activities=activity_service,
            audit=audit_repository,
            notifications=NotificationService(NotificationRepository(pool)),
            lock=backup_lock,
            backup_runner=backup_runner,
        )

    handlers: dict[str, JobHandler] = {
        ASSISTANT_TURN_JOB_KIND: turn_runner.run,
        AGENT_RUN_JOB: agent_runner.run,
        TASK_CREATE_JOB: task_create_runner.run,
        CHAT_PROPOSAL_DETECT_JOB: proposal_detector.run,
        CHAT_CONSULT_JOB: consult_runner.run,
        EXTERNAL_TOOL_CALL_JOB: external_tool_runner.run,
    }
    if settings.schedules_enabled:
        handlers[SCHEDULE_RUN_JOB] = schedule_run_runner.run
    if restore_runner is not None:
        # backup_restore (REQ-059): destrutivo, max_attempts=1 no enqueue
        # (V-03) — falha vai a DEAD sem retry automático.
        handlers[BACKUP_RESTORE_JOB] = restore_runner.run
    poller = Poller(
        job_service,
        handlers=handlers,
        poll_interval_seconds=settings.worker_poll_interval_seconds,
        batch_size=settings.worker_job_batch_size,
    )
    scheduler = build_scheduler(
        approval_service,
        schedule_service=(schedule_service if settings.schedules_enabled else None),
        sweep_interval_seconds=settings.schedules_sweep_interval_seconds,
        proposal_executor=proposal_executor,
        digest_runner=digest_runner,
        digest_interval_seconds=settings.digest_interval_seconds,
        backup_runner=backup_runner,
        backup_interval_seconds=settings.backup_interval_seconds,
    )

    return WorkerComponents(
        settings=settings,
        pool=pool,
        approval_service=approval_service,
        job_service=job_service,
        agent_service=agent_service,
        task_service=task_service,
        memory_service=memory_service,
        conversation_service=conversation_service,
        inference_client=inference_client,
        model_factory=model_factory,
        schedule_service=(schedule_service if settings.schedules_enabled else None),
        proposal_detector=proposal_detector,
        proposal_executor=proposal_executor,
        poller=poller,
        scheduler=scheduler,
    )


async def run_worker(
    settings: Settings, pool: DatabasePool
) -> tuple[WorkerComponents, asyncio.Task[None]]:
    """Compõe, faz o boot (reconciliações) e inicia scheduler + poller.

    Returns:
        ``(components, poller_task)`` — o chamador mantém ``poller_task``
        viva e chama ``stop_worker`` para o encerramento gracioso.
    """
    components = compose_worker(settings, pool)

    # Reconciliações no boot (RN-003 + jobs órfãos).
    await bootstrap_worker(
        approval_service=components.approval_service,
        job_service=components.job_service,
        orphan_stale_seconds=settings.worker_orphan_stale_seconds,
    )

    # Seed idempotente do modelo de ambiente no registry (QO-001) — o
    # worker compete com a API no boot (ON CONFLICT DO NOTHING). O vault
    # dedicado do registry é opcional aqui (QA-004): sem chave, o seed
    # persiste o modelo sem a chave de API.
    # SDD: REQ-075 (QO-001), RNF-017 (QA-004)
    await seed_env_model(
        pool,
        base_url=settings.inference_base_url,
        model=settings.inference_model,
        api_key=settings.inference_api_key,
        vault=SecretVault(
            settings.models_credential_key,
            env_var="HANNA_MODELS_CREDENTIAL_KEY",
            label="credencial do modelo",
        ),
    )

    components.scheduler.start()
    logger.info("worker.started")
    poller_task: asyncio.Task[None] = asyncio.create_task(components.poller.run())
    return components, poller_task


async def stop_worker(
    components: WorkerComponents, poller_task: asyncio.Task[None]
) -> None:
    """Encerramento gracioso: scheduler, poller e clientes de inferência."""
    components.scheduler.shutdown(wait=False)
    components.poller.stop()
    if not poller_task.done():
        poller_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await poller_task
    # Fecha o cache LRU da fábrica (RN-033 — sem vazamento de fd) e o
    # cliente de ambiente.
    await components.model_factory.aclose()
    await components.inference_client.aclose()


async def main(settings: Settings | None = None) -> None:
    """Inicializa o banco, faz o boot do worker e mantém poller+scheduler vivos."""
    settings = settings or get_settings()
    configure_logging(settings.log_level)
    pool = DatabasePool(settings.database_url)
    await pool.init()
    try:
        components, poller_task = await run_worker(settings, pool)
        try:
            await poller_task
        finally:
            await stop_worker(components, poller_task)
    finally:
        await pool.close()
        logger.info("worker.stopped")


if __name__ == "__main__":
    asyncio.run(main())
