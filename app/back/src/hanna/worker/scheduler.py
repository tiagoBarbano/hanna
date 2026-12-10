"""Agendador APScheduler do worker (plano §2.3).

``reconcile_expirations`` roda a cada 30 s e transiciona aprovações
``PENDENTE → EXPIRADA`` quando o prazo de 15 min venceu (RN-003), gravando a
falha no histórico de atividades (RN-004). Falha do worker atrasaria as
expirações — mitigado por reconciliação no boot (``bootstrap.py``) e
verificação preguiçosa na borda de uso (``ApprovalService.validate_use``).
"""

# SDD: RN-003, RN-004, AC-022
# SDD: REQ-017, AC-027 (varredura de agendamentos — agendamentos-tarefas)
# SDD: REQ-042, AC-056 (varredura de propostas aprovadas — chat-que-age)
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from hanna.features.approvals.service import ApprovalService
from hanna.features.backup.runner import BACKUP_JOB, BackupRunner
from hanna.features.chat.proposal_executor import (
    PROPOSAL_SWEEP_INTERVAL_SECONDS,
    ProposalExecutor,
)
from hanna.features.dashboard.digest_runner import DigestRunner
from hanna.features.schedules.service import ScheduleService
from hanna.shared.logging import get_logger

logger = get_logger(__name__)

#: Intervalo de reconciliação fixado pelo plano §2.3.
EXPIRATION_RECONCILE_INTERVAL_SECONDS = 30

#: Nome estável do job agendado.
EXPIRATION_RECONCILE_JOB_ID = "reconcile_expirations"

#: Nome estável do job de varredura de agendamentos (plano §4.4).
SCHEDULES_SWEEP_JOB_ID = "schedules_sweep"

#: Nome estável do job de varredura de propostas do chat (chat-que-age).
PROPOSAL_SWEEP_JOB_ID = "proposal_sweep"

#: Nome estável do job do digest diário (digest-diario-mural).
DIGEST_JOB_ID = "digest_daily"

#: Nome estável do job de backup agendado (backup-restauracao).
BACKUP_JOB_ID = BACKUP_JOB


async def reconcile_expirations(approval_service: ApprovalService) -> int:
    """Passada de reconciliação: expira pendências vencidas (RN-003/004).

    Returns:
        Quantidade de solicitações expiradas nesta passagem.
    """
    expired = await approval_service.expire_pending()
    return len(expired)


async def run_schedules_sweep(schedule_service: ScheduleService) -> int:
    """Passada da varredura de agendamentos devidos (plano §4.4).

    Returns:
        Quantidade de execuções enfileiradas nesta passagem.
    """
    result = await schedule_service.sweep()
    return result.runs_enqueued


async def run_proposal_sweep(executor: ProposalExecutor) -> int:
    """Passada da varredura de propostas aprovadas (chat-que-age — V-02).

    Returns:
        Quantidade de propostas processadas nesta passagem.
    """
    return await executor.sweep()


async def run_digest_daily(runner: DigestRunner) -> None:
    """Regenera o digest do dia (digest-diario-mural — QO-002).

    Idempotente por data (upsert em ``daily_digests``); falha de
    inferência vira registro ``FALHOU`` e a próxima hora tenta de novo
    (REQ-052).
    """
    await runner.run()


async def run_backup_daily(runner: BackupRunner) -> None:
    """Executa o backup agendado (backup-restauracao — REQ-054).

    Falha da rotina vira registro ``FALHOU`` com notificação in-app e a
    próxima execução no intervalo configurado tenta de novo (REQ-058).
    """
    await runner.run()


def build_scheduler(
    approval_service: ApprovalService,
    *,
    schedule_service: ScheduleService | None = None,
    sweep_interval_seconds: float = 30.0,
    proposal_executor: ProposalExecutor | None = None,
    digest_runner: DigestRunner | None = None,
    digest_interval_seconds: float = 3600.0,
    backup_runner: BackupRunner | None = None,
    backup_interval_seconds: float = 21600.0,
) -> AsyncIOScheduler:
    """Cria o scheduler com reconciliação (30 s), varredura de agendamentos
    (``HANNA_SCHEDULES_ENABLED``), varredura de propostas do chat
    (``chat-que-age``) e, opcionalmente, o digest diário
    (``digest-diario-mural`` — QO-002).

    Os jobs usam ``misfire_grace_time=None``: são varreduras
    idempotentes que devem executar sempre que o gatilho dispara. O default
    do APScheduler (1 s) descarta ciclos inteiros em hosts com deriva de
    relógio (observado em validação: ~2,2 s de atraso por ciclo fazia o
    sweep de propostas pular a execução de propostas aprovadas).
    """
    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        reconcile_expirations,
        "interval",
        seconds=EXPIRATION_RECONCILE_INTERVAL_SECONDS,
        id=EXPIRATION_RECONCILE_JOB_ID,
        kwargs={"approval_service": approval_service},
        replace_existing=True,
        max_instances=1,
        coalesce=True,
        misfire_grace_time=None,
    )
    if schedule_service is not None:
        scheduler.add_job(
            run_schedules_sweep,
            "interval",
            seconds=sweep_interval_seconds,
            id=SCHEDULES_SWEEP_JOB_ID,
            kwargs={"schedule_service": schedule_service},
            replace_existing=True,
            max_instances=1,
            coalesce=True,
            misfire_grace_time=None,
        )
    if proposal_executor is not None:
        scheduler.add_job(
            run_proposal_sweep,
            "interval",
            seconds=PROPOSAL_SWEEP_INTERVAL_SECONDS,
            id=PROPOSAL_SWEEP_JOB_ID,
            kwargs={"executor": proposal_executor},
            replace_existing=True,
            max_instances=1,
            coalesce=True,
            misfire_grace_time=None,
        )
    if digest_runner is not None:
        scheduler.add_job(
            run_digest_daily,
            "interval",
            seconds=digest_interval_seconds,
            id=DIGEST_JOB_ID,
            kwargs={"runner": digest_runner},
            replace_existing=True,
            max_instances=1,
            coalesce=True,
            misfire_grace_time=None,
        )
    if backup_runner is not None:
        scheduler.add_job(
            run_backup_daily,
            "interval",
            seconds=backup_interval_seconds,
            id=BACKUP_JOB_ID,
            kwargs={"runner": backup_runner},
            replace_existing=True,
            max_instances=1,
            coalesce=True,
            misfire_grace_time=None,
        )
    return scheduler
