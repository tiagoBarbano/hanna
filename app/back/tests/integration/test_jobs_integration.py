"""Testes de integração de jobs/outbox (passo 5 do plano §7).

SDD: AC-008, AC-015 (base)
"""

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import asyncpg
import pytest
import pytest_asyncio

from hanna.features.activities.repository import AuditLogRepository
from hanna.features.jobs.repository import JobRepository
from hanna.features.jobs.service import JobService
from hanna.shared.db import DatabasePool


@pytest.fixture
def job_service(pool: DatabasePool) -> JobService:
    return JobService(
        pool, JobRepository(pool), AuditLogRepository(pool), retry_base_seconds=0.0
    )


@pytest_asyncio.fixture(autouse=True)
async def isolated_jobs_table(pool: DatabasePool) -> AsyncIterator[None]:
    """Isola a tabela ``jobs`` dos testes deste arquivo.

    O banco é compartilhado na sessão e outros arquivos (ex.: chat) deixam
    jobs ``PENDING`` residuais. Sem esta limpeza, claims com ``limit`` baixo
    podem retornar jobs de outros testes (``ORDER BY run_after``), derrubando
    as asserções por identidade.
    """
    async with pool.connection() as conn:
        await conn.execute("DELETE FROM jobs")
    yield


async def _fetchrow(
    pool: DatabasePool, query: str, *args: object
) -> asyncpg.Record | None:
    async with pool.connection() as conn:
        return await conn.fetchrow(query, *args)


class TestJobOutboxAtomic:
    """Outbox transacional: efeito de negócio + job na mesma transação."""

    # SDD: AC-008 (base do outbox), plano §2.2
    async def test_outbox_commits_together(
        self, pool: DatabasePool, job_service: JobService
    ) -> None:
        async with pool.transaction() as conn:
            await conn.execute(
                "INSERT INTO tools (id, name, description) VALUES ($1, $2, 'outbox')",
                uuid4(),
                f"outbox-tool-{uuid4()}",
            )
            job = await job_service.enqueue_in(
                conn, kind="send_email", payload={"to": "a@b.c"}
            )
            job_id = job.id

        row = await _fetchrow(pool, "SELECT id FROM jobs WHERE id = $1", job_id)
        assert row is not None

    # SDD: AC-008 (atomicidade: rollback remove o efeito e o job)
    async def test_outbox_rolls_back_together(
        self, pool: DatabasePool, job_service: JobService
    ) -> None:
        job_id = uuid4()  # não existe; usamos a chave de idempotência abaixo
        key = f"atomic-{uuid4()}"
        try:
            async with pool.transaction() as conn:
                await conn.execute(
                    "INSERT INTO tools (id, name, description) "
                    "VALUES ($1, $2, 'rollback')",
                    uuid4(),
                    f"rollback-tool-{uuid4()}",
                )
                await job_service.enqueue_in(conn, kind="x", idempotency_key=key)
                raise RuntimeError("boom")
        except RuntimeError:
            pass

        row = await _fetchrow(
            pool, "SELECT 1 FROM jobs WHERE idempotency_key = $1", key
        )
        assert row is None
        del job_id

    # SDD: plano §2.2 (idempotency_key deduplica)
    async def test_idempotency_key_deduplicates(self, job_service: JobService) -> None:
        key = f"dedupe-{uuid4()}"
        first = await job_service.enqueue(kind="x", idempotency_key=key)
        second = await job_service.enqueue(kind="x", idempotency_key=key)
        assert first.id == second.id


class TestJobClaim:
    """Claim concorrente com FOR UPDATE SKIP LOCKED (plano §2.2/§5.1)."""

    async def test_concurrent_claims_do_not_overlap(
        self, pool: DatabasePool, job_service: JobService
    ) -> None:
        for _ in range(4):
            await job_service.enqueue(kind="work")

        async def claim() -> list:
            return await job_service.claim(limit=2)

        first, second = await asyncio.gather(claim(), claim())
        first_ids = {job.id for job in first}
        second_ids = {job.id for job in second}
        assert first_ids & second_ids == set()
        assert len(first_ids | second_ids) == 4
        for job in first + second:
            assert job.status == "RUNNING"
            assert job.attempts == 1

    async def test_claim_skips_future_jobs(self, job_service: JobService) -> None:
        await job_service.enqueue(
            kind="future", run_after=datetime.now(UTC) + timedelta(hours=1)
        )
        claimed = await job_service.claim(limit=10)
        assert all(job.kind != "future" for job in claimed)


class TestJobRetryAndDead:
    """Retry com backoff e transição terminal DEAD (plano §4.4)."""

    async def test_failure_retries_then_dead(
        self, pool: DatabasePool, job_service: JobService
    ) -> None:
        job = await job_service.enqueue(kind="flaky", max_attempts=2)

        # Primeira falha: volta a FAILED com nova tentativa agendada.
        claimed = await job_service.claim(limit=1)
        target = next(j for j in claimed if j.id == job.id)
        await job_service.handle_failure(target, error="erro 1")
        row = await _fetchrow(
            pool, "SELECT status, attempts FROM jobs WHERE id = $1", job.id
        )
        assert row is not None and row["status"] == "FAILED"
        assert row["attempts"] == 1

        # Segunda falha (attempts >= max): terminal DEAD + auditoria.
        claimed = await job_service.claim(limit=1)
        target = next(j for j in claimed if j.id == job.id)
        await job_service.handle_failure(target, error="erro 2")
        row = await _fetchrow(pool, "SELECT status FROM jobs WHERE id = $1", job.id)
        assert row is not None and row["status"] == "DEAD"

        audit = await _fetchrow(
            pool,
            "SELECT 1 FROM audit_logs WHERE action = 'job_dead' AND target = $1",
            str(job.id),
        )
        assert audit is not None

    async def test_success_marks_done(
        self, pool: DatabasePool, job_service: JobService
    ) -> None:
        job = await job_service.enqueue(kind="ok")
        claimed = await job_service.claim(limit=1)
        target = next(j for j in claimed if j.id == job.id)
        await job_service.handle_success(target)
        row = await _fetchrow(pool, "SELECT status FROM jobs WHERE id = $1", job.id)
        assert row is not None and row["status"] == "DONE"


class TestOrphanReconciliation:
    """Reconciliação de jobs órfãos no boot do worker (plano §3/§5.1)."""

    async def test_orphan_running_jobs_return_to_pending(
        self, pool: DatabasePool, job_service: JobService
    ) -> None:
        job = await job_service.enqueue(kind="orphan")
        async with pool.transaction() as conn:
            claimed = await JobRepository(pool).claim(
                conn, now=datetime.now(UTC), limit=1
            )
            assert any(j.id == job.id for j in claimed)
            # Envelhece o update para simular dono morto.
            await conn.execute(
                "UPDATE jobs SET updated_at = now() - interval '1 hour' WHERE id = $1",
                job.id,
            )

        count = await job_service.reconcile_orphans(stale_seconds=300)
        assert count >= 1
        row = await _fetchrow(pool, "SELECT status FROM jobs WHERE id = $1", job.id)
        assert row is not None and row["status"] == "PENDING"
