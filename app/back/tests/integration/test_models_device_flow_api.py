"""Testes de integração do device flow GitHub Copilot (Marco 10).

SDD: REQ-080, RNF-019, RN-037, AC-097, QA-002, QA-003, QA-004

O GitHub é simulado por ``httpx.MockTransport`` injetado no device flow
(seam de teste — o fluxo vive em ``app.state.copilot_device_flow`` e é
substituído antes do lifespan). O banco é o real via testcontainers
(padrão ``python-pytest.md`` §4).

Cobrimos: gating fail-closed do opt-in (AC-097), início da conexão com
modelo Copilot (QA-003), estados do poll, persistência do token
**criptografado** na linha do modelo (RNF-019), ausência de token em
respostas e auditoria (RNF-019) e fail-closed sem chave do vault (QA-004).
"""

# SDD: REQ-080, RNF-019, RN-037, AC-097, QA-002, QA-003, QA-004
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest_asyncio
from cryptography.fernet import Fernet
from fastapi import FastAPI

from hanna.config.settings import Settings
from hanna.features.models.device_flow import (
    COPILOT_CONNECT_STARTED_ACTION,
    COPILOT_CONNECTION_AUTHORIZED_ACTION,
    CopilotDeviceFlow,
)
from hanna.features.models.repository import ModelRepository
from hanna.main import create_app
from hanna.shared.db import DatabasePool
from hanna.shared.vault import SecretVault
from tests.conftest import TEST_PASSWORD, lifespan_app

DEVICE_CODE = "dev-code-integration"
USER_CODE = "INTEG-CODE"
GITHUB_TOKEN = "ghu_integration_secret_token"
COPILOT_BASE_URL = "https://api.githubcopilot.com"


@dataclass
class _GitHubMock:
    """Estado mutável do GitHub simulado (respostas do handler)."""

    token_payload: dict[str, Any] = field(
        default_factory=lambda: {"error": "authorization_pending"}
    )
    requests: list[httpx.Request] = field(default_factory=list)

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.path == "/login/oauth/access_token":
            return httpx.Response(200, json=self.token_payload)
        assert request.url.path == "/login/device/code"
        return httpx.Response(
            200,
            json={
                "device_code": DEVICE_CODE,
                "user_code": USER_CODE,
                "verification_uri": "https://github.com/login/device",
                "expires_in": 900,
                "interval": 5,
            },
        )


@dataclass
class _DeviceEnv:
    """Ambiente de teste: app, cliente autenticado e estado do mock."""

    app: FastAPI
    client: httpx.AsyncClient
    vault_key: str | None
    mock: _GitHubMock


async def _login(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/api/v1/auth/login", json={"password": TEST_PASSWORD}
    )
    assert response.status_code == 200


def _build_device_flow(
    application: FastAPI, mock: _GitHubMock, *, enabled: bool
) -> CopilotDeviceFlow:
    """Device flow com transporte mockado (sem rede — QA-002)."""
    pool = application.state.db_pool
    return CopilotDeviceFlow(
        pool,
        repository=ModelRepository(pool),
        audit=application.state.audit_repository,
        vault=application.state.models_vault,
        client_id="test-client-id",
        enabled=enabled,
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(mock.handler)),
    )


@asynccontextmanager
async def _build_env(
    settings: Settings,
    *,
    device_flow_enabled: bool,
    with_vault: bool,
) -> AsyncIterator[_DeviceEnv]:
    """Contexto do app com o device flow injetado (antes do lifespan)."""
    key = Fernet.generate_key().decode("utf-8") if with_vault else None
    app_settings = settings.model_copy(
        update={
            "models_credential_key": key,
            "inference_allow_non_loopback": True,
            "copilot_device_flow_enabled": device_flow_enabled,
            "copilot_github_client_id": "test-client-id",
        }
    )
    application = create_app(app_settings)
    mock = _GitHubMock()
    application.state.copilot_device_flow = _build_device_flow(
        application, mock, enabled=device_flow_enabled
    )
    async with lifespan_app(application) as app:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://test"
        ) as client:
            await _login(client)
            yield _DeviceEnv(app, client, key, mock)


async def _create_copilot_model(client: httpx.AsyncClient) -> UUID:
    name = f"copilot-int-{uuid4().hex[:8]}"
    response = await client.post(
        "/api/v1/models",
        json={"name": name, "base_url": COPILOT_BASE_URL, "provider": "copilot"},
    )
    assert response.status_code == 201, response.text
    return UUID(response.json()["id"])


async def _delete_model(client: httpx.AsyncClient, model_id: UUID) -> None:
    response = await client.delete(f"/api/v1/models/{model_id}")
    assert response.status_code in (204, 404), response.text


