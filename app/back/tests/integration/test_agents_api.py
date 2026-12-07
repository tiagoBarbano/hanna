"""Testes de integração de agentes e execuções (passo 9).

SDD: REQ-007, REQ-008, AC-007, AC-008, AC-015

A inferência é simulada por ``httpx.MockTransport`` no próprio
``InferenceClient`` (geração local — RN-009); o restante usa o banco real
via testcontainers, como no resto da suíte.
"""

# SDD: REQ-007, REQ-008, AC-007, AC-008, AC-015
import json
from typing import Any
from uuid import UUID

import httpx

from hanna.features.activities.repository import (
    ActivityRepository,
    AuditLogRepository,
)
from hanna.features.activities.service import ActivityService
from hanna.features.agents.repository import AgentRepository
from hanna.features.agents.runner import AgentRunRunner
from hanna.features.agents.service import AGENT_RUN_JOB, AgentService
from hanna.features.jobs.repository import JobRepository
from hanna.features.jobs.service import JobService
from hanna.inference.client import InferenceClient
from hanna.shared.db import DatabasePool
from tests.conftest import TEST_PASSWORD

LOOPBACK_INFERENCE_URL = "http://127.0.0.1:8080/v1"
AGENT_REPLY = "Resposta do agente de teste."


def _fake_inference(captured: list[dict[str, Any]]) -> InferenceClient:
    """``InferenceClient`` com MockTransport (geração local simulada)."""

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(json.loads(request.content))
        return httpx.Response(
            200, json={"choices": [{"message": {"content": AGENT_REPLY}}]}
        )

    return InferenceClient(
        LOOPBACK_INFERENCE_URL,
        model="modelo-teste",
        max_retries=0,
        retry_base_seconds=0.0,
        transport=httpx.MockTransport(handler),
    )


async def _login(client: httpx.AsyncClient) -> None:
    response = await client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD})
    assert response.status_code == 200


async def _fetchrow(pool: DatabasePool, query: str, *args: object) -> object | None:
    async with pool.connection() as conn:
        return await conn.fetchrow(query, *args)


def _job_service(pool: DatabasePool) -> JobService:
    return JobService(
        pool,
        JobRepository(pool),
        AuditLogRepository(pool),
        retry_base_seconds=0.0,
    )


def _agent_runner(pool: DatabasePool, inference: InferenceClient) -> AgentRunRunner:
    """Compõe o runner como o processo worker compõe (passo 9)."""
    return AgentRunRunner(
        pool,
        AgentRepository(pool),
        AgentService(pool, AgentRepository(pool), _job_service(pool)),
        inference,
        ActivityService(ActivityRepository(pool)),
    )


async def _create_agent(client: httpx.AsyncClient, name: str) -> UUID:
    response = await client.post("/api/v1/agents", json={"name": name})
    assert response.status_code == 201
    return UUID(response.json()["id"])


async def _claim_run_job(pool: DatabasePool, run_id: UUID) -> tuple[JobService, Any]:
    """Retorna (job_service, job) do ``agent_run`` da execução."""
    jobs = _job_service(pool)
    claimed = await jobs.claim(limit=100)
    job = next(
        j
        for j in claimed
        if j.kind == AGENT_RUN_JOB and str(j.payload["agent_run_id"]) == str(run_id)
    )
    return jobs, job


class TestAgentCrud:
    """CRUD de agentes via API (REQ-007)."""

    # SDD: REQ-007, AC-007
    async def test_agent_crud(self, client: httpx.AsyncClient) -> None:
        await _login(client)

        created = await client.post(
            "/api/v1/agents",
            json={
                "name": "Agente Analista",
                "specialty": "análise de dados",
                "instructions": "Seja preciso e cite fontes.",
                "settings": {"temperatura": 0.2},
            },
        )
        assert created.status_code == 201
        agent_id = UUID(created.json()["id"])
        assert created.json()["name"] == "Agente Analista"
        assert created.json()["settings"] == {"temperatura": 0.2}

        listed = await client.get("/api/v1/agents")
        assert listed.status_code == 200
        assert agent_id in {UUID(item["id"]) for item in listed.json()["items"]}

        fetched = await client.get(f"/api/v1/agents/{agent_id}")
        assert fetched.status_code == 200
        assert fetched.json()["specialty"] == "análise de dados"

        patched = await client.patch(
            f"/api/v1/agents/{agent_id}",
            json={"instructions": "Novas instruções."},
        )
        assert patched.status_code == 200
        assert patched.json()["instructions"] == "Novas instruções."
        assert patched.json()["updated_at"] is not None

        deleted = await client.delete(f"/api/v1/agents/{agent_id}")
        assert deleted.status_code == 204

        gone = await client.get(f"/api/v1/agents/{agent_id}")
        assert gone.status_code == 404


