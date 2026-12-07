"""Jobs/outbox e worker (plano passo 5; tabela ``jobs`` da V009).

``JobRepository`` concentra o SQL (claim com ``FOR UPDATE SKIP LOCKED``) e
``JobService`` as regras: enfileiramento transacional (outbox), retry com
backoff e estados ``PENDING → RUNNING → DONE | FAILED | DEAD``.
"""

# SDD: AC-008, AC-015 (base)
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

import asyncpg

from hanna.shared.db import DatabasePool

JobStatus = str  # "PENDING" | "RUNNING" | "DONE" | "FAILED" | "DEAD"

_COLUMNS = (
    "id, kind, payload, status, attempts, max_attempts, idempotency_key, "
    "run_after, created_at, updated_at"
)


@dataclass(frozen=True)
class Job:
    """Entidade de domínio ``Job`` (outbox/fila no banco)."""

    id: UUID
    kind: str
    payload: dict[str, Any]
    status: JobStatus
    attempts: int
    max_attempts: int
    idempotency_key: str | None
    run_after: datetime
    created_at: datetime
    updated_at: datetime | None


class JobRepository:
    """Persistência de jobs com claim concorrente seguro."""

    def __init__(self, pool: DatabasePool) -> None:
        self._pool = pool

    async def enqueue(
        self,
        conn: asyncpg.Connection,
        *,
        kind: str,
        payload: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
        max_attempts: int = 3,
        run_after: datetime | None = None,
    ) -> Job:
        """Enfileira um job DENTRO da transação de negócio (outbox).

        A chamada recebe a conexão da transação do chamador, garantindo
        atomicidade entre o efeito de negócio e o enfileiramento (plano §2.2).
        ``idempotency_key`` deduplica: chaves repetidas não criam novo job.
        """
        params: tuple[Any, ...] = (
            kind,
            payload or {},
            idempotency_key,
            max_attempts,
            run_after,
        )
        conflict = (
            "ON CONFLICT (idempotency_key) WHERE idempotency_key IS NOT NULL DO NOTHING"
        )
        row = await conn.fetchrow(
            "INSERT INTO jobs "
            "(kind, payload, idempotency_key, max_attempts, run_after) "
            "VALUES ($1, $2::jsonb, $3, $4, COALESCE($5, now())) "
            f"{conflict} RETURNING {_COLUMNS}",
            *params,
        )
        if row is None and idempotency_key is not None:
            row = await conn.fetchrow(
                f"SELECT {_COLUMNS} FROM jobs WHERE idempotency_key = $1",
                idempotency_key,
            )
        job = _row_to_job(row)
        if job is None:  # pragma: no cover — INSERT RETURNING sempre retorna
            raise RuntimeError("INSERT em jobs não retornou linha")
        return job

    async def claim(
        self, conn: asyncpg.Connection, *, now: datetime, limit: int
    ) -> list[Job]:
        """Reivindica jobs prontos para execução (chamado em transação).

        ``FOR UPDATE SKIP LOCKED`` garante que workers concorrentes nunca
        recebam o mesmo job (plano §2.2/§5.1).
        """
        rows = await conn.fetch(
            f"SELECT {_COLUMNS} FROM jobs "
            "WHERE status IN ('PENDING', 'FAILED') AND run_after <= $1 "
            "ORDER BY run_after LIMIT $2 "
            "FOR UPDATE SKIP LOCKED",
            now,
            limit,
        )
        claimed: list[Job] = []
        for row in rows:
            job = _row_to_job(row)
            if job is None:  # pragma: no cover — SELECT nunca retorna linha vazia
                continue
            updated = await conn.fetchrow(
                "UPDATE jobs SET status = 'RUNNING', attempts = attempts + 1, "
                "updated_at = $2 WHERE id = $1 "
                f"RETURNING {_COLUMNS}",
                job.id,
                now,
            )
            running = _row_to_job(updated)
            if running is not None:
                claimed.append(running)
        return claimed

    async def mark_done(self, job_id: UUID, *, now: datetime) -> None:
        """Marca o job como concluído."""
        async with self._pool.connection() as conn:
            await conn.execute(
                "UPDATE jobs SET status = 'DONE', updated_at = $2 WHERE id = $1",
                job_id,
                now,
            )

    async def mark_failed(
        self, job_id: UUID, *, now: datetime, run_after: datetime
    ) -> None:
        """Marca falha com nova tentativa agendada (backoff, ``FAILED``)."""
        async with self._pool.connection() as conn:
            await conn.execute(
                "UPDATE jobs SET status = 'FAILED', run_after = $2, updated_at = $3 "
                "WHERE id = $1",
                job_id,
                run_after,
                now,
            )

    async def mark_dead(self, job_id: UUID, *, now: datetime) -> None:
        """Marca falha terminal (``DEAD`` — registrado como falha auditável)."""
        async with self._pool.connection() as conn:
            await conn.execute(
                "UPDATE jobs SET status = 'DEAD', updated_at = $2 WHERE id = $1",
                job_id,
                now,
            )

    async def reconcile_orphans(
        self, conn: asyncpg.Connection, *, stale_before: datetime
    ) -> int:
        """Reconcilia jobs órfãos no boot do worker (plano §3/§5.1).

        Jobs ``RUNNING`` sem atualização há mais que ``stale_before`` (dono
        morreu sem concluir) voltam a ``PENDING`` para reprocessamento.
        """
        result = await conn.execute(
            "UPDATE jobs SET status = 'PENDING', updated_at = $1 "
            "WHERE status = 'RUNNING' AND updated_at IS NOT NULL "
            "AND updated_at < $1",
            stale_before,
        )
        return int(result.split()[-1])


def _row_to_job(row: asyncpg.Record | None) -> Job | None:
    if row is None:
        return None
    return Job(
        id=row["id"],
        kind=row["kind"],
        payload=row["payload"],
        status=row["status"],
        attempts=int(row["attempts"]),
        max_attempts=int(row["max_attempts"]),
        idempotency_key=row["idempotency_key"],
        run_after=row["run_after"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )
