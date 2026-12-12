"""Testes de integração: seleção de modelo por conversa (Marco 6).

SDD: REQ-075, REQ-079, RN-033, AC-089, AC-090

O turno resolve o cliente pelo modelo da conversa via
:class:`~hanna.inference.factory.ModelClientFactory`:

- conversa **sem seleção** (``model_id IS NULL`` — inclusive as
  existentes) usa o modelo padrão (REQ-075/AC-090);
- conversa **com seleção** usa o modelo escolhido (RN-033/AC-089);
- turnos repetidos no mesmo modelo reusam o cliente em cache (LRU).

A inferência é simulada por ``httpx.MockTransport`` (transporte do
``InferenceClient`` da fábrica — sem rede); o banco é o real via
testcontainers (padrão ``python-pytest.md`` §4). O fluxo segue o padrão
de ``test_chat_flow``: mensagem pelo POST → payload do job → ``run``.
"""

# SDD: REQ-075, RN-033, AC-089, AC-090
from collections.abc import Sequence
from typing import Any
from uuid import UUID

import httpx
from fastapi import FastAPI

from hanna.features.activities.repository import ActivityRepository, AuditLogRepository
from hanna.features.activities.service import ActivityService
from hanna.features.chat.service import AssistantTurnRunner
from hanna.features.conversations.repository import (
    ConversationRepository,
    MessageRepository,
)
from hanna.features.conversations.service import (
    ASSISTANT_TURN_JOB_KIND,
    ConversationService,
)
from hanna.features.jobs.repository import JobRepository
from hanna.features.jobs.service import JobService
from hanna.features.memory.repository import MemoryRepository
from hanna.features.memory.service import MemoryService
from hanna.inference.client import InferenceClient
from hanna.inference.embeddings import EMBEDDING_DIMENSION
from hanna.inference.factory import ModelClientFactory
from hanna.shared.db import DatabasePool
from hanna.shared.vault import SecretVault
from tests.conftest import TEST_PASSWORD

LOOPBACK_INFERENCE_URL = "http://127.0.0.1:8080/v1"
SELECTED_MODEL_NAME = "modelo-selecionado"


class ConstantEmbeddings:
    """Embeddings determinísticos (vetor constante) para testes rápidos."""

    async def embed(self, text: str) -> list[float]:
        return [0.5] * EMBEDDING_DIMENSION

    async def embed_many(self, texts: Sequence[str]) -> list[list[float]]:
        return [[0.5] * EMBEDDING_DIMENSION for _ in texts]


async def _login(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/api/v1/auth/login", json={"password": TEST_PASSWORD}
    )
    assert response.status_code == 200


async def _create_conversation(
    client: httpx.AsyncClient, pool: DatabasePool, *, model_id: UUID | None = None
) -> UUID:
    response = await client.post("/api/v1/conversations", json={"title": ""})
    assert response.status_code == 201
    conversation_id = UUID(response.json()["id"])
    if model_id is not None:
        async with pool.connection() as conn:
            await conn.execute(
                "UPDATE conversations SET model_id = $2 WHERE id = $1",
                conversation_id,
                model_id,
            )
    return conversation_id


def _sse_response() -> httpx.Response:
    return httpx.Response(
        200,
        content=(
            b'data: {"choices":[{"delta":{"content":"resposta"}}]}\n\n'
            b"data: [DONE]\n\n"
        ),
        headers={"Content-Type": "text/event-stream"},
    )


def _build_factory(
    pool: DatabasePool, captured: list[dict[str, Any]]
) -> ModelClientFactory:
    """Fábrica com seam de cliente: captura o modelo resolvido por turno."""

    def client_factory(base_url: str, **kwargs: object) -> InferenceClient:
        captured.append(
            {
                "base_url": base_url,
                "model": kwargs.get("model"),
                "adapter": type(kwargs.get("adapter")).__name__,
            }
        )
        return InferenceClient(
            LOOPBACK_INFERENCE_URL,
            model=str(kwargs.get("model", "m")),
            max_retries=0,
            retry_base_seconds=0.0,
            transport=httpx.MockTransport(lambda request: _sse_response()),
        )

    return ModelClientFactory(
        pool,
        vault=SecretVault(
            None,
            env_var="HANNA_MODELS_CREDENTIAL_KEY",
            label="credencial do modelo",
        ),
        client_factory=client_factory,
    )


def _build_turn_runner(
    pool: DatabasePool,
    audit_repository: AuditLogRepository,
    inference: InferenceClient,
    factory: ModelClientFactory,
) -> AssistantTurnRunner:
    memories = MemoryService(
        pool, MemoryRepository(pool), ConstantEmbeddings()  # type: ignore[arg-type]
    )
    conversations = ConversationService(
        pool,
        ConversationRepository(pool),
        MessageRepository(pool),
        JobService(pool, JobRepository(pool), audit_repository),
        memories,
    )
    return AssistantTurnRunner(
        pool,
        conversations,
        inference,
        ActivityService(ActivityRepository(pool)),
        model_resolver=factory,
    )


