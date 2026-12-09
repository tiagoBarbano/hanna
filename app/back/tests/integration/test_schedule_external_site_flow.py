"""Testes de integração do fluxo agendamento + sites permitidos (passo 7).

Cobre:
- validação de ``site_id`` na criação/edição via API (422
  ``invalid_external_config`` quando ausente/inválido/não cadastrado —
  plano §4.4);
- fluxo de execução ponta a ponta pelo gateway real no caminho da
  allowlist (transporte mockado + seam de DNS — nunca rede real):
  divulgação antes/depois sem corpo (RN-017) e ``external_used=True``;
- bloqueios na execução: site desativado (``site_disabled``) e site
  removido (``site_not_found`` — RN-019, sem FK: o agendamento permanece
  mas a execução falha sem egress — P3).

SDD: REQ-025, REQ-026, REQ-027, RN-016, RN-017, RN-019, RNF-005,
     AC-035, AC-037, AC-038, AC-039
"""

import ipaddress
import json
from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest

from hanna.features.activities.repository import (
    ActivityRepository,
    AuditLogRepository,
)
from hanna.features.activities.service import ActivityService
from hanna.features.external_sites.repository import (
    ExternalSiteRepository,
    RepositorySiteResolver,
)
from hanna.features.external_sites.service import ExternalSiteService
from hanna.features.jobs.repository import JobRepository
from hanna.features.jobs.service import JobService
from hanna.features.notifications.repository import NotificationRepository
from hanna.features.notifications.service import NotificationService
from hanna.features.schedules.repository import (
    ScheduleRepository,
    ScheduleRun,
    ScheduleRunRepository,
)
from hanna.features.schedules.runner import ScheduleRunRunner
from hanna.features.schedules.service import ScheduleService
from hanna.integrations.external import (
    AUDIT_ACTION_EXTERNAL_BLOCKED,
    AUDIT_ACTION_EXTERNAL_USED,
    BLOCK_REASON_SITE_DISABLED,
    BLOCK_REASON_SITE_NOT_FOUND,
    ExternalDataGateway,
    ExternalDataPolicy,
    ExternalFetchLimits,
)
from hanna.integrations.providers.coingecko import coingecko_provider
from hanna.shared.db import DatabasePool
from hanna.shared.security import hash_password
from tests.conftest import TEST_PASSWORD
from tests.fixtures.fakes import FakeHostResolver

BASE_CRON = "0 * * * *"
MARKER_TITLE = "Fluxo site-teste"
# Literal IP global: resolução determinística local (glibc resolve
# literais numericamente, sem consulta DNS) — RNF-005 sem rede real.
SITE_URL = "https://93.184.216.34/data"
PUBLIC_IP = ipaddress.ip_address("93.184.216.34")


def _recent_occurrence(hours: int = 1) -> datetime:
    """Ocorrência passada alinhada ao tick do cron horário de teste."""
    now = datetime.now(UTC)
    tick = now.replace(minute=0, second=0, microsecond=0)
    return tick - timedelta(hours=hours)


async def _login(client: httpx.AsyncClient) -> None:
    response = await client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD})
    assert response.status_code == 200


class _StubInference:
    """InferenceClient fake: inferência local determinística."""

    def __init__(self) -> None:
        self.calls: list[list[dict[str, str]]] = []

    async def complete(self, messages: list[dict[str, str]]) -> str:
        self.calls.append(messages)
        return "resumo local gerado"


def _components(
    pool: DatabasePool,
) -> tuple[ScheduleService, ScheduleRunRepository, ExternalSiteRepository]:
    audit = AuditLogRepository(pool)
    jobs = JobService(pool, JobRepository(pool), audit, retry_base_seconds=0.0)
    runs = ScheduleRunRepository(pool)
    sites = ExternalSiteRepository(pool)
    service = ScheduleService(
        pool, ScheduleRepository(pool), runs, jobs, audit, sites=sites
    )
    return service, runs, sites


