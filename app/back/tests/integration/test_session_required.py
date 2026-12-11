"""Teste de sessão obrigatória em todas as rotas (AC-017).

SDD: AC-017, RNF-001
"""

from datetime import UTC, datetime, timedelta

import httpx
import pytest

from hanna.shared.db import DatabasePool
from tests.conftest import TEST_PASSWORD

PROTECTED_PATHS = [
    "/api/v1/auth/session",
    "/api/v1/auth/logout",
    "/api/v1/conversations",
    "/api/v1/memories",
    "/api/v1/agents",
    "/api/v1/tasks",
    "/api/v1/approval-requests",
    "/api/v1/activities",
    "/api/v1/notifications",
    "/api/v1/dashboard",
    "/api/v1/tools",
    # SDD: REQ-022, AC-040 (sites permitidos — gerenciamento exige sessão)
    "/api/v1/external-sites",
    # SDD: REQ-060, RNF-013, AC-073
    # (estado do backup e restore exigem sessão autenticada)
    "/api/v1/backups",
    # SDD: REQ-062, REQ-064, AC-076, AC-077 (admin MCP exige sessão;
    # V-04 — o mount /mcp fica fora desta lista: bearer próprio)
    "/api/v1/mcp",
]


async def _login(client: httpx.AsyncClient) -> str:
    response = await client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD})
    assert response.status_code == 200
    return response.cookies["hanna_session"]


class TestSessionRequiredOnAllRoutes:
    """401 sem sessão em qualquer rota protegida."""

    @pytest.mark.parametrize("path", PROTECTED_PATHS)
    async def test_session_required_on_all_routes(
        self, client: httpx.AsyncClient, path: str
    ) -> None:
        response = await client.get(path)
        assert response.status_code == 401
        assert response.json()["error"] == "session_required"

    async def test_authenticated_session_is_accepted(
        self, client: httpx.AsyncClient
    ) -> None:
        await _login(client)
        response = await client.get("/api/v1/auth/session")
        assert response.status_code == 200


class TestSessionExpiration:
    """Sessão expirada deixa de ser aceita (AC-017)."""

    async def test_expired_session_returns_401(
        self, client: httpx.AsyncClient, pool: DatabasePool
    ) -> None:
        await _login(client)
        async with pool.connection() as conn:
            await conn.execute(
                "UPDATE user_sessions SET expires_at = $1 WHERE expires_at > now()",
                datetime.now(UTC) - timedelta(minutes=1),
            )
        response = await client.get("/api/v1/auth/session")
        assert response.status_code == 401


class TestSessionRevocation:
    """Sessão revogada no banco deixa de ser aceita (AC-017)."""

    async def test_revoked_session_returns_401(
        self, client: httpx.AsyncClient, pool: DatabasePool
    ) -> None:
        await _login(client)
        async with pool.connection() as conn:
            await conn.execute(
                "UPDATE user_sessions SET revoked_at = now() WHERE revoked_at IS NULL"
            )
        response = await client.get("/api/v1/auth/session")
        assert response.status_code == 401