async def _latest_turn_job(
    pool: DatabasePool, conversation_id: UUID
) -> dict[str, Any]:
    """Payload do job ``assistant_turn`` mais recente da conversa."""
    async with pool.connection() as conn:
        row = await conn.fetchrow(
            "SELECT payload FROM jobs WHERE kind = $1 "
            "AND payload->>'conversation_id' = $2 "
            "ORDER BY created_at DESC LIMIT 1",
            ASSISTANT_TURN_JOB_KIND,
            str(conversation_id),
        )
    assert row is not None
    return dict(row["payload"])


async def _default_model_name(pool: DatabasePool) -> str:
    async with pool.connection() as conn:
        row = await conn.fetchrow(
            "SELECT name FROM inference_models WHERE is_default LIMIT 1"
        )
    assert row is not None
    return str(row["name"])


async def _send_message(
    client: httpx.AsyncClient, conversation_id: UUID, content: str
) -> None:
    response = await client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        json={"content": content},
    )
    assert response.status_code == 201


def _placeholder_inference() -> InferenceClient:
    """Cliente de ambiente "não usado": o resolver da fábrica o substitui."""
    return InferenceClient(
        LOOPBACK_INFERENCE_URL,
        model="nao-usado",
        max_retries=0,
        retry_base_seconds=0.0,
        transport=httpx.MockTransport(lambda request: _sse_response()),
    )


class TestChatModelSelectionFlow:
    """Turno usa o modelo da conversa (RN-033) com fallback ao padrão."""

    # SDD: REQ-075, AC-090 (sem seleção → modelo padrão)
    async def test_conversation_without_selection_uses_default_model(
        self,
        app: FastAPI,
        client: httpx.AsyncClient,
        pool: DatabasePool,
    ) -> None:
        await _login(client)
        conversation_id = await _create_conversation(client, pool)
        expected = await _default_model_name(pool)

        captured: list[dict[str, Any]] = []
        factory = _build_factory(pool, captured)
        runner = _build_turn_runner(
            pool, app.state.audit_repository, _placeholder_inference(), factory
        )

        await _send_message(client, conversation_id, "Olá!")
        payload = await _latest_turn_job(pool, conversation_id)
        await runner.run(payload)

        assert len(captured) == 1
        assert captured[0]["model"] == expected
        assert captured[0]["adapter"] == "OpenAICompatibleAdapter"
        assert captured[0]["base_url"] == LOOPBACK_INFERENCE_URL

    # SDD: REQ-075, RN-033, AC-089 (seleção → modelo escolhido)
    async def test_conversation_selection_uses_selected_model(
        self,
        app: FastAPI,
        client: httpx.AsyncClient,
        pool: DatabasePool,
    ) -> None:
        await _login(client)
        async with pool.connection() as conn:
            selected = await conn.fetchrow(
                "INSERT INTO inference_models"
                " (name, display_name, protocol, provider, base_url,"
                "  is_default)"
                " VALUES ($1, $2, 'openai_compatible', 'generic', $3, FALSE)"
                " RETURNING id",
                SELECTED_MODEL_NAME,
                SELECTED_MODEL_NAME,
                LOOPBACK_INFERENCE_URL,
            )
        assert selected is not None
        selected_id = UUID(str(selected["id"]))

        conversation_id = await _create_conversation(
            client, pool, model_id=selected_id
        )

        captured: list[dict[str, Any]] = []
        factory = _build_factory(pool, captured)
        runner = _build_turn_runner(
            pool, app.state.audit_repository, _placeholder_inference(), factory
        )

        await _send_message(client, conversation_id, "Olá!")
        payload = await _latest_turn_job(pool, conversation_id)
        await runner.run(payload)

        assert len(captured) == 1
        assert captured[0]["model"] == SELECTED_MODEL_NAME
        # Resposta persistida no fluxo normal (mensagem do assistente).
        async with pool.connection() as conn:
            row = await conn.fetchrow(
                "SELECT content FROM messages"
                " WHERE conversation_id = $1 AND role = 'assistant'"
                " ORDER BY created_at DESC LIMIT 1",
                conversation_id,
            )
        assert row is not None
        assert "resposta" in str(row["content"])

    # SDD: RN-033 (cache: dois turnos no mesmo modelo reusam o cliente)
    async def test_repeated_turns_reuse_cached_client(
        self,
        app: FastAPI,
        client: httpx.AsyncClient,
        pool: DatabasePool,
    ) -> None:
        await _login(client)
        conversation_id = await _create_conversation(client, pool)

        built: list[InferenceClient] = []

        def client_factory(base_url: str, **kwargs: object) -> InferenceClient:
            client_obj = InferenceClient(
                base_url,
                model=str(kwargs.get("model", "m")),
                max_retries=0,
                retry_base_seconds=0.0,
                transport=httpx.MockTransport(lambda request: _sse_response()),
            )
            built.append(client_obj)
            return client_obj

        factory = ModelClientFactory(
            pool,
            vault=SecretVault(
                None,
                env_var="HANNA_MODELS_CREDENTIAL_KEY",
                label="credencial do modelo",
            ),
            client_factory=client_factory,
        )
        runner = _build_turn_runner(
            pool, app.state.audit_repository, _placeholder_inference(), factory
        )

        for _ in range(2):
            await _send_message(client, conversation_id, "Olá!")
            payload = await _latest_turn_job(pool, conversation_id)
            await runner.run(payload)

        assert len(built) == 1  # segundo turno reusou o cliente em cache
        await factory.aclose()
