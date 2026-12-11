"""Conectores MCP externos (plano §7 passo 4 — AC-079, AC-083 parcial).

End-to-end do fluxo de conectores contra um **servidor MCP externo real**
(SDK oficial, in-process via ``httpx2.ASGITransport``):

- cadastro valida a URL (V-07) e guarda a credencial no vault Fernet
  (REQ-068): a API nunca a retorna e o banco nunca a vê em claro;
- teste de conexão com descoberta real (handshake SDK);
- importação classifica grants por annotation (decisão 8:
  ``read_only_hint`` → ``CONDICIONADA``; demais → ``PROTEGIDA``) e a
  reimportação preserva grants ajustados pelo dono;
- remoção cascateia ferramentas/grants (V014 — decisão 8);
- auditoria ``mcp_*`` não contém segredos (RNF-015/AC-081);
- credencial sem chave de vault é fail-closed (REQ-068).

O session manager do servidor mock vive numa tarefa dedicada (mesma
afinidade de cancel scope exigida pelo ``lifespan_app`` — V-03).

# SDD: REQ-065, REQ-066, REQ-068, RNF-015, RN-027, RN-029, AC-079, AC-081, AC-083
"""

import asyncio
import contextlib
from collections.abc import AsyncIterator
from uuid import UUID

import httpx
import httpx2
import pytest
import pytest_asyncio
from cryptography.fernet import Fernet
from fastapi import FastAPI
from mcp.server.mcpserver import MCPServer
from mcp_types import ToolAnnotations

from hanna.config.settings import Settings
from hanna.main import create_app
from hanna.shared.db import DatabasePool
from tests.conftest import TEST_PASSWORD, lifespan_app

pytestmark = pytest.mark.integration

#: URL do servidor mock (in-process via ASGITransport); o ``Host``
#: resultante casa com a proteção DNS-rebinding padrão do SDK
#: (``localhost:*``).
MOCK_URL = "http://localhost:9999/mcp"

#: Credencial usada nos testes (jamais deve aparecer na API/auditoria).
CREDENTIAL = "connector-secret-42"


@pytest_asyncio.fixture
async def external_mcp_app() -> AsyncIterator[FastAPI]:
    """Servidor MCP externo real (SDK oficial) rodando in-process."""
    server = MCPServer("Mock Externo")

    @server.tool(
        name="get_weather",
        description="Consulta o clima de uma cidade",
        annotations=ToolAnnotations(read_only_hint=True),
    )
    async def get_weather(city: str) -> str:
        return f"Clima em {city}: ensolarado"

    @server.tool(
        name="create_issue",
        description="Abre uma issue no repositório",
        annotations=ToolAnnotations(destructive_hint=True),
    )
    async def create_issue(title: str) -> str:
        return f"Issue criada: {title}"

    app = server.streamable_http_app()

    async def _run_session_manager() -> None:
        async with server.session_manager.run():
            await asyncio.Event().wait()

    task = asyncio.create_task(_run_session_manager())
    try:
        yield app
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


@pytest_asyncio.fixture
async def connector_app(
    settings: Settings, external_mcp_app: FastAPI
) -> AsyncIterator[FastAPI]:
    """App HANNA com chave de vault e conectores apontando ao mock."""
    key = Fernet.generate_key().decode("utf-8")
    app_settings = settings.model_copy(update={"mcp_credential_key": key})
    transport = httpx2.ASGITransport(app=external_mcp_app)
    async with lifespan_app(create_app(app_settings)) as app:
        # Seam de teste: a descoberta passa a usar o ASGITransport do mock
        # (parâmetro ``transport`` do construtor); produção usa rede (None).
        app.state.mcp_connector_service._transport = transport
        yield app


