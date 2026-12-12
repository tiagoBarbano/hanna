"""Testes de composição e ciclo de vida do worker (passos 4–5/8–10 do §7).

Evidencia a superfície testável extraída de ``hanna.worker.__main__``:

- ``compose_worker`` registra os handlers de job (turno do assistente,
  runner de agentes, criação de tarefa) e o job de reconciliação de
  expirações (30 s — RN-003); com ``HANNA_SCHEDULES_ENABLED`` registra
  ainda o handler ``schedule_run`` e a varredura ``schedules_sweep``
  (agendamentos-tarefas — plano §4.4);
- ``run_worker``/``stop_worker`` executam o ciclo de vida completo
  (boot com reconciliações + scheduler + poller) contra o banco real;
- ``Poller`` despacha jobs reais do banco (claim ``FOR UPDATE SKIP
  LOCKED``), tratando sucesso (``DONE``), falha com retry (``FAILED`` →
  ``DEAD``) e kind sem handler.

SDD: AC-008, AC-015 (base), RN-003, RN-004, REQ-002, REQ-007, REQ-011,
REQ-017, AC-027 (agendamentos-tarefas)
SDD: REQ-040, REQ-042, AC-056 (chat-que-age: handler de detecção e
varredura de propostas)
SDD: REQ-067 (integracoes-mcp: handler ``external_tool_call``)
"""

import asyncpg
import pytest

from hanna.config.settings import Settings
from hanna.features.activities.repository import AuditLogRepository
from hanna.features.agents.service import AGENT_RUN_JOB
from hanna.features.chat.consult_runner import CHAT_CONSULT_JOB
from hanna.features.chat.proposals import CHAT_PROPOSAL_DETECT_JOB
from hanna.features.conversations.service import ASSISTANT_TURN_JOB_KIND
from hanna.features.jobs.repository import JobRepository
from hanna.features.jobs.service import JobService
from hanna.features.mcp.runner import EXTERNAL_TOOL_CALL_JOB
from hanna.features.schedules.service import SCHEDULE_RUN_JOB
from hanna.features.tasks.service import TASK_CREATE_JOB
from hanna.shared.db import DatabasePool
from hanna.worker import __main__ as worker_main
from hanna.worker.poller import Poller
from hanna.worker.scheduler import (
    EXPIRATION_RECONCILE_JOB_ID,
    PROPOSAL_SWEEP_JOB_ID,
    SCHEDULES_SWEEP_JOB_ID,
)


async def _fetch_job(pool: DatabasePool, job_id: object) -> asyncpg.Record | None:
    async with pool.connection() as conn:
        return await conn.fetchrow(
            "SELECT status, attempts FROM jobs WHERE id = $1", job_id
        )


@pytest.fixture
def job_service(pool: DatabasePool) -> JobService:
    """JobService com retry sem espera (backoff zero nos testes)."""
    return JobService(
        pool, JobRepository(pool), AuditLogRepository(pool), retry_base_seconds=0.0
    )


class TestWorkerComposition:
    """Composição do processo worker (superfície testável do __main__)."""

    # SDD: REQ-002, REQ-007, REQ-011, AC-008, RN-003
    # SDD: REQ-040, RN-023 (chat-que-age — handler de detecção)
    async def test_compose_registers_all_job_handlers(
        self, settings: Settings, pool: DatabasePool
    ) -> None:
        """Os kinds de job do plano têm handler registrado."""
        components = worker_main.compose_worker(settings, pool)
        assert set(components.poller.handlers) == {
            ASSISTANT_TURN_JOB_KIND,
            AGENT_RUN_JOB,
            TASK_CREATE_JOB,
            CHAT_PROPOSAL_DETECT_JOB,
            # consulta-web-agente — job ``chat_consult`` (REQ-047).
            CHAT_CONSULT_JOB,
            # integracoes-mcp — job ``external_tool_call`` (REQ-067).
            EXTERNAL_TOOL_CALL_JOB,
        }

    # SDD: REQ-042, AC-056 (chat-que-age — varredura de propostas)
    async def test_compose_registers_proposal_sweep(
        self, settings: Settings, pool: DatabasePool
    ) -> None:
        """O scheduler traz a varredura de propostas aprovadas (V-02)."""
        components = worker_main.compose_worker(settings, pool)
        job = components.scheduler.get_job(PROPOSAL_SWEEP_JOB_ID)
        assert job is not None
        assert job.trigger.interval.total_seconds() == 30.0

    # SDD: RN-003, RN-004, AC-022
    async def test_compose_schedules_expiration_reconciliation(
        self, settings: Settings, pool: DatabasePool
    ) -> None:
        """O scheduler traz o job único de reconciliação de expirações."""
        components = worker_main.compose_worker(settings, pool)
        job = components.scheduler.get_job(EXPIRATION_RECONCILE_JOB_ID)
        assert job is not None
        assert job.trigger.interval.total_seconds() == 30.0

    # SDD: REQ-017, AC-027 (agendamentos-tarefas — plano §4.4)
    async def test_compose_registers_schedules_when_enabled(
        self, settings: Settings, pool: DatabasePool
    ) -> None:
        """Com ``HANNA_SCHEDULES_ENABLED``: handler + job de varredura."""
        enabled = settings.model_copy(
            update={
                "schedules_enabled": True,
                "schedules_sweep_interval_seconds": 15.0,
            }
        )
        components = worker_main.compose_worker(enabled, pool)
        assert SCHEDULE_RUN_JOB in components.poller.handlers
        assert components.schedule_service is not None
        job = components.scheduler.get_job(SCHEDULES_SWEEP_JOB_ID)
        assert job is not None
        assert job.trigger.interval.total_seconds() == 15.0

    # SDD: REQ-017 (opt-in: sem a flag, nada de agendamentos no worker)
    async def test_compose_without_schedules_opt_in(
        self, settings: Settings, pool: DatabasePool
    ) -> None:
        """Default: nenhum handler/job de agendamentos é registrado."""
        components = worker_main.compose_worker(settings, pool)
        assert SCHEDULE_RUN_JOB not in components.poller.handlers
        assert components.schedule_service is None
        assert components.scheduler.get_job(SCHEDULES_SWEEP_JOB_ID) is None

    # SDD: REQ-075, RN-033 (o mesmo resolver alimenta turno/detecção/consulta)
    async def test_compose_injects_model_factory_into_runners(
        self, settings: Settings, pool: DatabasePool
    ) -> None:
        """A fábrica é injetada nos três runners (RN-033) e fecha o cache."""
        components = worker_main.compose_worker(settings, pool)
        factory = components.model_factory
        assert isinstance(factory, worker_main.ModelClientFactory)
        assert components.proposal_detector._model_resolver is factory  # noqa: SLF001
        # Encerramento fecha o cache sem vazamento (idempotente).
        await factory.aclose()
        await factory.aclose()


