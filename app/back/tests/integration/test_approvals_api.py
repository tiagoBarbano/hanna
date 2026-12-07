"""Testes de integração do ciclo de vida de aprovações via API (passo 4).

SDD: AC-010, AC-011, AC-022, REQ-010, RN-002, RN-003, RN-004
"""

from uuid import UUID, uuid4

import asyncpg
import httpx
from fastapi import FastAPI

from hanna.shared.db import DatabasePool
from hanna.worker.scheduler import reconcile_expirations
from tests.conftest import TEST_PASSWORD


async def _login(client: httpx.AsyncClient) -> None:
    response = await client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD})
    assert response.status_code == 200


async def _fetchrow(
    pool: DatabasePool, query: str, *args: object
) -> asyncpg.Record | None:
    async with pool.connection() as conn:
        return await conn.fetchrow(query, *args)


async def _create_request(app: FastAPI, operation: str) -> UUID:
    """Cria uma solicitação pelo serviço (a criação é programática — plano §4.4)."""
    request = await app.state.approval_service.create_request(operation=operation)
    return request.id


class TestApprovalRequestsApi:
    """Listagem, consulta, aprovação e negação via API."""

    # SDD: AC-010, RN-002
    async def test_approve_flow(
        self, client: httpx.AsyncClient, app: FastAPI, pool: DatabasePool
    ) -> None:
        await _login(client)
        request_id = await _create_request(app, "cleanup /tmp")

        listed = await client.get("/api/v1/approval-requests", params={"limit": 200})
        assert listed.status_code == 200
        assert any(item["id"] == str(request_id) for item in listed.json()["items"])

        fetched = await client.get(f"/api/v1/approval-requests/{request_id}")
        assert fetched.status_code == 200
        assert fetched.json()["status"] == "PENDENTE"
        assert fetched.json()["operation"] == "cleanup /tmp"

        approved = await client.post(f"/api/v1/approval-requests/{request_id}/approve")
        assert approved.status_code == 200
        assert approved.json()["status"] == "APROVADA"

        # Banco reflete o estado (evidência de persistência).
        row = await _fetchrow(
            pool,
            "SELECT status, decided_at FROM approval_requests WHERE id = $1",
            request_id,
        )
        assert row is not None and row["status"] == "APROVADA"
        assert row["decided_at"] is not None

    # SDD: RN-002 (INC-02: negação como decisão)
    async def test_deny_flow(self, client: httpx.AsyncClient, app: FastAPI) -> None:
        await _login(client)
        request_id = await _create_request(app, "send_email")
        denied = await client.post(
            f"/api/v1/approval-requests/{request_id}/deny",
            json={"reason": "não agora"},
        )
        assert denied.status_code == 200
        assert denied.json()["status"] == "REJEITADA"

    # SDD: RN-003 (aprovação não reutilizável — decidir duas vezes é conflito)
    async def test_redecide_returns_409(
        self, client: httpx.AsyncClient, app: FastAPI
    ) -> None:
        await _login(client)
        request_id = await _create_request(app, "op")
        first = await client.post(f"/api/v1/approval-requests/{request_id}/approve")
        assert first.status_code == 200
        second = await client.post(f"/api/v1/approval-requests/{request_id}/deny")
        assert second.status_code == 409

    async def test_unknown_request_returns_404(self, client: httpx.AsyncClient) -> None:
        await _login(client)
        response = await client.get(f"/api/v1/approval-requests/{uuid4()}")
        assert response.status_code == 404


class TestApprovalExpirationIntegration:
    """Reconciliação de expiração sobre o banco real (RN-003/004, AC-022)."""

    # SDD: AC-022, RN-003, RN-004
    async def test_expire_pending_transitions_and_records_failure(
        self, app: FastAPI, pool: DatabasePool
    ) -> None:
        request_id = await _create_request(app, "expiring op")
        # Envelhece a pendência (o prazo real é de 15 min — RN-003).
        async with pool.connection() as conn:
            await conn.execute(
                "UPDATE approval_requests SET expires_at = now() - interval '1 second' "
                "WHERE id = $1",
                request_id,
            )

        expired = await reconcile_expirations(app.state.approval_service)
        assert expired >= 1

        row = await _fetchrow(
            pool, "SELECT status FROM approval_requests WHERE id = $1", request_id
        )
        assert row is not None and row["status"] == "EXPIRADA"

        # RN-004: falha registrada no histórico de atividades.
        activity = await _fetchrow(
            pool,
            "SELECT a.status FROM activities a "
            "JOIN activity_events e ON e.activity_id = a.id "
            "WHERE a.kind = 'aprovacao' AND a.payload->>'approval_request_id' = $1 "
            "AND e.event_type = 'ApprovalExpired'",
            str(request_id),
        )
        assert activity is not None and activity["status"] == "FALHOU"

        audit = await _fetchrow(
            pool,
            "SELECT 1 FROM audit_logs "
            "WHERE action = 'approval_expired' AND target = $1",
            str(request_id),
        )
        assert audit is not None
