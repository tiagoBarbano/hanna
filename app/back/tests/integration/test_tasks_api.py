"""Testes de integração de tarefas e projetos mínimos (passo 10).

SDD: REQ-011, REQ-012, AC-012, AC-013
"""

# SDD: REQ-011, REQ-012, AC-012, AC-013
from datetime import date, timedelta
from uuid import UUID

import httpx
from fastapi import FastAPI

from hanna.features.activities.repository import AuditLogRepository
from hanna.features.jobs.repository import JobRepository
from hanna.features.jobs.service import JobService
from hanna.features.tasks.runner import TaskCreateRunner
from hanna.features.tasks.service import TASK_CREATE_JOB
from hanna.shared.db import DatabasePool
from tests.conftest import TEST_PASSWORD


async def _login(client: httpx.AsyncClient) -> None:
    response = await client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD})
    assert response.status_code == 200


def _job_service(pool: DatabasePool) -> JobService:
    return JobService(
        pool,
        JobRepository(pool),
        AuditLogRepository(pool),
        retry_base_seconds=0.0,
    )


class TestTaskManagement:
    """CRUD + histórico + máquina de estados (REQ-011)."""

    # SDD: REQ-011, AC-012
    async def test_task_management(self, client: httpx.AsyncClient) -> None:
        await _login(client)

        project = await client.post("/api/v1/projects", json={"name": "Projeto Alfa"})
        assert project.status_code == 201
        project_id = UUID(project.json()["id"])

        due_date = (date.today() + timedelta(days=30)).isoformat()
        created = await client.post(
            "/api/v1/tasks",
            json={
                "title": "Preparar relatório trimestral",
                "description": "Consolidar métricas do trimestre.",
                "priority": "alta",
                "category": "trabalho",
                "due_date": due_date,
                "project_id": str(project_id),
            },
        )
        assert created.status_code == 201
        task_id = UUID(created.json()["id"])
        body = created.json()
        assert body["status"] == "ABERTA"
        assert body["priority"] == "alta"
        assert body["category"] == "trabalho"
        assert body["due_date"] == due_date
        assert body["project_name"] == "Projeto Alfa"

        listed = await client.get(
            "/api/v1/tasks", params={"project_id": str(project_id)}
        )
        assert listed.status_code == 200
        assert task_id in {UUID(item["id"]) for item in listed.json()["items"]}

        # Histórico inicial: evento ``criada``.
        history = await client.get(f"/api/v1/tasks/{task_id}/history")
        assert history.status_code == 200
        assert history.json()["items"][0]["event_type"] == "criada"

        # Transição de status válida (REQ-011).
        moved = await client.patch(
            f"/api/v1/tasks/{task_id}", json={"status": "EM_ANDAMENTO"}
        )
        assert moved.status_code == 200
        assert moved.json()["status"] == "EM_ANDAMENTO"

        # Transição inválida → conflito (máquina de estados).
        invalid = await client.patch(
            f"/api/v1/tasks/{task_id}", json={"status": "ABERTA"}
        )
        assert invalid.status_code == 409

        # Conclusão + imutabilidade da tarefa final.
        done = await client.patch(
            f"/api/v1/tasks/{task_id}", json={"status": "CONCLUIDA"}
        )
        assert done.status_code == 200
        frozen = await client.patch(
            f"/api/v1/tasks/{task_id}", json={"title": "Outro título"}
        )
        assert frozen.status_code == 409

        # Histórico acumula criação e atualizações (mesma transação).
        history = await client.get(f"/api/v1/tasks/{task_id}/history")
        types = [event["event_type"] for event in history.json()["items"]]
        assert "criada" in types
        assert "atualizada" in types

        # Exclusão (eventos caem em cascata — V006).
        deleted = await client.delete(f"/api/v1/tasks/{task_id}")
        assert deleted.status_code == 204
        gone = await client.get(f"/api/v1/tasks/{task_id}")
        assert gone.status_code == 404

    # SDD: REQ-011 (priorização/prazo/categoria via atualização parcial)
    async def test_task_partial_update(self, client: httpx.AsyncClient) -> None:
        await _login(client)
        created = await client.post(
            "/api/v1/tasks",
            json={"title": "Tarefa parcial", "priority": "baixa"},
        )
        task_id = UUID(created.json()["id"])

        updated = await client.patch(
            f"/api/v1/tasks/{task_id}",
            json={
                "priority": "alta",
                "category": "casa",
                "due_date": (date.today() + timedelta(days=60)).isoformat(),
            },
        )
        assert updated.status_code == 200
        body = updated.json()
        assert body["priority"] == "alta"
        assert body["category"] == "casa"
        assert body["due_date"] == (date.today() + timedelta(days=60)).isoformat()


