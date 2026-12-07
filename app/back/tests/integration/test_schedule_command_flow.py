"""Testes do caminho ``comando_local`` dormente (plano §9 passo 7).

Estado default-deny (AC-030): a criação recusa ``comando_local`` enquanto
``HANNA_SCHEDULES_COMMANDS_ENABLED=False``; a habilitação real permanece
bloqueada até a resolução de F-01/F-02 (seção 8 do plano).

SDD: REQ-017, RN-013, AC-030
"""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest

from hanna.features.activities.repository import ActivityRepository, AuditLogRepository
from hanna.features.activities.service import ActivityService
from hanna.features.jobs.repository import JobRepository
from hanna.features.jobs.service import JobService
from hanna.features.notifications.repository import NotificationRepository
from hanna.features.notifications.service import NotificationService
from hanna.features.schedules.repository import (
    ScheduleRepository,
    ScheduleRunRepository,
)
from hanna.features.schedules.runner import ScheduleRunRunner
from hanna.features.schedules.service import ScheduleService
from hanna.shared.db import DatabasePool
from tests.conftest import TEST_PASSWORD

_BASE_PAYLOAD = {
    "title": "Comando diário",
    "instructions": "nvidia-smi",
    "cron_expression": "0 9 * * *",
}


async def _login(client: httpx.AsyncClient) -> None:
    response = await client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD})
    assert response.status_code == 200


@pytest.fixture(autouse=True)
async def _clean_schedule_jobs(pool: DatabasePool) -> AsyncIterator[None]:
    """Isolamento entre suítes (R-01): remove jobs ``schedule_run``
    residuais ao final de cada teste."""
    yield
    async with pool.connection() as conn:
        await conn.execute("DELETE FROM jobs WHERE kind = 'schedule_run'")


class TestScheduleCommandFlow:
    """Caminho ``comando_local`` dormente (AC-030, estado default-deny)."""

    # SDD: REQ-017, RN-013, AC-030
    async def test_creation_gate_blocks_command_kind(
        self, client: httpx.AsyncClient
    ) -> None:
        """A criação recusa ``comando_local`` com o gate desligado (409)."""
        await _login(client)
        response = await client.post(
            "/api/v1/schedules",
            json={**_BASE_PAYLOAD, "task_kind": "comando_local"},
        )
        assert response.status_code == 409
        assert response.json()["error"] == "commands_disabled"

    # SDD: REQ-017, RN-013, AC-030
    async def test_command_kind_run_fails_until_f01_f02(
        self, client: httpx.AsyncClient, pool: DatabasePool
    ) -> None:
        """Execução ``comando_local`` (simulada com o gate ligado) falha
        com erro claro até a resolução de F-01/F-02 — sem executar nada."""
        await _login(client)  # garante usuário no banco
        runs_repo = ScheduleRunRepository(pool)
        schedules_repo = ScheduleRepository(pool)
        audit = AuditLogRepository(pool)
        job_service = JobService(pool, JobRepository(pool), audit)
        service = ScheduleService(
            pool,
            schedules_repo,
            runs_repo,
            job_service,
            audit,
            commands_enabled=True,  # simula gate ligado (F-01/F-02 pendentes)
        )
        async with pool.transaction() as conn:
            user_id = await conn.fetchval("SELECT id FROM users LIMIT 1")
            schedule = await schedules_repo.create(
                conn,
                user_id=user_id,
                title="Comando diário",
                instructions="nvidia-smi",
                task_kind="comando_local",
                cron_expression="0 9 * * *",
                timezone="UTC",
                external_provider=None,
                external_config=None,
                next_run_at=datetime.now(UTC) + timedelta(minutes=5),
            )
        scheduled_at = datetime.now(UTC)
        async with pool.transaction() as conn:
            run = await runs_repo.create(
                conn,
                schedule_id=schedule.id,
                scheduled_at=scheduled_at,
            )

        runner = ScheduleRunRunner(
            service,
            runs_repo,
            ActivityService(ActivityRepository(pool)),
            NotificationService(NotificationRepository(pool)),
            inference=_UnreachableInference(),  # type: ignore[arg-type]
        )
        await runner.run(
            {
                "schedule_id": str(schedule.id),
                "scheduled_at": scheduled_at.isoformat(),
            }
        )
        stored = await runs_repo.get(run.id)
        assert stored is not None
        assert stored.status == "FALHOU"
        assert "F-01/F-02" in (stored.error or "")


class _UnreachableInference:
    """InferenceClient que nunca deve ser chamado (comando_local falha antes)."""

    async def complete(self, messages: Any) -> str:  # noqa: ANN401
        msg = "inferência não deveria ser chamada"
        raise AssertionError(msg)
