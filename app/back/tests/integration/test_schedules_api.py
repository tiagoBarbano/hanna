"""Testes de integração da API de agendamentos (plano §7.2 — passos 3/7).

SDD: REQ-016, REQ-017, REQ-019, RN-012, AC-027, AC-031
"""

from datetime import UTC, datetime
from uuid import UUID

import httpx

from tests.conftest import TEST_PASSWORD

_BASE_PAYLOAD = {
    "title": "Resumo da manhã",
    "instructions": "Gere um resumo do dia.",
    "cron_expression": "0 9 * * *",
}


async def _login(client: httpx.AsyncClient) -> None:
    response = await client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD})
    assert response.status_code == 200


class TestSchedulesApi:
    """CRUD da API de agendamentos (AC-027/AC-031)."""

    # SDD: REQ-016, REQ-017, RN-012, AC-027
    async def test_create_requires_session(self, client: httpx.AsyncClient) -> None:
        """401 sem sessão — criação não é pública (RN-012, camada 1)."""
        response = await client.post("/api/v1/schedules", json=_BASE_PAYLOAD)
        assert response.status_code == 401

    # SDD: REQ-016, AC-027
    async def test_create_list_and_detail(self, client: httpx.AsyncClient) -> None:
        await _login(client)
        created = await client.post("/api/v1/schedules", json=_BASE_PAYLOAD)
        assert created.status_code == 201
        body = created.json()
        schedule_id = UUID(body["id"])
        assert body["status"] == "ATIVO"
        assert body["task_kind"] == "analise_local"
        assert body["external_provider"] is None
        next_run = datetime.fromisoformat(body["next_run_at"])
        assert next_run.tzinfo is not None
        assert next_run > datetime.now(UTC)

        listed = await client.get("/api/v1/schedules")
        assert listed.status_code == 200
        assert schedule_id in {UUID(item["id"]) for item in listed.json()["items"]}
        assert listed.json()["total"] >= 1

        detail = await client.get(f"/api/v1/schedules/{schedule_id}")
        assert detail.status_code == 200
        assert detail.json()["next_run_at"] == body["next_run_at"]

    # SDD: REQ-016, AC-027
    async def test_create_validates_cron_and_timezone(
        self, client: httpx.AsyncClient
    ) -> None:
        await _login(client)
        bad_cron = await client.post(
            "/api/v1/schedules", json={**_BASE_PAYLOAD, "cron_expression": "todo dia"}
        )
        assert bad_cron.status_code == 422
        bad_tz = await client.post(
            "/api/v1/schedules", json={**_BASE_PAYLOAD, "timezone": "Marte/Olimpo"}
        )
        assert bad_tz.status_code == 422
        too_fast = await client.post(
            "/api/v1/schedules",
            json={**_BASE_PAYLOAD, "cron_expression": "* * * * * *"},
        )
        assert too_fast.status_code == 422

    # SDD: REQ-016 (premissa P5/V-01)
    async def test_update_recalculates_next_run(
        self, client: httpx.AsyncClient
    ) -> None:
        await _login(client)
        created = await client.post("/api/v1/schedules", json=_BASE_PAYLOAD)
        schedule_id = created.json()["id"]
        updated = await client.patch(
            f"/api/v1/schedules/{schedule_id}",
            json={"title": "Resumo da noite", "cron_expression": "30 18 * * *"},
        )
        assert updated.status_code == 200
        body = updated.json()
        assert body["title"] == "Resumo da noite"
        assert body["next_run_at"] != created.json()["next_run_at"]
        assert body["status"] == "ATIVO"  # edição não altera status

    # SDD: REQ-016
    async def test_not_found(self, client: httpx.AsyncClient) -> None:
        await _login(client)
        missing = UUID("00000000-0000-0000-0000-000000000001")
        assert (await client.get(f"/api/v1/schedules/{missing}")).status_code == 404
        patched = await client.patch(
            f"/api/v1/schedules/{missing}", json={"title": "x"}
        )
        assert patched.status_code == 404

    # SDD: REQ-019, AC-031
    async def test_pause_and_cancel_flow(self, client: httpx.AsyncClient) -> None:
        await _login(client)
        created = await client.post("/api/v1/schedules", json=_BASE_PAYLOAD)
        schedule_id = created.json()["id"]

        paused = await client.post(f"/api/v1/schedules/{schedule_id}/pause")
        assert paused.status_code == 200
        assert paused.json()["status"] == "PAUSADO"

        # PAUSADO não pode pausar de novo (409).
        again = await client.post(f"/api/v1/schedules/{schedule_id}/pause")
        assert again.status_code == 409

        # Edição permitida em PAUSADO (V-01).
        edited = await client.patch(
            f"/api/v1/schedules/{schedule_id}", json={"title": "Ajustado"}
        )
        assert edited.status_code == 200

        cancelled = await client.post(f"/api/v1/schedules/{schedule_id}/cancel")
        assert cancelled.status_code == 200
        assert cancelled.json()["status"] == "CANCELADO"

        # CANCELADO é terminal: edição e novas transições falham (409).
        assert (
            await client.patch(f"/api/v1/schedules/{schedule_id}", json={"title": "x"})
        ).status_code == 409
        assert (
            await client.post(f"/api/v1/schedules/{schedule_id}/cancel")
        ).status_code == 409

    # SDD: REQ-018, AC-028/AC-029
    async def test_external_provider_is_opt_in(self, client: httpx.AsyncClient) -> None:
        await _login(client)
        without = await client.post("/api/v1/schedules", json=_BASE_PAYLOAD)
        assert without.json()["external_provider"] is None

        with_provider = await client.post(
            "/api/v1/schedules",
            json={
                **_BASE_PAYLOAD,
                "title": "Cotação",
                "external_provider": "coingecko",
                "external_config": {"coin_ids": ["bitcoin"]},
            },
        )
        assert with_provider.status_code == 201
        assert with_provider.json()["external_provider"] == "coingecko"

        # Limpeza explícita do acesso externo (``null`` explícito).
        cleared = await client.patch(
            f"/api/v1/schedules/{with_provider.json()['id']}",
            json={"external_provider": None},
        )
        assert cleared.status_code == 200
        assert cleared.json()["external_provider"] is None

    # SDD: REQ-016
    async def test_list_filter_by_status(self, client: httpx.AsyncClient) -> None:
        await _login(client)
        created = await client.post("/api/v1/schedules", json=_BASE_PAYLOAD)
        schedule_id = created.json()["id"]
        await client.post(f"/api/v1/schedules/{schedule_id}/pause")
        active = await client.get("/api/v1/schedules", params={"status": "ATIVO"})
        paused = await client.get("/api/v1/schedules", params={"status": "PAUSADO"})
        assert all(item["status"] == "ATIVO" for item in active.json()["items"])
        assert UUID(schedule_id) in {
            UUID(item["id"]) for item in paused.json()["items"]
        }