class TestWorkerLifecycle:
    """Ciclo de vida run_worker/stop_worker contra o banco real."""

    # SDD: RN-003, RN-004, AC-008 (boot reconcilia expirações e órfãos)
    async def test_run_worker_starts_and_stops_gracefully(
        self, settings: Settings, pool: DatabasePool
    ) -> None:
        """Boot reconcilia, scheduler/poller sobem e o stop é gracioso."""
        components, poller_task = await worker_main.run_worker(settings, pool)
        try:
            assert components.scheduler.running is True
            assert poller_task.done() is False
        finally:
            await worker_main.stop_worker(components, poller_task)
        assert components.scheduler.running is False
        assert poller_task.cancelled() is True


class TestPollerDispatch:
    """Despacho real de jobs (claim transacional + estados do plano §4.4)."""

    # SDD: AC-008, AC-015 (base)
    async def test_poller_dispatches_and_marks_done(
        self, pool: DatabasePool, job_service: JobService
    ) -> None:
        """Job PENDING é despachado ao handler e marcado DONE."""
        received: list[dict[str, object]] = []

        async def handler(payload: dict[str, object]) -> None:
            received.append(payload)

        poller = Poller(job_service, handlers={"ping": handler})
        job = await job_service.enqueue(kind="ping", payload={"n": 1})

        dispatched = await poller.poll_once()

        assert dispatched == 1
        assert received == [{"n": 1}]
        row = await _fetch_job(pool, job.id)
        assert row is not None
        assert row["status"] == "DONE"
        assert row["attempts"] == 1

    # SDD: AC-008 (retry com backoff e falha terminal auditável)
    async def test_poller_failure_retries_then_dead(
        self, pool: DatabasePool, job_service: JobService
    ) -> None:
        """Falha do handler: FAILED com retry e depois DEAD (terminal)."""
        attempts = 0

        async def failing_handler(payload: dict[str, object]) -> None:
            nonlocal attempts
            attempts += 1
            raise RuntimeError("falha simulada")

        poller = Poller(job_service, handlers={"boom": failing_handler})
        job = await job_service.enqueue(kind="boom", max_attempts=2)

        # 1ª passada: falha → FAILED (retry agendado para já, backoff zero).
        assert await poller.poll_once() == 1
        row = await _fetch_job(pool, job.id)
        assert row is not None
        assert row["status"] == "FAILED"
        assert row["attempts"] == 1

        # 2ª passada: retry esgotado → DEAD.
        assert await poller.poll_once() == 1
        row = await _fetch_job(pool, job.id)
        assert row is not None
        assert row["status"] == "DEAD"
        assert row["attempts"] == 2

    # SDD: AC-008 (kind sem handler não trava o worker)
    async def test_poller_unknown_kind_goes_dead(
        self, pool: DatabasePool, job_service: JobService
    ) -> None:
        """Kind sem handler registrado vira falha (não derruba o loop)."""
        poller = Poller(job_service, handlers={})
        job = await job_service.enqueue(kind="ghost", max_attempts=1)

        assert await poller.poll_once() == 1
        row = await _fetch_job(pool, job.id)
        assert row is not None
        assert row["status"] == "DEAD"