class TestAgentRunLifecycle:
    """Ciclo de vida de execuções (REQ-008; plano §4.4)."""

    # SDD: REQ-008, AC-008
    async def test_agent_run_lifecycle(
        self, client: httpx.AsyncClient, pool: DatabasePool
    ) -> None:
        await _login(client)
        agent_id = await _create_agent(client, "Agente Run")

        started = await client.post(
            f"/api/v1/agents/{agent_id}/runs",
            json={"input": {"input": "Resuma o plano."}},
        )
        assert started.status_code == 201
        run_id = UUID(started.json()["id"])
        assert started.json()["status"] == "QUEUED"

        # Outbox: job da execução enfileirado na mesma transação.
        job_row = await _fetchrow(
            pool,
            "SELECT id FROM jobs WHERE kind = $1 AND payload->>'agent_run_id' = $2",
            AGENT_RUN_JOB,
            str(run_id),
        )
        assert job_row is not None

        # Simula o worker: claim + runner com inferência local falsa.
        captured: list[dict[str, Any]] = []
        runner = _agent_runner(pool, _fake_inference(captured))
        jobs, job = await _claim_run_job(pool, run_id)
        await runner.run(dict(job.payload))
        await jobs.handle_success(job)

        # Estado terminal via API: SUCCEEDED com resultado e timestamps.
        fetched = await client.get(f"/api/v1/agent-runs/{run_id}")
        assert fetched.status_code == 200
        body = fetched.json()
        assert body["status"] == "SUCCEEDED"
        assert body["result"]["content"] == AGENT_REPLY
        assert body["started_at"] is not None
        assert body["finished_at"] is not None

        # Logs registrados (observabilidade — REQ-008).
        logs = await client.get(f"/api/v1/agent-runs/{run_id}/logs")
        assert logs.status_code == 200
        messages = [item["message"] for item in logs.json()["items"]]
        assert any("iniciada" in message for message in messages)

        # A identidade do agente foi usada no prompt de geração.
        assert captured, "nenhuma chamada de inferência capturada"
        system_content = captured[0]["messages"][0]["content"]
        assert "Agente Run" in system_content


class TestAgentRunCancel:
    """Cancelamento de execuções ativas (AC-015)."""

    # SDD: AC-015
    async def test_agent_run_cancel(
        self, client: httpx.AsyncClient, pool: DatabasePool
    ) -> None:
        await _login(client)
        agent_id = await _create_agent(client, "Agente Cancel")

        started = await client.post(f"/api/v1/agents/{agent_id}/runs", json={})
        assert started.status_code == 201
        run_id = UUID(started.json()["id"])
        assert started.json()["status"] == "QUEUED"

        cancelled = await client.post(f"/api/v1/agent-runs/{run_id}/cancel")
        assert cancelled.status_code == 200
        assert cancelled.json()["status"] == "CANCELLED"
        assert cancelled.json()["finished_at"] is not None

        # Recancelar execução terminal → conflito (409).
        again = await client.post(f"/api/v1/agent-runs/{run_id}/cancel")
        assert again.status_code == 409

        # O worker respeita o cancelamento: o job roda mas não sobrescreve
        # o estado terminal (nenhuma inferência após cancelar).
        captured: list[dict[str, Any]] = []
        runner = _agent_runner(pool, _fake_inference(captured))
        jobs, job = await _claim_run_job(pool, run_id)
        await runner.run(dict(job.payload))
        await jobs.handle_success(job)

        fetched = await client.get(f"/api/v1/agent-runs/{run_id}")
        assert fetched.status_code == 200
        assert fetched.json()["status"] == "CANCELLED"
        assert captured == []
