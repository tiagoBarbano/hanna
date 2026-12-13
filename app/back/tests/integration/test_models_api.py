"""Testes de integração do registry de modelos de inferência (Marco 3).

SDD: REQ-072, REQ-073, REQ-078, REQ-079, RN-030, RN-031, RN-032, RN-034,
RNF-017, RNF-019, AC-086, AC-087, AC-088, AC-093, AC-094, AC-095, AC-096,
QA-004, QA-005, QO-002

Usa o banco real via testcontainers (padrão da suíte). A inferência do
teste de conexão é simulada por ``httpx.MockTransport`` injetado na
fábrica de clientes do serviço (seam de teste, padrão do repositório).
"""

# SDD: REQ-072, REQ-073, REQ-078, RN-030, RN-031, RN-032, RN-034, RNF-017
import json
from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID

import asyncpg
import httpx
import pytest_asyncio
from cryptography.fernet import Fernet
from fastapi import FastAPI

from hanna.config.settings import Settings
from hanna.inference.client import InferenceClient
from hanna.main import create_app
from tests.conftest import TEST_PASSWORD, lifespan_app

SEED_MODEL_NAME = "qwen2.5-7b-instruct-q4_k_m"
LOOPBACK_URL = "http://127.0.0.1:8080/v1"


async def _login(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/api/v1/auth/login", json={"password": TEST_PASSWORD}
    )
    assert response.status_code == 200


async def _create_model(
    client: httpx.AsyncClient, name: str, **payload: object
) -> UUID:
    response = await client.post(
        "/api/v1/models", json={"name": name, "base_url": LOOPBACK_URL, **payload}
    )
    assert response.status_code == 201, response.text
    return UUID(response.json()["id"])


async def _find_model(client: httpx.AsyncClient, name: str) -> dict[str, Any] | None:
    listed = await client.get("/api/v1/models")
    assert listed.status_code == 200
    for item in listed.json()["items"]:
        if item["name"] == name:
            return item
    return None


async def _cleanup_model(client: httpx.AsyncClient, model_id: UUID) -> None:
    """Remove um modelo de teste (restaurando o padrão do seed se preciso)."""
    item = await _find_model_by_id(client, model_id)
    if item is None:
        return
    if item["is_default"]:
        await _set_default(client, SEED_MODEL_NAME)
    response = await client.delete(f"/api/v1/models/{model_id}")
    assert response.status_code == 204, response.text


async def _find_model_by_id(
    client: httpx.AsyncClient, model_id: UUID
) -> dict[str, Any] | None:
    listed = await client.get("/api/v1/models")
    for item in listed.json()["items"]:
        if item["id"] == str(model_id):
            return item
    return None


async def _set_default(client: httpx.AsyncClient, name: str) -> None:
    item = await _find_model(client, name)
    assert item is not None, f"modelo {name} não encontrado"
    response = await client.patch(
        f"/api/v1/models/{item['id']}", json={"is_default": True}
    )
    assert response.status_code == 200, response.text


async def _defaults(client: httpx.AsyncClient) -> list[dict[str, Any]]:
    listed = await client.get("/api/v1/models")
    return [item for item in listed.json()["items"] if item["is_default"]]


@pytest_asyncio.fixture
async def vaulted_app(settings: Settings) -> AsyncIterator[FastAPI]:
    """App com ``HANNA_MODELS_CREDENTIAL_KEY`` configurado (QA-004)."""
    key = Fernet.generate_key().decode("utf-8")
    app_settings = settings.model_copy(update={"models_credential_key": key})
    async with lifespan_app(create_app(app_settings)) as application:
        yield application


@pytest_asyncio.fixture
async def optin_app(settings: Settings) -> AsyncIterator[FastAPI]:
    """App com opt-in ``HANNA_INFERENCE_ALLOW_NON_LOOPBACK`` (RN-034)."""
    app_settings = settings.model_copy(update={"inference_allow_non_loopback": True})
    async with lifespan_app(create_app(app_settings)) as application:
        yield application


@pytest_asyncio.fixture
async def vaulted_client(vaulted_app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=vaulted_app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://test"
    ) as async_client:
        await _login(async_client)
        yield async_client


@pytest_asyncio.fixture
async def optin_client(optin_app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=optin_app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://test"
    ) as async_client:
        await _login(async_client)
        yield async_client


class TestModelPresets:
    """Catálogo de presets (REQ-079/AC-096)."""

    # SDD: REQ-079, AC-096
    async def test_list_presets(self, client: httpx.AsyncClient) -> None:
        await _login(client)
        response = await client.get("/api/v1/models/presets")
        assert response.status_code == 200
        body = response.json()
        keys = {item["key"] for item in body["items"]}
        assert keys == {"chatgpt", "claude", "copilot", "qwen_cloud", "qwen_local"}
        assert body["total"] == 5