async def _user_id(pool: DatabasePool) -> UUID:
    async with pool.connection() as conn:
        user_id = await conn.fetchval("SELECT id FROM users LIMIT 1")
        if user_id is None:
            user_id = await conn.fetchval(
                "INSERT INTO users (username, password_hash)"
                " VALUES ('seed-test-user', $1) RETURNING id",
                hash_password(TEST_PASSWORD),
            )
    return UUID(str(user_id))


async def _create_site(pool: DatabasePool, *, url: str = SITE_URL) -> UUID:
    """Cadastra site permitido via serviço real (DNS determinístico)."""
    resolver = FakeHostResolver(default=[PUBLIC_IP])
    service = ExternalSiteService(
        pool, ExternalSiteRepository(pool), host_resolver=resolver
    )
    site = await service.create(user_id=await _user_id(pool), name="Preços", url=url)
    return site.id


async def _insert_schedule(
    pool: DatabasePool,
    *,
    next_run_at: datetime,
    site_id: UUID | None = None,
) -> UUID:
    external_config = {"site_id": str(site_id)} if site_id is not None else {}
    external_provider = "site" if site_id is not None else None
    async with pool.transaction() as conn:
        user_id = await _user_id(pool)
        row = await conn.fetchrow(
            "INSERT INTO schedules (user_id, title, instructions, task_kind,"
            " cron_expression, timezone, external_provider, external_config,"
            " status, next_run_at)"
            " VALUES ($1, $2, 'instruções', 'analise_local', $3, 'UTC', $4, $5,"
            " 'ATIVO', $6) RETURNING id",
            user_id,
            MARKER_TITLE,
            BASE_CRON,
            external_provider,
            external_config,
            next_run_at,
        )
    return UUID(str(row["id"]))


@pytest.fixture(autouse=True)
async def _clean_flow(pool: DatabasePool) -> AsyncIterator[None]:
    """Isolamento entre suítes (R-01): remove jobs ``schedule_run``
    residuais, agendamentos desta suíte (marcador de título) e sites
    permitidos ao final de cada teste."""
    yield
    async with pool.connection() as conn:
        await conn.execute("DELETE FROM jobs WHERE kind = 'schedule_run'")
        await conn.execute("DELETE FROM schedules WHERE title = $1", MARKER_TITLE)
        await conn.execute("DELETE FROM external_sites")