@pytest_asyncio.fixture
async def authed_client(
    connector_app: FastAPI,
) -> AsyncIterator[httpx.AsyncClient]:
    """Cliente HTTP com sessão do dono (caminhos protegidos — default-deny)."""
    transport = httpx.ASGITransport(app=connector_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        login = await client.post(
            "/api/v1/auth/login", json={"password": TEST_PASSWORD}
        )
        assert login.status_code == 200
        yield client


async def _create_server(
    client: httpx.AsyncClient,
    name: str,
    *,
    url: str = MOCK_URL,
    credential: str | None = None,
) -> UUID:
    """Cadastra um servidor externo via API e retorna seu id."""
    response = await client.post(
        "/api/v1/mcp/servers",
        json={"name": name, "url": url, "credential": credential},
    )
    assert response.status_code == 201, response.text
    return UUID(response.json()["id"])


# SDD: REQ-065, REQ-068, AC-079
async def test_create_server_stores_credential_encrypted(
    authed_client: httpx.AsyncClient, pool: DatabasePool
) -> None:
    """A credencial vai para o vault; API e banco nunca a veem em claro."""
    response = await authed_client.post(
        "/api/v1/mcp/servers",
        json={
            "name": "GitHub",
            "url": "https://api.githubcopilot.com/mcp/",
            "credential": CREDENTIAL,
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["has_credential"] is True
    assert "credential" not in body
    async with pool.connection() as conn:
        row = await conn.fetchrow(
            "SELECT credential_encrypted FROM mcp_servers WHERE name = $1",
            "GitHub",
        )
    encrypted = row["credential_encrypted"]
    assert encrypted is not None
    assert encrypted != CREDENTIAL
    assert CREDENTIAL not in encrypted


# SDD: REQ-065, AC-079
@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.com/mcp",
        "https://user:pass@example.com/mcp",
        "nao-e-uma-url",
        "http://",
    ],
)
async def test_create_server_rejects_invalid_urls(
    authed_client: httpx.AsyncClient, url: str
) -> None:
    """V-07: URL inválida é recusada com mensagem clara (422 ``invalid_url``)."""
    response = await authed_client.post(
        "/api/v1/mcp/servers",
        json={"name": "Invalida", "url": url},
    )
    assert response.status_code == 422
    assert response.json()["error"] == "invalid_url"


# SDD: REQ-065
async def test_duplicate_server_name_conflicts(
    authed_client: httpx.AsyncClient,
) -> None:
    """``UNIQUE`` de nome → 409 com código estável."""
    payload = {"name": "Duplicado", "url": "https://example.com/mcp"}
    first = await authed_client.post("/api/v1/mcp/servers", json=payload)
    assert first.status_code == 201
    second = await authed_client.post("/api/v1/mcp/servers", json=payload)
    assert second.status_code == 409
    assert second.json()["error"] == "mcp_server_name_taken"


# SDD: REQ-065, AC-079
async def test_connection_test_discovers_mock_tools(
    authed_client: httpx.AsyncClient,
) -> None:
    """O teste de conexão faz descoberta real (handshake SDK completo)."""
    server_id = await _create_server(authed_client, "Conexao Test")
    response = await authed_client.post(f"/api/v1/mcp/servers/{server_id}/test")
    assert response.status_code == 200
    body = response.json()
    assert body["tool_count"] == 2
    assert set(body["tools"]) == {"get_weather", "create_issue"}


# SDD: REQ-066, AC-079
async def test_import_classifies_grants_by_annotation(
    authed_client: httpx.AsyncClient, pool: DatabasePool
) -> None:
    """Decisão 8: ``read_only_hint`` → ``CONDICIONADA``; demais → ``PROTEGIDA``.

    O nome composto ``<server_slug>__<tool>`` preserva o nome original em
    ``external_name`` (extensão V014); a listagem reflete os grants.
    """
    server_id = await _create_server(authed_client, "Import Test")
    response = await authed_client.post(f"/api/v1/mcp/servers/{server_id}/import")
    assert response.status_code == 200
    items = {item["external_name"]: item for item in response.json()["imported"]}
    assert items["get_weather"]["permission"] == "CONDICIONADA"
    assert items["create_issue"]["permission"] == "PROTEGIDA"
    assert items["get_weather"]["name"] == "import-test__get_weather"
    assert items["create_issue"]["name"] == "import-test__create_issue"

    async with pool.connection() as conn:
        row = await conn.fetchrow(
            "SELECT mcp_server_id, external_name FROM tools WHERE name = $1",
            "import-test__get_weather",
        )
    assert row["mcp_server_id"] == server_id
    assert row["external_name"] == "get_weather"

    listed = await authed_client.get(f"/api/v1/mcp/servers/{server_id}/tools")
    assert listed.status_code == 200
    permissions = {
        item["external_name"]: item["permission"] for item in listed.json()["items"]
    }
    assert permissions == {
        "get_weather": "CONDICIONADA",
        "create_issue": "PROTEGIDA",
    }


# SDD: REQ-066, AC-083
async def test_reimport_preserves_owner_adjusted_grant(
    authed_client: httpx.AsyncClient,
) -> None:
    """Decisão 8/V-09: reimportação não sobrescreve grant ajustado pelo dono."""
    server_id = await _create_server(authed_client, "Reimport Test")
    imported = await authed_client.post(f"/api/v1/mcp/servers/{server_id}/import")
    assert imported.status_code == 200
    weather_id = next(
        item["tool_id"]
        for item in imported.json()["imported"]
        if item["external_name"] == "get_weather"
    )
    patched = await authed_client.patch(
        f"/api/v1/tools/{weather_id}/permission",
        json={"permission": "LIVRE"},
    )
    assert patched.status_code == 200

    again = await authed_client.post(f"/api/v1/mcp/servers/{server_id}/import")
    assert again.status_code == 200
    permissions = {
        item["external_name"]: item["permission"] for item in again.json()["imported"]
    }
    assert permissions["get_weather"] == "LIVRE"
    assert permissions["create_issue"] == "PROTEGIDA"


# SDD: REQ-065, RN-027, AC-079
async def test_delete_server_cascades_tools_and_grants(
    authed_client: httpx.AsyncClient, pool: DatabasePool
) -> None:
    """Decisão 8: remoção do servidor cascateia ferramentas/grants (V014)."""
    server_id = await _create_server(authed_client, "Cascade Test")
    await authed_client.post(f"/api/v1/mcp/servers/{server_id}/import")
    async with pool.connection() as conn:
        tool_ids = [
            row["id"]
            for row in await conn.fetch(
                "SELECT id FROM tools WHERE mcp_server_id = $1", server_id
            )
        ]
    assert tool_ids, "importação não persistiu ferramentas"

    deleted = await authed_client.delete(f"/api/v1/mcp/servers/{server_id}")
    assert deleted.status_code == 204

    async with pool.connection() as conn:
        remaining_tools = await conn.fetchval(
            "SELECT COUNT(*) FROM tools WHERE id = ANY($1::uuid[])", tool_ids
        )
        remaining_grants = await conn.fetchval(
            "SELECT COUNT(*) FROM tool_permissions WHERE tool_id = ANY($1::uuid[])",
            tool_ids,
        )
    assert remaining_tools == 0
    assert remaining_grants == 0


# SDD: RNF-015, AC-081
async def test_audit_payloads_never_contain_secrets(
    authed_client: httpx.AsyncClient, pool: DatabasePool
) -> None:
    """Auditoria ``mcp_*`` não contém a credencial (nem token/hash)."""
    await _create_server(authed_client, "Audit Test", credential=CREDENTIAL)
    mock_id = await _create_server(authed_client, "Audit Mock")
    await authed_client.post(f"/api/v1/mcp/servers/{mock_id}/import")

    async with pool.connection() as conn:
        rows = await conn.fetch(
            "SELECT action, payload FROM audit_logs WHERE action LIKE 'mcp_%'"
        )
    actions = {row["action"] for row in rows}
    assert {"mcp_server_created", "mcp_tools_imported"} <= actions
    for row in rows:
        assert CREDENTIAL not in str(row["payload"])


# SDD: REQ-068
async def test_credential_without_vault_key_fails_closed(
    settings: Settings,
) -> None:
    """Credencial sem ``HANNA_MCP_CREDENTIAL_KEY`` → fail-closed (422)."""
    async with lifespan_app(create_app(settings)) as app:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://test"
        ) as client:
            login = await client.post(
                "/api/v1/auth/login", json={"password": TEST_PASSWORD}
            )
            assert login.status_code == 200
            response = await client.post(
                "/api/v1/mcp/servers",
                json={
                    "name": "No Key Test",
                    "url": "https://example.com/mcp",
                    "credential": CREDENTIAL,
                },
            )
            assert response.status_code == 422
            assert "HANNA_MCP_CREDENTIAL_KEY" in response.json()["message"]
