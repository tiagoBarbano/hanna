"""Testes de integração do digest diário (``digest-diario-mural``).

Cobrem repositório (fatos do dia, upsert por data, leitura), contrato
aditivo do dashboard (AC-065), degradação graciosa (RNF-011) e o guard
RN-012 dedicado ao runner (V-06 da validação do plano).

SDD: REQ-049, REQ-050, REQ-051, REQ-053, RNF-011, AC-064, AC-065, AC-066
"""

from collections.abc import AsyncIterator
from datetime import date, datetime
from pathlib import Path
from uuid import UUID

import httpx
import pytest

from hanna.features.dashboard.digest_repository import DigestRepository
from hanna.features.dashboard.repository import DashboardRepository
from hanna.features.dashboard.service import DashboardService
from hanna.shared.db import DatabasePool
from hanna.shared.security import hash_password
from tests.conftest import TEST_PASSWORD

SRC_DASHBOARD = (
    Path(__file__).resolve().parents[2] / "src" / "hanna" / "features" / "dashboard"
)


@pytest.fixture(autouse=True)
async def _clean_digest(pool: DatabasePool) -> AsyncIterator[None]:
    """Remove os seeds deste arquivo para não poluir outras suítes.

    O banco de integração não é truncado entre testes (mesmo padrão de
    limpeza usada em ``test_chat_consult_flow.py``).
    """
    yield
    async with pool.connection() as conn:
        await conn.execute(
            "DELETE FROM schedule_runs WHERE schedule_id IN "
            "(SELECT id FROM schedules WHERE title = 'Backup digest')"
        )
        await conn.execute("DELETE FROM schedules WHERE title = 'Backup digest'")
        await conn.execute("DELETE FROM tasks WHERE title = 'Tarefa do dia'")
        await conn.execute("DELETE FROM notifications WHERE kind = 'digest_teste'")
        await conn.execute(
            "DELETE FROM approval_requests WHERE operation = 'chat_proposal' "
            "AND payload->>'action_type' = 'consultar_site' AND status = 'APROVADA'"
        )
        await conn.execute("DELETE FROM daily_digests")


async def _seed_user(pool: DatabasePool) -> UUID:
    async with pool.connection() as conn:
        found = await conn.fetchval("SELECT id FROM users LIMIT 1")
        if found is None:
            found = await conn.fetchval(
                "INSERT INTO users (username, password_hash)"
                " VALUES ('seed-digest', $1) RETURNING id",
                hash_password(TEST_PASSWORD),
            )
        return UUID(str(found))