class TestModelCrud:
    """CRUD do registry (REQ-072/073, AC-086/087)."""

    # SDD: REQ-072, AC-086
    async def test_create_and_list_generic_model(
        self, client: httpx.AsyncClient
    ) -> None:
        await _login(client)
        model_id = await _create_model(client, "modelo-generico-1")
        try:
            fetched = await client.get(f"/api/v1/models/{model_id}")
            assert fetched.status_code == 200
            body = fetched.json()
            assert body["name"] == "modelo-generico-1"
            assert body["display_name"] == "modelo-generico-1"
            assert body["protocol"] == "openai_compatible"
            assert body["provider"] == "generic"
            assert body["base_url"] == LOOPBACK_URL
            assert body["has_api_key"] is False
            assert body["conversation_count"] == 0
            # RNF-019: nenhum campo de segredo na resposta.
            assert "api_key" not in body
            assert "api_key_encrypted" not in body
        finally:
            await _cleanup_model(client, model_id)

    # SDD: REQ-072, AC-086
    async def test_create_duplicate_name_conflict(
        self, client: httpx.AsyncClient
    ) -> None:
        await _login(client)
        model_id = await _create_model(client, "modelo-duplicado")
        try:
            response = await client.post(
                "/api/v1/models",
                json={"name": "modelo-duplicado", "base_url": LOOPBACK_URL},
            )
            assert response.status_code == 409
            assert response.json()["error"] == "duplicate_name"
        finally:
            await _cleanup_model(client, model_id)

    # SDD: REQ-073
    async def test_update_model(self, client: httpx.AsyncClient) -> None:
        await _login(client)
        model_id = await _create_model(client, "modelo-editado")
        try:
            response = await client.patch(
                f"/api/v1/models/{model_id}",
                json={"display_name": "Editado", "base_url": LOOPBACK_URL},
            )
            assert response.status_code == 200
            body = response.json()
            assert body["display_name"] == "Editado"
            assert body["name"] == "modelo-editado"  # imutável
        finally:
            await _cleanup_model(client, model_id)

    # SDD: REQ-078, AC-094
    async def test_delete_non_default_model(self, client: httpx.AsyncClient) -> None:
        await _login(client)
        model_id = await _create_model(client, "modelo-removivel")
        response = await client.delete(f"/api/v1/models/{model_id}")
        assert response.status_code == 204
        assert await _find_model_by_id(client, model_id) is None

    async def test_get_missing_model_404(self, client: httpx.AsyncClient) -> None:
        await _login(client)
        response = await client.get(
            "/api/v1/models/00000000-0000-0000-0000-000000000000"
        )
        assert response.status_code == 404

    async def test_unauthenticated_list_requires_session(
        self, app: FastAPI
    ) -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://test"
        ) as anonymous:
            response = await anonymous.get("/api/v1/models")
            assert response.status_code == 401


