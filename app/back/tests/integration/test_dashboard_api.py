"""Testes de integração do dashboard e do controle de dados externos (passo 12).

SDD: REQ-013, RNF-004, RN-009, AC-014, AC-020, AC-026
"""

# SDD: REQ-013, RNF-004, RN-009, AC-014, AC-020, AC-026
import ast
import inspect
from datetime import date, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

import httpx
import pytest
from fastapi import FastAPI

from hanna.features.dashboard.repository import DashboardRepository
from hanna.features.dashboard.service import DashboardService
from hanna.integrations.external import (
    EXTERNAL_USED_EVENT,
    ExternalDataGateway,
    ExternalDataPolicy,
    ExternalTransmissionBlockedError,
)
from hanna.shared.db import DatabasePool
from tests.conftest import TEST_PASSWORD


async def _login(client: httpx.AsyncClient) -> None:
    response = await client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD})
    assert response.status_code == 200


class TestDashboardFiveElements:
    """Dashboard agrega os cinco elementos do REQ-013 (AC-014)."""

    # SDD: REQ-013, AC-014
    async def test_dashboard_five_elements(
        self, client: httpx.AsyncClient, app: FastAPI
    ) -> None:
        await _login(client)

        # 1) Atividade em andamento.
        activity = await app.state.activity_service.start(
            "dashboard_teste", summary="Atividade em andamento do dashboard"
        )

        # 2) Tarefa prioritária (alta).
        task = await client.post(
            "/api/v1/tasks",
            json={
                "title": "Tarefa prioritária do dashboard",
                "priority": "alta",
                "due_date": (date.today() + timedelta(days=30)).isoformat(),
            },
        )
        assert task.status_code == 201
        task_id = UUID(task.json()["id"])

        # 3) Notificação in-app pendente.
        notification = await app.state.notification_service.notify(
            kind="dashboard_teste", message="Notificação pendente do dashboard"
        )

        # 4) Agente com execução ativa (QUEUED — sem worker na suíte).
        agent = await client.post("/api/v1/agents", json={"name": "Agente Dashboard"})
        assert agent.status_code == 201
        agent_id = UUID(agent.json()["id"])
        run = await client.post(
            f"/api/v1/agents/{agent_id}/runs", json={"input": {"input": "oi"}}
        )
        assert run.status_code == 201
        run_id = UUID(run.json()["id"])
        assert run.json()["status"] == "QUEUED"

        # Dashboard: cinco elementos presentes (AC-014).
        response = await client.get("/api/v1/dashboard")
        assert response.status_code == 200
        body = response.json()

        # Elemento 1: saudação contextual (com nome do usuário single-user).
        assert body["greeting"]
        assert "owner" in body["greeting"]

        # Elemento 2: atividades em andamento.
        assert activity.activity.id in {
            UUID(item["id"]) for item in body["activities_in_progress"]
        }

        # Elemento 3: tarefas prioritárias.
        assert task_id in {UUID(item["id"]) for item in body["priority_tasks"]}

        # Elemento 4: notificações pendentes.
        assert notification.id in {UUID(item["id"]) for item in body["notifications"]}

        # Elemento 5: agentes ativos.
        active = {UUID(item["id"]) for item in body["active_agents"]}
        assert agent_id in active
        agent_entry = next(
            item for item in body["active_agents"] if item["id"] == str(agent_id)
        )
        assert agent_entry["run_id"] == str(run_id)
        assert agent_entry["run_status"] == "QUEUED"

        # Contrato estrutural: exatamente as cinco chaves do REQ-013.
        assert set(body) == {
            "greeting",
            "activities_in_progress",
            "priority_tasks",
            "notifications",
            "active_agents",
        }

    # SDD: REQ-013, AC-014
    async def test_dashboard_service_uses_repository(self, pool: DatabasePool) -> None:
        """O serviço agrega via ``DashboardRepository`` (sem escrita)."""
        repository = DashboardRepository(pool)
        service = DashboardService(repository)
        view = await service.assemble()
        assert isinstance(view.greeting, str) and view.greeting