async def _audit_entries(
    pool: DatabasePool, action: str
) -> list[dict[str, Any]]:
    """Entradas de auditoria de uma ação (payload desserializado)."""
    async with pool.connection() as conn:
        rows = await conn.fetch(
            "SELECT actor, action, target, payload FROM audit_logs"
            " WHERE action = $1 ORDER BY created_at",
            action,
        )
    return [dict(row) for row in rows]


@pytest_asyncio.fixture
async def env(
    settings: Settings,
) -> AsyncIterator[_DeviceEnv]:
    """App com device flow habilitado, vault configurado e GitHub mockado."""
    async with _build_env(
        settings, device_flow_enabled=True, with_vault=True
    ) as environment:
        yield environment


@pytest_asyncio.fixture
async def disabled_env(
    settings: Settings,
) -> AsyncIterator[_DeviceEnv]:
    """App com device flow **desligado** (default fail-closed — AC-097)."""
    async with _build_env(
        settings, device_flow_enabled=False, with_vault=True
    ) as environment:
        yield environment


@pytest_asyncio.fixture
async def no_vault_env(
    settings: Settings,
) -> AsyncIterator[_DeviceEnv]:
    """App sem ``HANNA_MODELS_CREDENTIAL_KEY`` (QA-004)."""
    async with _build_env(
        settings, device_flow_enabled=True, with_vault=False
    ) as environment:
        yield environment


class TestGating:
    """Fail-closed do opt-in dedicado (AC-097)."""

    async def test_disabled_device_flow_is_rejected(
        self, disabled_env: _DeviceEnv
    ) -> None:
        model_id = await _create_copilot_model(disabled_env.client)
        try:
            response = await disabled_env.client.post(
                "/api/v1/models/copilot/connect", json={"model_id": str(model_id)}
            )
            assert response.status_code == 403, response.text
            body = response.json()
            assert body["error"] == "device_flow_disabled"
            # Nenhuma requisição ao GitHub (fail-closed antes do egress).
            assert disabled_env.mock.requests == []
        finally:
            await _delete_model(disabled_env.client, model_id)


class TestConnect:
    """Início da conexão (QA-002/QA-003)."""

    async def test_connect_returns_device_code(self, env: _DeviceEnv) -> None:
        model_id = await _create_copilot_model(env.client)
        try:
            response = await env.client.post(
                "/api/v1/models/copilot/connect", json={"model_id": str(model_id)}
            )
            assert response.status_code == 200, response.text
            body = response.json()
            assert body["model_id"] == str(model_id)
            assert body["user_code"] == USER_CODE
            assert body["verification_uri"] == "https://github.com/login/device"
            assert body["interval"] == 5
            assert body["expires_in"] > 0
            # Nenhum campo de token/segredo na resposta (RNF-019).
            assert "access_token" not in body
            assert "device_code" not in body
        finally:
            await _delete_model(env.client, model_id)

    async def test_connect_rejects_non_copilot_model(self, env: _DeviceEnv) -> None:
        name = f"generic-int-{uuid4().hex[:8]}"
        response = await env.client.post(
            "/api/v1/models",
            json={"name": name, "base_url": "http://127.0.0.1:8080/v1"},
        )
        assert response.status_code == 201, response.text
        model_id = response.json()["id"]
        try:
            connect = await env.client.post(
                "/api/v1/models/copilot/connect", json={"model_id": model_id}
            )
            assert connect.status_code == 400, connect.text
            assert connect.json()["error"] == "model_not_copilot"
        finally:
            await _delete_model(env.client, UUID(model_id))

    async def test_connect_unknown_model_is_404(self, env: _DeviceEnv) -> None:
        response = await env.client.post(
            "/api/v1/models/copilot/connect", json={"model_id": str(uuid4())}
        )
        assert response.status_code == 404, response.text