def _site_gateway(
    pool: DatabasePool,
    handler: Callable[[httpx.Request], httpx.Response],
    seen: list[httpx.Request],
) -> ExternalDataGateway:
    """Gateway real no caminho da allowlist (transporte + DNS mockados)."""

    def recording(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    return ExternalDataGateway(
        ExternalDataPolicy(enabled=True),
        AuditLogRepository(pool),
        providers={"coingecko": coingecko_provider("https://api.test/v3")},
        site_resolver=RepositorySiteResolver(ExternalSiteRepository(pool)),
        host_resolver=FakeHostResolver(default=[PUBLIC_IP]),
        limits=ExternalFetchLimits(min_request_interval_seconds=0.0),
        transport=httpx.MockTransport(recording),
    )


async def _sweep_and_run(
    pool: DatabasePool, schedule_id: UUID, gateway: ExternalDataGateway
) -> ScheduleRun:
    """Varre, executa uma ocorrência e retorna a execução consolidada."""
    service, runs, _sites = _components(pool)
    runner = ScheduleRunRunner(
        service,
        runs,
        ActivityService(ActivityRepository(pool)),
        NotificationService(NotificationRepository(pool)),
        _StubInference(),  # type: ignore[arg-type]
        gateway=gateway,
    )
    await service.sweep()
    page, total = await runs.list_page(schedule_id=schedule_id)
    assert total == 1
    run = page[0]
    await runner.run(
        {
            "schedule_id": str(schedule_id),
            "scheduled_at": run.scheduled_at.isoformat(),
        }
    )
    stored = await runs.get(run.id)
    assert stored is not None
    return stored


async def _audit_payloads(
    pool: DatabasePool, action: str, *, site_id: UUID | None = None
) -> list[dict[str, Any]]:
    """Payloads de ``audit_logs`` por ação, opcionalmente filtrados por
    ``site_id`` (o banco é compartilhado na sessão — R-01)."""
    query = "SELECT payload FROM audit_logs WHERE action = $1"
    params: list[Any] = [action]
    if site_id is not None:
        query += " AND payload->>'site_id' = $2"
        params.append(str(site_id))
    query += " ORDER BY created_at"
    async with pool.connection() as conn:
        rows = await conn.fetch(query, *params)
    return [dict(row) for row in rows]


class TestSiteIdValidationApi:
    """Validação de ``site_id`` na criação/edição (plano §4.4)."""

    async def _create_site_via_api(self, client: httpx.AsyncClient) -> str:
        await _login(client)
        created = await client.post(
            "/api/v1/external-sites",
            json={"name": "Preços", "url": SITE_URL},
        )
        assert created.status_code == 201
        return str(created.json()["id"])

    # SDD: REQ-025, AC-035
    async def test_create_with_site_from_allowlist_succeeds(
        self, client: httpx.AsyncClient
    ) -> None:
        site_id = await self._create_site_via_api(client)
        created = await client.post(
            "/api/v1/schedules",
            json={
                "title": MARKER_TITLE,
                "instructions": "Resuma os dados.",
                "cron_expression": BASE_CRON,
                "external_provider": "site",
                "external_config": {"site_id": site_id},
            },
        )
        assert created.status_code == 201
        body = created.json()
        assert body["external_provider"] == "site"
        assert body["external_config"]["site_id"] == site_id

    # SDD: REQ-026, AC-039
    async def test_create_without_site_id_rejected(
        self, client: httpx.AsyncClient
    ) -> None:
        await _login(client)
        response = await client.post(
            "/api/v1/schedules",
            json={
                "title": MARKER_TITLE,
                "cron_expression": BASE_CRON,
                "external_provider": "site",
            },
        )
        assert response.status_code == 422
        assert response.json()["error"] == "invalid_external_config"

    # SDD: REQ-026, AC-039
    @pytest.mark.parametrize(
        "site_id",
        ["não-é-uuid", ""],
    )
    async def test_create_with_malformed_site_id_rejected(
        self, client: httpx.AsyncClient, site_id: str
    ) -> None:
        await _login(client)
        response = await client.post(
            "/api/v1/schedules",
            json={
                "title": MARKER_TITLE,
                "cron_expression": BASE_CRON,
                "external_provider": "site",
                "external_config": {"site_id": site_id},
            },
        )
        assert response.status_code == 422
        assert response.json()["error"] == "invalid_external_config"

    # SDD: REQ-026 (RN-018 — só sites da allowlist do usuário)
    async def test_create_with_unlisted_site_rejected(
        self, client: httpx.AsyncClient
    ) -> None:
        await _login(client)
        response = await client.post(
            "/api/v1/schedules",
            json={
                "title": MARKER_TITLE,
                "cron_expression": BASE_CRON,
                "external_provider": "site",
                "external_config": {"site_id": str(uuid4())},
            },
        )
        assert response.status_code == 422
        assert response.json()["error"] == "invalid_external_config"

    # SDD: REQ-026 (edição revalida — troca para provider site)
    async def test_update_switching_to_site_validates(
        self, client: httpx.AsyncClient
    ) -> None:
        await _login(client)
        site_id = await self._create_site_via_api(client)
        created = await client.post(
            "/api/v1/schedules",
            json={"title": MARKER_TITLE, "cron_expression": BASE_CRON},
        )
        schedule_id = created.json()["id"]

        # Troca para ``site`` sem site_id → 422.
        invalid = await client.patch(
            f"/api/v1/schedules/{schedule_id}",
            json={"external_provider": "site"},
        )
        assert invalid.status_code == 422
        assert invalid.json()["error"] == "invalid_external_config"

        # Com site_id válido da allowlist → 200.
        valid = await client.patch(
            f"/api/v1/schedules/{schedule_id}",
            json={
                "external_provider": "site",
                "external_config": {"site_id": site_id},
            },
        )
        assert valid.status_code == 200
        assert valid.json()["external_provider"] == "site"


class TestSiteExecutionFlow:
    """Execução com gateway real no caminho da allowlist (§4.3)."""

    # SDD: REQ-025, REQ-027, AC-037
    async def test_run_fetches_allowed_site_with_disclosure(
        self, pool: DatabasePool
    ) -> None:
        site_id = await _create_site(pool)
        seen: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200, json={"secret": "nao-divulgado"}, request=request
            )

        schedule_id = await _insert_schedule(
            pool, next_run_at=_recent_occurrence(hours=1), site_id=site_id
        )
        stored = await _sweep_and_run(
            pool, schedule_id, _site_gateway(pool, handler, seen)
        )
        assert stored.status == "CONCLUIDA"
        assert stored.result is not None
        assert stored.result["external_used"] is True

        # Um único GET, exatamente na URL do site cadastrado.
        assert len(seen) == 1
        assert str(seen[0].url) == SITE_URL

        # Divulgação ANTES/DEPOIS com site_id+URL, nunca o corpo (RN-017).
        rows = await _audit_payloads(pool, AUDIT_ACTION_EXTERNAL_USED, site_id=site_id)
        assert [row["payload"]["phase"] for row in rows] == ["request", "response"]
        for row in rows:
            payload = row["payload"]
            assert payload["provider"] == "site"
            assert payload["site_id"] == str(site_id)
            assert payload["url"] == SITE_URL
            assert "nao-divulgado" not in json.dumps(payload)

    # SDD: REQ-026 (RN-016), AC-038
    async def test_disabled_site_run_fails_without_egress(
        self, pool: DatabasePool
    ) -> None:
        site_id = await _create_site(pool)
        async with pool.connection() as conn:
            await conn.execute(
                "UPDATE external_sites SET enabled = false WHERE id = $1", site_id
            )
        seen: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={}, request=request)

        schedule_id = await _insert_schedule(
            pool, next_run_at=_recent_occurrence(hours=1), site_id=site_id
        )
        stored = await _sweep_and_run(
            pool, schedule_id, _site_gateway(pool, handler, seen)
        )
        assert stored.status == "FALHOU"  # P3 — falha sem desativar
        assert seen == []  # nenhum egress para site desativado
        rows = await _audit_payloads(
            pool, AUDIT_ACTION_EXTERNAL_BLOCKED, site_id=site_id
        )
        assert any(
            row["payload"].get("reason") == BLOCK_REASON_SITE_DISABLED for row in rows
        )

    # SDD: RN-019 (sem FK — remoção não apaga agendamento), AC-039
    async def test_deleted_site_run_fails_without_egress(
        self, pool: DatabasePool
    ) -> None:
        site_id = await _create_site(pool)
        schedule_id = await _insert_schedule(
            pool, next_run_at=_recent_occurrence(hours=1), site_id=site_id
        )
        # Remoção física do site (Q-T03): o agendamento permanece.
        async with pool.connection() as conn:
            await conn.execute("DELETE FROM external_sites WHERE id = $1", site_id)

        seen: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={}, request=request)

        stored = await _sweep_and_run(
            pool, schedule_id, _site_gateway(pool, handler, seen)
        )
        assert stored.status == "FALHOU"
        assert seen == []
        rows = await _audit_payloads(
            pool, AUDIT_ACTION_EXTERNAL_BLOCKED, site_id=site_id
        )
        assert any(
            row["payload"].get("reason") == BLOCK_REASON_SITE_NOT_FOUND for row in rows
        )