class TestDefaultModelInvariants:
    """RN-030/RN-031 — invariants do modelo padrão."""

    # SDD: RN-030, AC-090
    async def test_setting_new_default_clears_previous(
        self, client: httpx.AsyncClient
    ) -> None:
        await _login(client)
        model_id = await _create_model(client, "novo-padrao")
        try:
            assert len(await _defaults(client)) == 1
            response = await client.patch(
                f"/api/v1/models/{model_id}", json={"is_default": True}
            )
            assert response.status_code == 200
            defaults = await _defaults(client)
            assert len(defaults) == 1
            assert defaults[0]["id"] == str(model_id)
        finally:
            await _set_default(client, SEED_MODEL_NAME)
            await _cleanup_model(client, model_id)

    # SDD: RN-031, AC-094
    async def test_delete_default_blocked_while_others_exist(
        self, client: httpx.AsyncClient
    ) -> None:
        await _login(client)
        first = await _create_model(client, "padrao-removivel-1")
        second = await _create_model(client, "padrao-removivel-2")
        try:
            await _set_default(client, "padrao-removivel-1")
            response = await client.delete(f"/api/v1/models/{first}")
            assert response.status_code == 409
            assert response.json()["error"] == "default_model_in_use"
            # Após marcar outro como padrão, a remoção é aceita.
            await _set_default(client, "padrao-removivel-2")
            response = await client.delete(f"/api/v1/models/{first}")
            assert response.status_code == 204
        finally:
            await _set_default(client, SEED_MODEL_NAME)
            await _cleanup_model(client, second)

    # SDD: RN-031, AC-094 — decisão do dono no gate codeReview (achado R-2):
    # o registry deve sempre ter ao menos um modelo; o último não é removível.
    async def test_delete_last_model_blocked(
        self, client: httpx.AsyncClient
    ) -> None:
        await _login(client)
        listed = await client.get("/api/v1/models")
        assert listed.status_code == 200
        # Isola o cenário: remove modelos residuais de outros testes
        # (estado pode/share ser compartilhado entre arquivos da suíte).
        for item in listed.json()["items"]:
            if item["name"] != SEED_MODEL_NAME:
                if item["is_default"]:
                    await _set_default(client, SEED_MODEL_NAME)
                response = await client.delete(f"/api/v1/models/{item['id']}")
                assert response.status_code in (204, 409), response.text
        seed = await _find_model(client, SEED_MODEL_NAME)
        if seed is None:
            # Seed ausente (resíduo de outro teste): recria para isolar.
            await _create_model(client, SEED_MODEL_NAME)
            seed = await _find_model(client, SEED_MODEL_NAME)
        assert seed is not None
        response = await client.delete(f"/api/v1/models/{seed['id']}")
        assert response.status_code == 409
        assert response.json()["error"] == "last_model_in_use"

    # SDD: RN-031
    async def test_cannot_unmark_default_without_substitute(
        self, client: httpx.AsyncClient
    ) -> None:
        await _login(client)
        model_id = await _create_model(client, "unico-padrao-teste")
        try:
            await _set_default(client, "unico-padrao-teste")
            response = await client.patch(
                f"/api/v1/models/{model_id}", json={"is_default": False}
            )
            assert response.status_code == 409
            assert response.json()["error"] == "default_model_required"
        finally:
            await _set_default(client, SEED_MODEL_NAME)
            await _cleanup_model(client, model_id)


class TestEndpointPolicyRN034:
    """RN-034/AC-088 — endpoints respeitam a política de inferência."""

    # SDD: RN-034, AC-088
    async def test_non_loopback_blocked_without_optin(
        self, client: httpx.AsyncClient
    ) -> None:
        await _login(client)
        response = await client.post(
            "/api/v1/models",
            json={"name": "modelo-rede", "base_url": "http://192.168.1.50:8001/v1"},
        )
        assert response.status_code == 400
        assert response.json()["error"] == "non_loopback_endpoint"

    # SDD: RN-034, AC-088
    async def test_non_loopback_allowed_with_optin(
        self, optin_client: httpx.AsyncClient
    ) -> None:
        model_id = await _create_model(
            optin_client, "modelo-rede-optin", base_url="http://192.168.1.50:8001/v1"
        )
        try:
            fetched = await optin_client.get(f"/api/v1/models/{model_id}")
            assert fetched.status_code == 200
        finally:
            await _cleanup_model(optin_client, model_id)


class TestApiKeyVault:
    """QA-004/RNF-017 — chave de API com vault dedicado."""

    # SDD: RNF-017, QA-004
    async def test_api_key_without_vault_key_fails_closed(
        self, client: httpx.AsyncClient
    ) -> None:
        await _login(client)
        response = await client.post(
            "/api/v1/models",
            json={
                "name": "modelo-sem-vault",
                "base_url": LOOPBACK_URL,
                "api_key": "sk-segredo",
            },
        )
        assert response.status_code == 400
        assert response.json()["error"] == "credential_key_required"

    # SDD: REQ-072, RNF-017, RNF-019, AC-087
    async def test_api_key_stored_encrypted_and_never_returned(
        self, vaulted_client: httpx.AsyncClient
    ) -> None:
        model_id = await _create_model(
            vaulted_client, "modelo-com-chave", api_key="sk-supersecret"
        )
        try:
            fetched = await vaulted_client.get(f"/api/v1/models/{model_id}")
            body = fetched.json()
            assert body["has_api_key"] is True
            assert "sk-supersecret" not in fetched.text
            assert "api_key" not in body
        finally:
            await _cleanup_model(vaulted_client, model_id)