class TestConnectionPoll:
    """Estados do poll e persistência do token (QA-002/QA-003)."""

    async def test_poll_without_pending_is_404(self, env: _DeviceEnv) -> None:
        response = await env.client.get("/api/v1/models/copilot/connection")
        assert response.status_code == 404, response.text
        assert response.json()["error"] == "no_pending_connection"

    async def test_full_flow_persists_encrypted_token(
        self, env: _DeviceEnv, pool: DatabasePool
    ) -> None:
        model_id = await _create_copilot_model(env.client)
        try:
            connect = await env.client.post(
                "/api/v1/models/copilot/connect", json={"model_id": str(model_id)}
            )
            assert connect.status_code == 200, connect.text

            # Poll pendente (grant ainda não autorizado).
            pending = await env.client.get("/api/v1/models/copilot/connection")
            assert pending.status_code == 200, pending.text
            assert pending.json()["state"] == "pending"
            assert pending.json()["user_code"] == USER_CODE

            # GitHub autoriza; poll persiste o token.
            env.mock.token_payload = {
                "access_token": GITHUB_TOKEN,
                "token_type": "bearer",
                "expires_in": 28800,
            }
            authorized = await env.client.get(
                "/api/v1/models/copilot/connection"
            )
            assert authorized.status_code == 200, authorized.text
            body = authorized.json()
            assert body["state"] == "authorized"
            assert body["github_token_expires_at"] is not None
            # A resposta NUNCA contém o token (RNF-019).
            assert GITHUB_TOKEN not in json.dumps(body)

            # Token persistido CRIPTOGRAFADO na linha do modelo (QA-003).
            async with pool.connection() as conn:
                row = await conn.fetchrow(
                    "SELECT github_token_encrypted FROM inference_models"
                    " WHERE id = $1",
                    model_id,
                )
            assert row is not None
            encrypted = row["github_token_encrypted"]
            assert encrypted is not None
            assert GITHUB_TOKEN not in encrypted
            vault = SecretVault(
                env.vault_key,
                env_var="HANNA_MODELS_CREDENTIAL_KEY",
                label="test",
            )
            assert vault.decrypt(encrypted) == GITHUB_TOKEN

            # A superfície pública expõe apenas ``has_github_token``.
            listed = await env.client.get(f"/api/v1/models/{model_id}")
            assert listed.status_code == 200, listed.text
            detail = listed.json()
            assert detail["has_github_token"] is True
            assert GITHUB_TOKEN not in json.dumps(detail)

            # Auditoria registra as ações SEM o token (RNF-019).
            started = await _audit_entries(pool, COPILOT_CONNECT_STARTED_ACTION)
            assert len(started) >= 1
            assert GITHUB_TOKEN not in json.dumps(started)
            authorized_entries = await _audit_entries(
                pool, COPILOT_CONNECTION_AUTHORIZED_ACTION
            )
            assert len(authorized_entries) >= 1
            assert GITHUB_TOKEN not in json.dumps(authorized_entries)

            # Requisições ao GitHub levaram client_id público e escopo
            # mínimo — sem client secret (plano §1.4).
            bodies = [r.content.decode() for r in env.mock.requests]
            assert any("client-id" in b for b in bodies)
            assert not any("client_secret" in b for b in bodies)
        finally:
            await _delete_model(env.client, model_id)

    async def test_expired_pending_requires_restart(self, env: _DeviceEnv) -> None:
        """QA-002: expiração consome o pendente; UI reinicia em /models."""
        model_id = await _create_copilot_model(env.client)
        try:
            connect = await env.client.post(
                "/api/v1/models/copilot/connect", json={"model_id": str(model_id)}
            )
            assert connect.status_code == 200, connect.text
            env.mock.token_payload = {"error": "expired_token"}
            expired = await env.client.get("/api/v1/models/copilot/connection")
            assert expired.status_code == 200, expired.text
            assert expired.json()["state"] == "expired"
            again = await env.client.get("/api/v1/models/copilot/connection")
            assert again.status_code == 404, again.text
            assert again.json()["error"] == "no_pending_connection"
        finally:
            await _delete_model(env.client, model_id)


class TestVaultFailClosed:
    """QA-004/RNF-019: sem chave do vault não há persistência insegura."""

    async def test_authorized_without_vault_key_is_rejected(
        self, no_vault_env: _DeviceEnv, pool: DatabasePool
    ) -> None:
        model_id = await _create_copilot_model(no_vault_env.client)
        try:
            connect = await no_vault_env.client.post(
                "/api/v1/models/copilot/connect",
                json={"model_id": str(model_id)},
            )
            assert connect.status_code == 200, connect.text
            no_vault_env.mock.token_payload = {
                "access_token": GITHUB_TOKEN,
                "token_type": "bearer",
            }
            poll = await no_vault_env.client.get(
                "/api/v1/models/copilot/connection"
            )
            assert poll.status_code == 400, poll.text
            assert poll.json()["error"] == "credential_key_required"
            # Nada persistido (nem texto claro nem criptografado).
            async with pool.connection() as conn:
                row = await conn.fetchrow(
                    "SELECT github_token_encrypted FROM inference_models"
                    " WHERE id = $1",
                    model_id,
                )
            assert row is not None
            assert row["github_token_encrypted"] is None
        finally:
            await _delete_model(no_vault_env.client, model_id)