class TestExternalUsageDisclosure:
    """Divulgação obrigatória de uso de dados externos (RNF-004/AC-020)."""

    # SDD: RNF-004, AC-020
    async def test_external_usage_disclosure(
        self, app: FastAPI, pool: DatabasePool
    ) -> None:
        audit_repository = app.state.audit_repository
        event_bus = app.state.event_bus

        # Gateway com opt-in explícito (política habilitada).
        gateway = ExternalDataGateway(
            ExternalDataPolicy(enabled=True),
            audit_repository,
            event_bus=event_bus,
        )

        # Assinante do evento de divulgação.
        captured: list[dict[str, Any]] = []

        async def on_external_used(event: object) -> None:
            assert isinstance(event, dict)
            captured.append(event)

        event_bus.subscribe(EXTERNAL_USED_EVENT, on_external_used)

        await gateway.transmit(
            destination="servico-exemplo",
            payload={"segredo": "x", "contexto": "y"},
            external=True,
        )

        # Evento ``ExternalDataUsed`` emitido no barramento (AC-020).
        assert captured, "evento ExternalDataUsed não foi emitido"
        assert captured[0]["destination"] == "servico-exemplo"
        assert captured[0]["payload_keys"] == ["contexto", "segredo"]

        # Divulgação auditada em ``audit_logs``.
        entries, total = await audit_repository.list_page(action="ExternalDataUsed")
        assert total >= 1
        entry = next(e for e in entries if e.target == "servico-exemplo")
        assert entry.payload["payload_keys"] == ["contexto", "segredo"]

    # SDD: RNF-004, AC-020; REQ-018 (agendamentos-tarefas, plano §4.3)
    def test_external_module_http_usage_is_confined(self) -> None:
        """Invariantes estruturais do ponto único de divulgação.

        ``transmit`` (envio) continua sem capacidade de rede; a consulta
        somente-leitura (``fetch_json``, plano §4.3) usa HTTP exclusivamente
        nos helpers de fetch, sempre via registro fechado de provedores
        (V-03) — nenhuma outra função do módulo toca a rede.
        """
        source = Path(inspect.getfile(ExternalDataGateway)).read_text(encoding="utf-8")
        tree = ast.parse(source)
        allowed = {"fetch_json", "_fetch_with_limits", "__init__"}
        offenders: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                names = {
                    child.id.lower()
                    for child in ast.walk(node)
                    if isinstance(child, ast.Name)
                }
                if names & {"httpx", "requests"} and node.name not in allowed:
                    offenders.add(node.name)
        assert offenders == set()


class TestNoExternalEgressByDefault:
    """Nenhum envio por padrão — falha antes de enviar (RN-009/AC-026)."""

    # SDD: RN-009, AC-026
    async def test_no_external_egress_by_default(
        self, client: httpx.AsyncClient, app: FastAPI
    ) -> None:
        await _login(client)
        gateway = app.state.external_gateway

        # Configuração padrão: opt-in desligado (RN-009).
        assert app.state.settings.external_enabled is False

        # Qualquer transmissão sem opt-in falha ANTES de enviar (AC-026).
        with pytest.raises(ExternalTransmissionBlockedError):
            await gateway.transmit(
                destination="qualquer-destino",
                payload={"dado": "sensivel"},
                external=True,
            )

        # Nada foi enviado/divulgado: sem entrada ExternalDataUsed.
        entries, total = await app.state.audit_repository.list_page(
            action="ExternalDataUsed"
        )
        assert not any(e.target == "qualquer-destino" for e in entries)

        # O bloqueio em si é auditado (transparência da decisão).
        blocked_entries, _ = await app.state.audit_repository.list_page(
            action="ExternalDataBlocked"
        )
        assert any(e.target == "qualquer-destino" for e in blocked_entries)

        # Mesmo com ``external=True`` declarado, sem opt-in não há envio.
        with pytest.raises(ExternalTransmissionBlockedError):
            await gateway.transmit(
                destination="qualquer-destino",
                payload={"dado": "sensivel"},
                external=True,
            )

    # SDD: RN-009, AC-026
    async def test_policy_default_is_disabled(self) -> None:
        """A política de dados externos nasce desabilitada (RN-009)."""
        policy = ExternalDataPolicy()
        assert policy.enabled is False
