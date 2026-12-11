"""Testes de integração do catálogo de ferramentas e permissões (passo 3).

SDD: AC-009, AC-024, AC-025, REQ-009, RN-001, RN-008
SDD: REQ-070, AC-083 (integracoes-mcp — revogação de grant único)
"""

from uuid import UUID, uuid4

import httpx
import pytest

from hanna.features.permissions.repository import ToolExecutionRepository
from hanna.shared.db import DatabasePool
from tests.conftest import TEST_PASSWORD


async def _login(client: httpx.AsyncClient) -> None:
    response = await client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD})
    assert response.status_code == 200


@pytest.fixture
async def tool_id(pool: DatabasePool) -> UUID:
    """Insere uma ferramenta na allowlist (sem seed no banco de teste)."""
    new_id = uuid4()
    async with pool.connection() as conn:
        await conn.execute(
            "INSERT INTO tools (id, name, description, enabled) "
            "VALUES ($1, $2, $3, TRUE)",
            new_id,
            f"tool-{new_id}",
            "Ferramenta de teste",
        )
    return new_id


@pytest.fixture
async def agent_id(pool: DatabasePool) -> UUID:
    """Cria um agente de referência para grants por agente."""
    new_id = uuid4()
    async with pool.connection() as conn:
        await conn.execute(
            "INSERT INTO agents (id, name) VALUES ($1, $2)",
            new_id,
            f"agent-{new_id}",
        )
    return new_id


class TestToolsApi:
    """GET/PATCH/DELETE de permissões sobre o banco real."""

    # SDD: REQ-009, AC-025
    async def test_list_tools_returns_allowlist(
        self, client: httpx.AsyncClient, tool_id: UUID
    ) -> None:
        await _login(client)
        response = await client.get("/api/v1/tools")
        assert response.status_code == 200
        body = response.json()
        assert body["total"] >= 1
        tool = next(item for item in body["items"] if item["id"] == str(tool_id))
        assert tool["enabled"] is True
        assert tool["permissions"] == []

    # SDD: RN-001, AC-024
    async def test_patch_permission_updates_grant_and_shows_in_list(
        self, client: httpx.AsyncClient, tool_id: UUID
    ) -> None:
        await _login(client)
        response = await client.patch(
            f"/api/v1/tools/{tool_id}/permission",
            json={"permission": "CONDICIONADA"},
        )
        assert response.status_code == 200
        grant = response.json()
        assert grant["tool_id"] == str(tool_id)
        assert grant["permission"] == "CONDICIONADA"
        assert grant["agent_id"] is None

        listed = await client.get("/api/v1/tools")
        tool = next(
            item for item in listed.json()["items"] if item["id"] == str(tool_id)
        )
        assert [p["permission"] for p in tool["permissions"]] == ["CONDICIONADA"]

    # SDD: RN-001 (revogação/ajuste por agente — grant específico)
    async def test_patch_permission_per_agent(
        self, client: httpx.AsyncClient, tool_id: UUID, agent_id: UUID
    ) -> None:
        await _login(client)
        response = await client.patch(
            f"/api/v1/tools/{tool_id}/permission",
            json={"permission": "LIVRE", "agent_id": str(agent_id)},
        )
        assert response.status_code == 200
        assert response.json()["agent_id"] == str(agent_id)
        assert response.json()["permission"] == "LIVRE"

        # Revogação por agente não afeta o grant global.
        listed = await client.get("/api/v1/tools")
        tool = next(
            item for item in listed.json()["items"] if item["id"] == str(tool_id)
        )
        assert [p["agent_id"] for p in tool["permissions"]] == [str(agent_id)]

    # SDD: REQ-009 (allowlist: ferramenta desconhecida)
    async def test_patch_unknown_tool_returns_404(
        self, client: httpx.AsyncClient
    ) -> None:
        await _login(client)
        response = await client.patch(
            f"/api/v1/tools/{uuid4()}/permission", json={"permission": "LIVRE"}
        )
        assert response.status_code == 404

    # SDD: RN-001 (níveis válidos; inválido → 422 pelo DTO)
    async def test_patch_invalid_permission_returns_422(
        self, client: httpx.AsyncClient, tool_id: UUID
    ) -> None:
        await _login(client)
        response = await client.patch(
            f"/api/v1/tools/{tool_id}/permission", json={"permission": "HACKER"}
        )
        assert response.status_code == 422

    # SDD: RN-001, AC-024, REQ-070, AC-083 (integracoes-mcp)
    async def test_delete_permission_revokes_grant(
        self, client: httpx.AsyncClient, pool: DatabasePool, tool_id: UUID
    ) -> None:
        await _login(client)
        patch = await client.patch(
            f"/api/v1/tools/{tool_id}/permission",
            json={"permission": "LIVRE"},
        )
        assert patch.status_code == 200

        response = await client.delete(f"/api/v1/tools/{tool_id}/permission")
        assert response.status_code == 204

        async with pool.connection() as conn:
            grants = await conn.fetchval(
                "SELECT count(*) FROM tool_permissions WHERE tool_id = $1",
                tool_id,
            )
            audit = await conn.fetchval(
                "SELECT count(*) FROM audit_logs "
                "WHERE action = 'tool_permission_revoked' AND target = $1",
                str(tool_id),
            )
        assert grants == 0
        assert audit >= 1

    # SDD: RN-001 (revogação idempotente — sem grant a remove, 204)
    async def test_delete_permission_without_grant_is_idempotent(
        self, client: httpx.AsyncClient, tool_id: UUID
    ) -> None:
        await _login(client)
        response = await client.delete(f"/api/v1/tools/{tool_id}/permission")
        assert response.status_code == 204


class TestToolExecutionsRegistration:
    """Registro de utilização de ferramentas (RN-008, emenda INC-01)."""

    # SDD: RN-008, AC-009
    async def test_tool_execution_is_recorded(
        self, client: httpx.AsyncClient, pool: DatabasePool, tool_id: UUID
    ) -> None:
        await _login(client)
        repository = ToolExecutionRepository(pool)
        execution = await repository.record(
            tool_id=tool_id, status="SUCCEEDED", output="ok"
        )
        assert execution.id is not None

        rows = await repository.list_for_tool(tool_id)
        assert len(rows) == 1
        assert rows[0].status == "SUCCEEDED"
        assert rows[0].output == "ok"
