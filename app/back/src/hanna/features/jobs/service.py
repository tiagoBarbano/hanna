"""Serviço de jobs: enfileiramento transacional, retry e reconciliação.

Estados (plano §4.4): ``PENDING → RUNNING → DONE | FAILED | DEAD`` — retry
com backoff exponencial; ``DEAD`` é a falha terminal, registrada como falha
auditável (plano §3/§4.4).
"""

# SDD: AC-008, AC-015 (base)
from datetime import datetime, timedelta
from typing import Any

import asyncpg

from hanna.features.activities.repository import AuditLogRepository
from hanna.features.jobs.repository import Job, JobRepository
from hanna.shared.db import DatabasePool
from hanna.shared.logging import get_logger
from hanna.shared.time import Clock, utc_now

logger = get_logger(__name__)


class JobService:
    """Orquestra outbox, claim, retry com backoff e reconciliação de órfãos."""

    def __init__(
        self,
        pool: DatabasePool,
        repository: JobRepository,
        audit_repository: AuditLogRepository,
        *,
        default_max_attempts: int = 3,
        retry_base_seconds: float = 5.0,
        clock: Clock | None = None,
    ) -> None:
        self._pool = pool
        self._repository = repository
        self._audit = audit_repository
        self._default_max_attempts = default_max_attempts
        self._retry_base = timedelta(seconds=retry_base_seconds)
        self._clock: Clock = clock or utc_now

    async def enqueue(
        self,
        *,
        kind: str,
        payload: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
        max_attempts: int | None = None,
        run_after: datetime | None = None,
    ) -> Job:
        """Enfileira um job em transação própria (fora de outbox de negócio).

        Para enfileirar atomicamente com um efeito de negócio, use
        ``enqueue_in`` dentro da transação do chamador.
        """
        async with self._pool.transaction() as conn:
            return await self.enqueue_in(
                conn,
                kind=kind,
                payload=payload,
                idempotency_key=idempotency_key,
                max_attempts=max_attempts,
                run_after=run_after,
            )

    async def enqueue_in(
        self,
        conn: asyncpg.Connection,
        *,
        kind: str,
        payload: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
        max_attempts: int | None = None,
        run_after: datetime | None = None,
    ) -> Job:
        """Enfileira DENTRO da transação recebida (outbox transacional)."""
        return await self._repository.enqueue(
            conn,
            kind=kind,
            payload=payload,
            idempotency_key=idempotency_key,
            max_attempts=max_attempts or self._default_max_attempts,
            run_after=run_after,
        )

    async def claim(self, *, limit: int) -> list[Job]:
        """Reivindica jobs prontos (transação + ``FOR UPDATE SKIP LOCKED``)."""
        now = self._clock()
        async with self._pool.transaction() as conn:
            return await self._repository.claim(conn, now=now, limit=limit)

    async def handle_success(self, job: Job) -> None:
        """Marca um job como ``DONE``."""
        await self._repository.mark_done(job.id, now=self._clock())

    async def handle_failure(self, job: Job, *, error: str) -> None:
        """Trata falha: retry com backoff ou transição terminal ``DEAD``."""
        now = self._clock()
        if job.attempts >= job.max_attempts:
            await self._repository.mark_dead(job.id, now=now)
            await self._audit.record(
                actor="worker",
                action="job_dead",
                target=str(job.id),
                payload={"kind": job.kind, "attempts": job.attempts, "error": error},
            )
            logger.error(
                "job_dead", job_id=str(job.id), kind=job.kind, attempts=job.attempts
            )
            return
        backoff = self._retry_base * (2 ** (job.attempts - 1))
        await self._repository.mark_failed(job.id, now=now, run_after=now + backoff)
        logger.warning(
            "job_failed_retry",
            job_id=str(job.id),
            kind=job.kind,
            attempts=job.attempts,
            retry_in_seconds=backoff.total_seconds(),
        )

    async def reconcile_orphans(self, *, stale_seconds: float) -> int:
        """Reconcilia jobs ``RUNNING`` órfãos no boot do worker.

        Returns:
            Quantidade de jobs devolvidos a ``PENDING``.
        """
        now = self._clock()
        stale_before = now - timedelta(seconds=stale_seconds)
        async with self._pool.transaction() as conn:
            count = await self._repository.reconcile_orphans(
                conn, stale_before=stale_before
            )
        if count:
            logger.info("jobs_orphans_reconciled", count=count)
        return count
