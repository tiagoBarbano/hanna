"""Guard do mount MCP (plano §7 passo 3 — AC-078).

Cobre a guarda fail-closed do ``/mcp`` (decisão 5): recusa auditada quando o
servidor está desligado (env de deployment **ou** toggle no app) e quando o
bearer é ausente/inválido/revogado (401 + ``WWW-Authenticate``). O caminho
feliz (handshake completo do SDK) é coberto por
``test_mcp_server_endpoint.py``. As recusas provam também que o cookie de
sessão **não** é caminho de acesso ao mount (sem bypass — RNF-015).

# SDD: REQ-062, REQ-064, RNF-015, AC-077, AC-078
"""

from collections.abc import AsyncIterator

import httpx
import pytest
import pytest_asyncio
from fastapi import FastAPI

from hanna.config.settings import Settings
from hanna.features.activities.repository import AuditLogRepository
from hanna.features.mcp.repository import (
    McpServerConfigRepository,
    McpTokenRepository,
)
from hanna.features.mcp.service import McpTokenService
from hanna.main import create_app
from hanna.shared.db import DatabasePool
from tests.conftest import TEST_PASSWORD, lifespan_app

pytestmark = pytest.mark.integration


def _mcp_client(app: FastAPI) -> httpx.AsyncClient:
    """Cliente contra o app com Host permitido pela proteção de transporte.

    ``http://localhost:8000`` → Host ``localhost:8000`` casa com o curinga
    ``localhost:*`` do ``TransportSecuritySettings`` (V-03).
    """
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://localhost:8000",
    )


async def _set_config_enabled(pool: DatabasePool, enabled: bool) -> None:
    """Liga/desliga o toggle no app (linha única ``mcp_server_config``)."""
    repository = McpServerConfigRepository(pool)
    async with pool.transaction() as conn:
        await repository.set_enabled(conn, enabled)


async def _denied_count(pool: DatabasePool) -> int:
    """Total de recusas auditadas até o momento."""
    async with pool.connection() as conn:
        value = await conn.fetchval(
            "SELECT COUNT(*) FROM audit_logs WHERE action = 'mcp_request_denied'"
        )
    return int(value or 0)


async def _latest_denied_reason(pool: DatabasePool) -> str:
    """Motivo da recusa mais recente (payload JSON como texto)."""
    async with pool.connection() as conn:
        row = await conn.fetchrow(
            "SELECT payload FROM audit_logs "
            "WHERE action = 'mcp_request_denied' "
            "ORDER BY created_at DESC, id DESC LIMIT 1"
        )
    return str(row["payload"]) if row else ""


@pytest_asyncio.fixture
async def mcp_app(settings: Settings) -> AsyncIterator[FastAPI]:
    """App com a camada de deployment (env) **ligada**."""
    app_settings = settings.model_copy(update={"mcp_server_enabled": True})
    async with lifespan_app(create_app(app_settings)) as application:
        yield application


@pytest.mark.integration
async def test_env_off_denies_with_audit(
    pool: DatabasePool, settings: Settings
) -> None:
    """Env desligado → 403 mesmo com o toggle do app ligado (camada 1)."""
    await _set_config_enabled(pool, True)
    async with (
        lifespan_app(create_app(settings)) as application,
        _mcp_client(application) as client,
    ):
        before = await _denied_count(pool)
        response = await client.post("/mcp", json={})
        assert response.status_code == 403
        assert await _denied_count(pool) == before + 1
        assert "server_disabled_env" in await _latest_denied_reason(pool)


@pytest.mark.integration
async def test_app_toggle_off_denies_with_audit(
    pool: DatabasePool, mcp_app: FastAPI
) -> None:
    """Toggle do app desligado → 403 mesmo com o env ligado (camada 2)."""
    await _set_config_enabled(pool, False)
    async with _mcp_client(mcp_app) as client:
        before = await _denied_count(pool)
        response = await client.post("/mcp", json={})
        assert response.status_code == 403
        assert await _denied_count(pool) == before + 1
        assert "server_disabled_config" in await _latest_denied_reason(pool)


@pytest.mark.integration
async def test_missing_token_denies_with_audit(
    pool: DatabasePool, mcp_app: FastAPI
) -> None:
    """Sem bearer → 401 + ``WWW-Authenticate: Bearer`` + auditoria."""
    await _set_config_enabled(pool, True)
    async with _mcp_client(mcp_app) as client:
        before = await _denied_count(pool)
        response = await client.post("/mcp", json={})
        assert response.status_code == 401
        assert response.headers.get("www-authenticate") == "Bearer"
        assert await _denied_count(pool) == before + 1
        assert "invalid_or_missing_token" in await _latest_denied_reason(pool)


@pytest.mark.integration
async def test_invalid_token_denies(pool: DatabasePool, mcp_app: FastAPI) -> None:
    """Bearer desconhecido → 401 (indistinguível de revogado, de propósito)."""
    await _set_config_enabled(pool, True)
    async with _mcp_client(mcp_app) as client:
        response = await client.post(
            "/mcp", json={}, headers={"Authorization": "Bearer token-falso"}
        )
        assert response.status_code == 401


@pytest.mark.integration
async def test_revoked_token_denies(pool: DatabasePool, mcp_app: FastAPI) -> None:
    """Token revogado → 401 (revogação tem efeito imediato)."""
    await _set_config_enabled(pool, True)
    service = McpTokenService(pool, McpTokenRepository(pool), AuditLogRepository(pool))
    created = await service.create(label="guard-revogado")
    assert await service.revoke(created.token.id) is True
    async with _mcp_client(mcp_app) as client:
        response = await client.post(
            "/mcp",
            json={},
            headers={"Authorization": f"Bearer {created.plaintext}"},
        )
        assert response.status_code == 401


@pytest.mark.integration
async def test_session_cookie_is_not_bypass(
    pool: DatabasePool, mcp_app: FastAPI
) -> None:
    """Cookie de sessão válido NÃO abre o mount (bearer é o único caminho)."""
    await _set_config_enabled(pool, True)
    async with _mcp_client(mcp_app) as client:
        login = await client.post(
            "/api/v1/auth/login", json={"password": TEST_PASSWORD}
        )
        assert login.status_code == 200
        response = await client.post("/mcp", json={})
        assert response.status_code == 401