class TestDigestRepository:
    # SDD: REQ-050, REQ-051
    async def test_upsert_roundtrip_and_today_digest(self, pool: DatabasePool) -> None:
        repository = DigestRepository(pool)
        today = datetime.now().astimezone().date()

        assert await repository.today_digest(day=today) is None

        await repository.upsert_digest(
            day=today, status="CONCLUIDA", content="Resumo do dia."
        )
        stored = await repository.today_digest(day=today)
        assert stored is not None
        assert stored.status == "CONCLUIDA"
        assert stored.content == "Resumo do dia."

        # Regeneração horária substitui o registro do dia (idempotente).
        await repository.upsert_digest(
            day=today, status="FALHOU", content=None, error="modelo fora"
        )
        stored = await repository.today_digest(day=today)
        assert stored is not None
        assert stored.status == "FALHOU"
        # Conteúdo nunca exposto em FALHOU (REQ-051).
        assert stored.content is None

    # SDD: REQ-050, REQ-053, V-01
    async def test_today_facts_only_local_metadata(self, pool: DatabasePool) -> None:
        user_id = await _seed_user(pool)
        async with pool.connection() as conn:
            schedule_id = await conn.fetchval(
                "INSERT INTO schedules (user_id, title, cron_expression)"
                " VALUES ($1, 'Backup digest', '* * * * *') RETURNING id",
                user_id,
            )
            await conn.execute(
                "INSERT INTO schedule_runs "
                "(schedule_id, scheduled_at, status, result, finished_at) "
                "VALUES ($1, now() - interval '1 hour', 'CONCLUIDA', "
                "'{\"summary\": \"ok\"}'::jsonb, now() - interval '1 hour')",
                schedule_id,
            )
            await conn.execute(
                "INSERT INTO notifications (kind, message) "
                "VALUES ('digest_teste', 'notificacao do dia')"
            )
            await conn.execute(
                "INSERT INTO tasks (title, priority, due_date) "
                "VALUES ('Tarefa do dia', 'alta', $1)",
                date.today(),
            )
            await conn.execute(
                "INSERT INTO approval_requests "
                "(operation, payload, status, expires_at) "
                "VALUES ('chat_proposal', "
                "'{\"action_type\": \"consultar_site\"}'::jsonb, "
                "'APROVADA', now() + interval '1 hour')"
            )

        facts = await DigestRepository(pool).today_facts(day=date.today())

        assert any("Backup digest: CONCLUIDA" in item for item in facts.schedule_runs)
        assert any("digest_teste" in item for item in facts.notifications)
        assert any("Tarefa do dia" in item for item in facts.tasks)
        # V-01: propostas só com metadados — nunca o payload completo.
        assert any("consultar_site" in item for item in facts.proposals)
        assert not facts.is_empty()

    # SDD: REQ-053
    async def test_today_facts_window_is_per_day(self, pool: DatabasePool) -> None:
        # Data futura sem fatos do dia: seções com janela temporal vazias.
        # ``tasks`` pode não ser vazia por design (prioridade alta aparece
        # em qualquer dia — ver query do repositório).
        facts = await DigestRepository(pool).today_facts(day=date(2999, 1, 1))

        assert facts.schedule_runs == []
        assert facts.activities == []
        assert facts.notifications == []
        assert facts.proposals == []


class TestDashboardDigestContract:
    # SDD: REQ-051, AC-065
    async def test_dashboard_contract_aditive_digest(
        self, client: httpx.AsyncClient, pool: DatabasePool
    ) -> None:
        response = await client.post(
            "/api/v1/auth/login", json={"password": TEST_PASSWORD}
        )
        assert response.status_code == 200

        today = datetime.now().astimezone().date()
        repository = DigestRepository(pool)

        # Sem digest: campo presente e nulo (consumidor antigo inalterado).
        body = (await client.get("/api/v1/dashboard")).json()
        assert "digest" in body
        assert body["digest"] is None

        # Com digest CONCLUIDA: campo preenchido (AC-065).
        await repository.upsert_digest(
            day=today, status="CONCLUIDA", content="Resumo do dia no mural."
        )
        body = (await client.get("/api/v1/dashboard")).json()
        assert body["digest"] is not None
        assert body["digest"]["status"] == "CONCLUIDA"
        assert body["digest"]["content"] == "Resumo do dia no mural."
        assert body["digest"]["generated_at"]

    # SDD: RNF-011, AC-066
    async def test_service_degrades_gracefully_without_digest(
        self, pool: DatabasePool, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        async def boom(self: object, **kwargs: object) -> None:
            raise RuntimeError("digest fora do ar")

        monkeypatch.setattr(DigestRepository, "today_digest", boom, raising=True)
        service = DashboardService(
            DashboardRepository(pool), digests=DigestRepository(pool)
        )
        view = await service.assemble()

        assert view.digest is None
        assert view.greeting  # demais seções intactas


class TestDigestGuardRN012:
    # SDD: RN-012 (V-06: scan AST vigente já cobre; regressão dedicada)
    def test_digest_modules_do_not_create_autonomous_entities(self) -> None:
        """Runner/repositório do digest não criam agendamentos/tarefas/sites."""
        forbidden = ("create_schedule", "create_task", "create_site")
        for path in (
            SRC_DASHBOARD / "digest_runner.py",
            SRC_DASHBOARD / "digest_repository.py",
        ):
            source = path.read_text(encoding="utf-8")
            for token in forbidden:
                assert token not in source, f"{path.name}: {token}"
