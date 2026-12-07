"""Reconciliações no boot do worker (plano §2.3/§3).

Executa uma passagem de expirações de aprovações e a reconciliação de jobs
órfãos antes de o processo começar a servir — garante prazo confiável
(RN-003) mesmo se o processo anterior morreu.
"""

# SDD: RN-003, RN-004, AC-008, AC-015
from hanna.features.approvals.service import ApprovalService
from hanna.features.jobs.service import JobService
from hanna.shared.logging import get_logger
from hanna.worker.scheduler import reconcile_expirations

logger = get_logger(__name__)


async def bootstrap_worker(
    *,
    approval_service: ApprovalService,
    job_service: JobService,
    orphan_stale_seconds: float,
) -> dict[str, int]:
    """Reconcilia expirações e jobs órfãos no boot.

    Returns:
        Contagens ``{"expired": n, "orphans": m}`` (evidência de boot).
    """
    expired = await reconcile_expirations(approval_service)
    orphans = await job_service.reconcile_orphans(stale_seconds=orphan_stale_seconds)
    logger.info("worker_bootstrap_done", expired=expired, orphans=orphans)
    return {"expired": expired, "orphans": orphans}
