"""Poller de jobs do worker (plano §2.2; tabela ``jobs`` da V009).

Loop de despacho: claim transacional com ``FOR UPDATE SKIP LOCKED``
(múltiplos workers nunca disputam o mesmo job), execução pelo handler
registrado para o ``kind`` e transição para ``DONE``/retry/``DEAD``.
"""

# SDD: AC-008, AC-015 (base)
import asyncio
import contextlib
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

from hanna.features.jobs.repository import Job
from hanna.features.jobs.service import JobService
from hanna.shared.logging import get_logger

logger = get_logger(__name__)

#: Handler de job: recebe o payload; levanta exceção em caso de falha.
JobHandler = Callable[[dict[str, Any]], Awaitable[None]]


class Poller:
    """Loop de polling/despacho de jobs."""

    def __init__(
        self,
        job_service: JobService,
        handlers: dict[str, JobHandler],
        *,
        poll_interval_seconds: float = 1.0,
        batch_size: int = 5,
    ) -> None:
        self._jobs = job_service
        self._handlers = handlers
        self._interval = poll_interval_seconds
        self._batch_size = batch_size
        self._stop = asyncio.Event()

    @property
    def handlers(self) -> Mapping[str, JobHandler]:
        """Handlers registrados por ``kind`` (evidência de composição)."""
        return self._handlers

    def stop(self) -> None:
        """Sinaliza parada graciosa do loop."""
        self._stop.set()

    async def run(self) -> None:
        """Loop infinito de polling até ``stop()``."""
        while not self._stop.is_set():
            await self.poll_once()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._stop.wait(), timeout=self._interval)

    async def poll_once(self) -> int:
        """Uma passada de polling.

        Returns:
            Quantidade de jobs despachados nesta passada.
        """
        claimed = await self._jobs.claim(limit=self._batch_size)
        for job in claimed:
            await self._run_job(job)
        return len(claimed)

    async def _run_job(self, job: Job) -> None:
        handler = self._handlers.get(job.kind)
        try:
            if handler is None:
                raise LookupError(f"No handler registered for job kind '{job.kind}'")
            await handler(job.payload)
        except Exception as exc:  # falha de job vira retry/DEAD (JobService)
            logger.error("job_handler_error", job_id=str(job.id), kind=job.kind)
            await self._jobs.handle_failure(job, error=str(exc))
        else:
            await self._jobs.handle_success(job)
