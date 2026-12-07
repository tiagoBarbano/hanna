"""Testes de integração de atividades/auditoria (passo 11).

SDD: REQ-014, RNF-005, AC-015, AC-021
"""

# SDD: REQ-014, RNF-005, AC-015, AC-021
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import FastAPI

from hanna.features.activities.repository import AuditLogRepository
from hanna.features.approvals.service import APPROVAL_ACTIVITY_KIND
from hanna.shared.db import DatabasePool
from hanna.shared.exceptions import ConflictError, NotFoundError
from tests.conftest import TEST_PASSWORD


async def _login(client: httpx.AsyncClient) -> None:
    response = await client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD})
    assert response.status_code == 200


class TestActivityRecordAndCancel:
    """Registro com estado rastreável, histórico e cancelamento (AC-015)."""

    # SDD: REQ-014, AC-015
    async def test_activity_record_and_cancel(
        self, client: httpx.AsyncClient, app: FastAPI
    ) -> None:
        await _login(client)
        service = app.state.activity_service

        # Registro da atividade com estado rastreável e evento inicial.
        record = await service.start(
            "atividade_teste",
            summary="Atividade relevante de teste",
            payload={"origem": "testes"},
        )
        activity_id = record.activity.id

        # Listagem com filtro de estado via API (AC-021).
        listed = await client.get(
            "/api/v1/activities",
            params={"status": "EM_ANDAMENTO", "kind": "atividade_teste"},
        )
        assert listed.status_code == 200
        body = listed.json()
        assert body["total"] >= 1
        assert activity_id in {UUID(item["id"]) for item in body["items"]}

        # Detalhe com histórico: evento inicial ``Criada``.
        detail = await client.get(f"/api/v1/activities/{activity_id}")
        assert detail.status_code == 200
        detail_body = detail.json()
        assert detail_body["status"] == "EM_ANDAMENTO"
        assert detail_body["events"][0]["event_type"] == "Criada"

        # Cancelamento quando aplicável (REQ-014/AC-015).
        cancelled = await service.cancel(activity_id, summary="Cancelada no teste")
        assert cancelled.status == "CANCELADA"

        detail_after = await client.get(f"/api/v1/activities/{activity_id}")
        assert detail_after.status_code == 200
        after_body = detail_after.json()
        assert after_body["status"] == "CANCELADA"
        event_types = [event["event_type"] for event in after_body["events"]]
        assert "Cancelada" in event_types

        # Re-cancelar atividade terminal → conflito (409 no domínio).
        with pytest.raises(ConflictError):
            await service.cancel(activity_id)

        # Atividade inexistente → 404.
        missing = await client.get(f"/api/v1/activities/{uuid4()}")
        assert missing.status_code == 404
        with pytest.raises(NotFoundError):
            await service.cancel(uuid4())


class TestAuditTrailForOperations:
    """Operações relevantes auditáveis e consultáveis (AC-021)."""

    # SDD: RNF-005, AC-021
    async def test_audit_trail_for_operations(
        self, client: httpx.AsyncClient, app: FastAPI, pool: DatabasePool
    ) -> None:
        await _login(client)

        # Operação relevante: solicitação de aprovação criada e aprovada
        # (fluxo completo gera atividade + auditoria).
        request = await app.state.approval_service.create_request(
            operation="comando_local:audit-trail-test",
            payload={"test": True},
        )
        approved = await client.post(
            f"/api/v1/approval-requests/{request.id}/approve", json={"reason": "teste"}
        )
        assert approved.status_code == 200
        assert approved.json()["status"] == "APROVADA"

        # Auditoria: entrada ``approval_aprovada`` registrada em audit_logs.
        audit_repository = AuditLogRepository(pool)
        entries, total = await audit_repository.list_page(action="approval_aprovada")
        assert total >= 1
        entry = entries[0]
        assert entry.target == str(request.id)
        assert entry.payload["operation"] == "comando_local:audit-trail-test"

        # Acompanhamento via API de atividades: a atividade da aprovação
        # tem histórico rastreável (ApprovalRequested → ApprovalApproved).
        activities = await client.get(
            "/api/v1/activities", params={"kind": APPROVAL_ACTIVITY_KIND}
        )
        assert activities.status_code == 200
        matching = [
            item
            for item in activities.json()["items"]
            if item["payload"].get("approval_request_id") == str(request.id)
        ]
        assert len(matching) == 1
        detail = await client.get(f"/api/v1/activities/{matching[0]['id']}")
        assert detail.status_code == 200
        event_types = [event["event_type"] for event in detail.json()["events"]]
        assert "ApprovalRequested" in event_types
        assert "ApprovalApproved" in event_types
        assert detail.json()["status"] == "CONCLUIDA"
