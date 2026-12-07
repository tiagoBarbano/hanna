"""Testes de integração de comandos locais com sandbox Docker (passo 8).

SDD: RNF-002, RN-008, AC-018, AC-025

O sandbox usa Docker real (contêiner descartável por execução: non-root,
sem rede, filesystem read-only + tmpfs, rlimits de CPU/memória/PIDs e
timeout obrigatório — plano §2.8). Sem Docker disponível os testes são
pulados (AC-018 pressupõe Docker no host).
"""

# SDD: RNF-002, RN-008, AC-018, AC-025
import shutil
import subprocess
from pathlib import Path
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import FastAPI

from hanna.features.commands.service import (
    LOCAL_COMMAND_OPERATION,
    LOCAL_COMMAND_TOOL,
)
from hanna.features.permissions.repository import ToolExecutionRepository
from hanna.shared.db import DatabasePool
from hanna.worker.sandbox import SandboxRunner
from tests.conftest import TEST_PASSWORD


def _docker_available() -> bool:
    """Verifica se o daemon Docker está acessível (sandbox AC-018)."""
    if shutil.which("docker") is None:
        return False
    try:
        result = subprocess.run(
            ["docker", "info"],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


pytestmark = pytest.mark.skipif(
    not _docker_available(),
    reason="Docker indisponível — sandbox de comandos locais (AC-018)",
)


async def _login(client: httpx.AsyncClient) -> None:
    response = await client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD})
    assert response.status_code == 200


async def _fetchrow(pool: DatabasePool, query: str, *args: object) -> object | None:
    async with pool.connection() as conn:
        return await conn.fetchrow(query, *args)


@pytest.fixture
async def command_tool(pool: DatabasePool) -> UUID:
    """Ferramenta ``comando_local`` na allowlist com permissão LIVRE."""
    async with pool.connection() as conn:
        row = await conn.fetchrow(
            "INSERT INTO tools (name, description, enabled)"
            " VALUES ($1, 'Comando local (teste)', TRUE)"
            " ON CONFLICT (name) DO UPDATE SET enabled = TRUE"
            " RETURNING id",
            LOCAL_COMMAND_TOOL,
        )
        assert row is not None
        tool_uuid: UUID = row["id"]
        await conn.execute("DELETE FROM tool_permissions WHERE tool_id = $1", tool_uuid)
        await conn.execute(
            "INSERT INTO tool_permissions (tool_id, agent_id, permission)"
            " VALUES ($1, NULL, 'LIVRE')",
            tool_uuid,
        )
    return tool_uuid


async def _approved_request(client: httpx.AsyncClient, app: FastAPI) -> UUID:
    """Cria uma solicitação de aprovação da operação e a aprova (RN-002)."""
    request = await app.state.approval_service.create_request(
        operation=LOCAL_COMMAND_OPERATION
    )
    response = await client.post(f"/api/v1/approval-requests/{request.id}/approve")
    assert response.status_code == 200
    return request.id


async def _execute(
    client: httpx.AsyncClient,
    app: FastAPI,
    command: str,
    *,
    tool_id: UUID,
    approval_request_id: UUID | None = None,
) -> httpx.Response:
    """Executa ``command`` via API; cria+aprova solicitação se preciso."""
    if approval_request_id is None:
        approval_request_id = await _approved_request(client, app)
    return await client.post(
        "/api/v1/commands",
        json={
            "command": command,
            "tool_id": str(tool_id),
            "approval_request_id": str(approval_request_id),
        },
    )


class TestLocalCommandRequiresApproval:
    """Comando local só executa com aprovação por operação válida."""

    # SDD: RN-008, AC-025
    async def test_local_command_requires_approval(
        self,
        client: httpx.AsyncClient,
        app: FastAPI,
        pool: DatabasePool,
        command_tool: UUID,
    ) -> None:
        await _login(client)

        # Sem aprovação: bloqueado (403) e solicitação criada.
        blocked = await client.post(
            "/api/v1/commands",
            json={"command": "echo hanna", "tool_id": str(command_tool)},
        )
        assert blocked.status_code == 403
        body = blocked.json()
        assert body["error"] == "approval_required"
        request_id = UUID(body["details"]["approval_request_id"])

        # Solicitação PENDENTE no banco; nada foi executado.
        row = await _fetchrow(
            pool,
            "SELECT status FROM approval_requests WHERE id = $1",
            request_id,
        )
        assert row is not None and row["status"] == "PENDENTE"
        executions = await ToolExecutionRepository(pool).list_for_tool(command_tool)
        assert executions == []

        # Bloqueio auditado no histórico (aprovação solicitada).
        activity = await _fetchrow(
            pool,
            "SELECT 1 FROM activities WHERE kind = 'aprovacao' AND summary LIKE $1",
            f"%{LOCAL_COMMAND_OPERATION}%",
        )
        assert activity is not None

        # Com aprovação válida: executa no sandbox.
        approved = await client.post(f"/api/v1/approval-requests/{request_id}/approve")
        assert approved.status_code == 200

        executed = await _execute(
            client,
            app,
            "echo hanna",
            tool_id=command_tool,
            approval_request_id=request_id,
        )
        assert executed.status_code == 200
        result = executed.json()
        assert result["status"] == "SUCCEEDED"
        assert "hanna" in result["output"]

        # Utilização registrada em tool_executions (RN-008/INC-01).
        executions = await ToolExecutionRepository(pool).list_for_tool(command_tool)
        assert len(executions) == 1
        assert executions[0].status == "SUCCEEDED"


class TestSandboxExecutionIsolated:
    """Execução em sandbox Docker isolado por comando (AC-018)."""

    # SDD: RNF-002, AC-018
    async def test_sandbox_execution_isolated(
        self,
        client: httpx.AsyncClient,
        app: FastAPI,
        command_tool: UUID,
    ) -> None:
        await _login(client)

        # Usuário non-root dentro do contêiner.
        id_result = await _execute(client, app, "id -u", tool_id=command_tool)
        assert id_result.status_code == 200
        assert id_result.json()["output"].strip() == "65534"

        # Sem rede por padrão: requisição externa falha (DNS bloqueado).
        net = await _execute(
            client,
            app,
            "wget -q -T 2 -O /dev/null http://example.com; echo exit=$?",
            tool_id=command_tool,
        )
        assert net.status_code == 200
        assert "exit=1" in net.json()["output"]

        # Filesystem read-only: escrita fora do tmpfs falha.
        ro = await _execute(
            client, app, "touch /etc/hanna-probe; echo exit=$?", tool_id=command_tool
        )
        assert ro.status_code == 200
        assert "exit=1" in ro.json()["output"]

        # tmpfs escreve com sucesso e NÃO persiste no host.
        probe = f"hanna-isolation-{uuid4().hex[:8]}"
        rw = await _execute(
            client,
            app,
            f"touch /tmp/{probe} && ls /tmp/{probe}; echo exit=$?",
            tool_id=command_tool,
        )
        assert rw.status_code == 200
        assert "exit=0" in rw.json()["output"]
        assert not Path(f"/tmp/{probe}").exists()

    # SDD: AC-018 (timeout obrigatório)
    async def test_sandbox_timeout_is_enforced(self) -> None:
        runner = SandboxRunner(timeout_seconds=1.0)
        result = await runner.run("sleep 30")
        assert result.timed_out is True
        assert result.exit_code is not None and result.exit_code != 0
        assert result.duration_seconds < 20.0