class TestTaskCreatedViaConversation:
    """Criação de tarefa a partir de conversa (AC-013)."""

    # SDD: REQ-011, AC-013
    async def test_task_created_via_conversation(
        self,
        client: httpx.AsyncClient,
        app: FastAPI,
        pool: DatabasePool,
    ) -> None:
        await _login(client)
        conversation = await client.post(
            "/api/v1/conversations", json={"title": "Criar tarefa"}
        )
        assert conversation.status_code == 201
        conversation_id = UUID(conversation.json()["id"])

        # Interpretação da conversa enfileira a criação (outbox).
        task_service = app.state.task_service
        await task_service.enqueue_create_via_job(
            conversation_id=conversation_id,
            title="Ligar para o contador",
            priority="alta",
            due_date=date.today() + timedelta(days=45),
        )

        # Simula o worker: claim + handler ``task_create``.
        jobs = _job_service(pool)
        runner = TaskCreateRunner(task_service)
        claimed = await jobs.claim(limit=100)
        job = next(j for j in claimed if j.kind == TASK_CREATE_JOB)
        await runner.run(dict(job.payload))
        await jobs.handle_success(job)

        # Tarefa criada e visível pela API.
        listed = await client.get("/api/v1/tasks")
        assert listed.status_code == 200
        titles = {item["title"] for item in listed.json()["items"]}
        assert "Ligar para o contador" in titles

        # Job concluído (sem retry pendente).
        async with pool.connection() as conn:
            row = await conn.fetchrow("SELECT status FROM jobs WHERE id = $1", job.id)
        assert row is not None and row["status"] == "DONE"


class TestTaskUpdatedByAgent:
    """Atualização de tarefa por agente com evento no histórico (AC-013)."""

    # SDD: REQ-012, AC-013
    async def test_task_updated_by_agent(
        self, client: httpx.AsyncClient, app: FastAPI
    ) -> None:
        await _login(client)
        created = await client.post(
            "/api/v1/tasks",
            json={"title": "Revisar contrato", "priority": "media"},
        )
        task_id = UUID(created.json()["id"])

        # Atualização por agente autorizado (camada de serviço com ator).
        task_service = app.state.task_service
        await task_service.update(
            task_id,
            title="Revisar contrato — v2",
            priority="alta",
            status="EM_ANDAMENTO",
            actor="agente-juridico",
        )

        # A tarefa reflete a atualização pela API.
        fetched = await client.get(f"/api/v1/tasks/{task_id}")
        assert fetched.status_code == 200
        body = fetched.json()
        assert body["title"] == "Revisar contrato — v2"
        assert body["priority"] == "alta"
        assert body["status"] == "EM_ANDAMENTO"

        # Evento em task_events com atribuição do agente (AC-013).
        history = await client.get(f"/api/v1/tasks/{task_id}/history")
        updates = [
            event
            for event in history.json()["items"]
            if event["event_type"] == "atualizada"
        ]
        assert updates, "evento de atualização não registrado"
        payload = updates[-1]["payload"]
        assert payload["actor"] == "agente-juridico"
        assert set(payload["changes"]) >= {"titulo", "prioridade", "status"}


class TestTaskDueDateValidation:
    """Prazos não podem ser datas passadas (decisão do Product Owner em 2026-12-07)."""

    # SDD: REQ-011, AC-012
    async def test_create_with_past_due_date_is_rejected(
        self, client: httpx.AsyncClient
    ) -> None:
        await _login(client)
        past = (date.today() - timedelta(days=1)).isoformat()
        response = await client.post(
            "/api/v1/tasks",
            json={"title": "Tarefa com prazo no passado", "due_date": past},
        )
        assert response.status_code == 422

    # SDD: REQ-011, AC-012
    async def test_create_with_today_due_date_is_allowed(
        self, client: httpx.AsyncClient
    ) -> None:
        await _login(client)
        today = date.today().isoformat()
        response = await client.post(
            "/api/v1/tasks",
            json={"title": "Tarefa com prazo hoje", "due_date": today},
        )
        assert response.status_code == 201
        assert response.json()["due_date"] == today

    # SDD: REQ-011, AC-012
    async def test_update_with_past_due_date_is_rejected(
        self, client: httpx.AsyncClient
    ) -> None:
        await _login(client)
        created = await client.post(
            "/api/v1/tasks", json={"title": "Tarefa para atualizar prazo"}
        )
        assert created.status_code == 201
        past = (date.today() - timedelta(days=1)).isoformat()
        response = await client.patch(
            f"/api/v1/tasks/{created.json()['id']}", json={"due_date": past}
        )
        assert response.status_code == 422