class TestModelUsageAndRemoval:
    """REQ-078/RN-032/AC-093 — uso por conversas e remoção segura."""

    async def _insert_conversation(self, dsn: str, model_id: UUID) -> UUID:
        conn = await asyncpg.connect(dsn)
        try:
            row = await conn.fetchrow(
                "INSERT INTO conversations (user_id, title, model_id)"
                " SELECT id, 'Conversa de teste', $1 FROM users LIMIT 1"
                " RETURNING id",
                model_id,
            )
            return UUID(str(row["id"]))
        finally:
            await conn.close()

    # SDD: REQ-078, RN-032, AC-093, QA-005
    async def test_usage_and_reassignment_on_delete(
        self, client: httpx.AsyncClient, settings: Settings
    ) -> None:
        await _login(client)
        model_id = await _create_model(client, "modelo-em-uso")
        conversation_id = await self._insert_conversation(
            settings.database_url, model_id
        )
        try:
            # QA-005: contagem na listagem + endpoint de uso.
            listed = await client.get("/api/v1/models")
            item = next(
                i for i in listed.json()["items"] if i["id"] == str(model_id)
            )
            assert item["conversation_count"] == 1
            usage = await client.get(f"/api/v1/models/{model_id}/usage")
            assert usage.status_code == 200
            assert usage.json()["total"] == 1
            assert usage.json()["items"][0]["conversation_id"] == str(conversation_id)

            # RN-032: remoção realoca a conversa para o padrão (mesma
            # transação — nenhuma mensagem perdida).
            response = await client.delete(f"/api/v1/models/{model_id}")
            assert response.status_code == 204

            conn = await asyncpg.connect(settings.database_url)
            try:
                row = await conn.fetchrow(
                    "SELECT model_id FROM conversations WHERE id = $1",
                    conversation_id,
                )
                defaults = await _defaults(client)
                assert row["model_id"] is not None
                assert str(row["model_id"]) == defaults[0]["id"]
            finally:
                await conn.close()
        finally:
            conn = await asyncpg.connect(settings.database_url)
            try:
                await conn.execute(
                    "DELETE FROM conversations WHERE id = $1", conversation_id
                )
            finally:
                await conn.close()
            await _cleanup_model(client, model_id)


class TestConnectionTesting:
    """QO-002 — teste de conexão com geração mínima auditada."""

    # SDD: QO-002, AC-095
    async def test_connection_success(self, client: httpx.AsyncClient) -> None:
        await _login(client)
        model_id = await _create_model(client, "modelo-testavel")
        try:
            # Seam de teste: fábrica de clientes com MockTransport (a
            # produção usa rede real).
            app = client._transport.app  # type: ignore[attr-defined]
            service = app.state.models_service

            def handler(request: httpx.Request) -> httpx.Response:
                payload = json.loads(request.content)
                assert payload.get("max_tokens") == 1
                return httpx.Response(
                    200, json={"choices": [{"message": {"content": "pong"}}]}
                )

            service._client_factory = lambda *args, **kwargs: InferenceClient(  # noqa: ARG005
                **{
                    "base_url": LOOPBACK_URL,
                    "model": "modelo-testavel",
                    "max_retries": 0,
                    "retry_base_seconds": 0.0,
                    "transport": httpx.MockTransport(handler),
                }
            )

            response = await client.post(f"/api/v1/models/{model_id}/test")
            assert response.status_code == 200
            body = response.json()
            assert body["ok"] is True
            assert body["latency_ms"] is not None
        finally:
            await _cleanup_model(client, model_id)

    # SDD: QO-002, AC-095
    async def test_connection_failure_is_reported_not_raised(
        self, client: httpx.AsyncClient
    ) -> None:
        await _login(client)
        model_id = await _create_model(client, "modelo-inacessivel")
        try:
            # Porta fechada → falha de transporte informada como ok=False
            # (o teste informa, não derruba a API).
            response = await client.post(f"/api/v1/models/{model_id}/test")
            assert response.status_code == 200
            body = response.json()
            assert body["ok"] is False
            assert body["detail"]
        finally:
            await _cleanup_model(client, model_id)

    # SDD: QO-002, RNF-017
    async def test_connection_error_does_not_leak_api_key(
        self, vaulted_client: httpx.AsyncClient
    ) -> None:
        model_id = await _create_model(
            vaulted_client, "modelo-erro-segredo", api_key="sk-vazando"
        )
        try:
            app = vaulted_client._transport.app  # type: ignore[attr-defined]
            service = app.state.models_service

            def handler(request: httpx.Request) -> httpx.Response:
                # O provedor "eco" a chave no corpo do erro (simulando
                # vazamento); a resposta do teste não pode conter o segredo.
                return httpx.Response(
                    401, json={"error": "invalid key sk-vazando"}
                )

            service._client_factory = lambda *args, **kwargs: InferenceClient(
                **{
                    "base_url": LOOPBACK_URL,
                    "model": "modelo-erro-segredo",
                    "max_retries": 0,
                    "retry_base_seconds": 0.0,
                    "transport": httpx.MockTransport(handler),
                }
            )

            response = await vaulted_client.post(
                f"/api/v1/models/{model_id}/test"
            )
            assert response.status_code == 200
            body = response.json()
            assert body["ok"] is False
            assert "sk-vazando" not in response.text
        finally:
            await _cleanup_model(vaulted_client, model_id)
