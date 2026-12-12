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
import json
from collections.abc import AsyncIterator, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi import FastAPI

from hanna.features.activities.repository import ActivityRepository, AuditLogRepository
from hanna.features.activities.service import ActivityService
from hanna.features.agents.repository import AgentRepository
from hanna.features.approvals.repository import ApprovalRequestRepository
from hanna.features.approvals.service import ApprovalService
from hanna.features.chat.proposals import (
    CHAT_PROPOSAL_OPERATION,
    CHAT_PROPOSAL_TTL,
    ProposalDetector,
)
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
from hanna.features.permissions.repository import ToolRepository
from hanna.features.permissions.service import (
    AuthorizationDecision,
    PermissionGuard,
    ToolAction,
)
from hanna.inference.adapters import TokenInvalidError
from hanna.inference.client import (
    SYSTEM_PROMPT,
    InferenceClient,
    StreamChunk,
)
from hanna.inference.embeddings import EMBEDDING_DIMENSION
from hanna.inference.factory import ModelClientFactory
from hanna.shared.db import DatabasePool
from hanna.shared.exceptions import PermissionDeniedError
from hanna.shared.security import hash_password
from hanna.shared.vault import SecretVault
from tests.conftest import TEST_PASSWORD

LOOPBACK_INFERENCE_URL = "http://127.0.0.1:8080/v1"
#: Preset Copilot (RN-037/QA-003 — turno autentica com token GitHub).
COPILOT_BASE_URL = "https://api.githubcopilot.com"
COPILOT_TOKEN = "ghu_turno_teste"
COPILOT_VAULT_KEY = Fernet.generate_key().decode("utf-8")
AGENT_NAME = "Agente de Teste"
AGENT_SPECIALTY = "testes de integração"
AGENT_INSTRUCTIONS = "Responda sempre de forma precisa e curta."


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


async def _seed_model(pool: DatabasePool) -> tuple[str, str]:
    """Insere um modelo de teste com nome único; retorna ``(id, nome)``.

    Nomes únicos evitam conflito de ``name`` entre testes (o banco é
    compartilhado na sessão).
    """
    name = f"modelo-selecionado-{uuid4().hex[:8]}"
    async with pool.connection() as conn:
        row = await conn.fetchrow(
            "INSERT INTO inference_models"
            " (name, display_name, protocol, provider, base_url,"
            "  is_default)"
            " VALUES ($1, $2, 'openai_compatible', 'generic', $3, FALSE)"
            " RETURNING id",
            name,
            name,
            LOOPBACK_INFERENCE_URL,
        )
    assert row is not None
    return str(row["id"]), name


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
    pool: DatabasePool,
    captured: list[dict[str, Any]],
    *,
    vault: SecretVault | None = None,
) -> ModelClientFactory:
    """Fábrica com seam de cliente: captura o modelo resolvido por turno."""

    def client_factory(base_url: str, **kwargs: object) -> InferenceClient:
        captured.append(
            {
                "base_url": base_url,
                "model": kwargs.get("model"),
                "adapter": type(kwargs.get("adapter")).__name__,
                "api_key": kwargs.get("api_key"),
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
        vault=vault
        if vault is not None
        else SecretVault(
            None,
            env_var="HANNA_MODELS_CREDENTIAL_KEY",
            label="credencial do modelo",
        ),
        client_factory=client_factory,
    )


async def _seed_copilot_model(
    pool: DatabasePool, *, token_expired: bool
) -> tuple[UUID, str]:
    """Insere modelo Copilot com token GitHub criptografado (QA-003).

    Retorna ``(id, nome)``; o token em claro é ``COPILOT_TOKEN``.
    """
    name = f"copilot-selecionado-{uuid4().hex[:8]}"
    vault = SecretVault(
        COPILOT_VAULT_KEY,
        env_var="HANNA_MODELS_CREDENTIAL_KEY",
        label="credencial do modelo",
    )
    encrypted = vault.encrypt(COPILOT_TOKEN)
    expires_at = (
        datetime.now(UTC) - timedelta(hours=1)
        if token_expired
        else datetime.now(UTC) + timedelta(hours=8)
    )
    async with pool.connection() as conn:
        row = await conn.fetchrow(
            "INSERT INTO inference_models"
            " (name, display_name, protocol, provider, base_url,"
            "  github_token_encrypted, github_token_expires_at,"
            "  is_default)"
            " VALUES ($1, $2, 'openai_compatible', 'copilot', $3, $4, $5,"
            " FALSE)"
            " RETURNING id",
            name,
            name,
            COPILOT_BASE_URL,
            encrypted,
            expires_at,
        )
    assert row is not None
    return UUID(str(row["id"])), name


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
        # Persona por conversa (REQ-077): agente selecionado entra no
        # contexto do turno (RN-035: não altera permissões).
        agents=AgentRepository(pool),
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

    # SDD: REQ-074, RN-033, AC-089 (PATCH persiste seleção; turno usa o modelo)
    async def test_patch_selection_persists_and_turn_uses_selected_model(
        self,
        app: FastAPI,
        client: httpx.AsyncClient,
        pool: DatabasePool,
    ) -> None:
        await _login(client)
        selected_id, selected_name = await _seed_model(pool)

        conversation_id = await _create_conversation(client, pool)

        # PATCH de seleção persiste na conversa (REQ-074/AC-089).
        patched = await client.patch(
            f"/api/v1/conversations/{conversation_id}",
            json={"model_id": selected_id},
        )
        assert patched.status_code == 200
        assert patched.json()["model_id"] == selected_id
        # Sobrevive a reload (GET reflete a seleção).
        fetched = await client.get(f"/api/v1/conversations/{conversation_id}")
        assert fetched.json()["model_id"] == selected_id

        captured: list[dict[str, Any]] = []
        factory = _build_factory(pool, captured)
        runner = _build_turn_runner(
            pool, app.state.audit_repository, _placeholder_inference(), factory
        )

        await _send_message(client, conversation_id, "Olá!")
        payload = await _latest_turn_job(pool, conversation_id)
        await runner.run(payload)

        assert len(captured) == 1
        assert captured[0]["model"] == selected_name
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

    # SDD: REQ-075, AC-090 (limpar seleção → volta ao modelo padrão)
    async def test_cleared_selection_falls_back_to_default(
        self,
        app: FastAPI,
        client: httpx.AsyncClient,
        pool: DatabasePool,
    ) -> None:
        await _login(client)
        selected_id, _ = await _seed_model(pool)
        conversation_id = await _create_conversation(client, pool)
        patched = await client.patch(
            f"/api/v1/conversations/{conversation_id}",
            json={"model_id": selected_id},
        )
        assert patched.status_code == 200

        # Limpar a seleção (``null``) — REQ-075: volta ao modelo padrão.
        cleared = await client.patch(
            f"/api/v1/conversations/{conversation_id}", json={"model_id": None}
        )
        assert cleared.status_code == 200
        assert cleared.json()["model_id"] is None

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

    # SDD: REQ-074 (validação de existência antes de persistir)
    async def test_patch_unknown_model_is_rejected(
        self,
        app: FastAPI,
        client: httpx.AsyncClient,
        pool: DatabasePool,
    ) -> None:
        await _login(client)
        conversation_id = await _create_conversation(client, pool)
        response = await client.patch(
            f"/api/v1/conversations/{conversation_id}",
            json={"model_id": str(uuid4())},
        )
        assert response.status_code == 404
        assert response.json()["error"] == "model_not_found"

    # SDD: REQ-076 (validação de existência antes de persistir)
    async def test_patch_unknown_agent_is_rejected(
        self,
        app: FastAPI,
        client: httpx.AsyncClient,
        pool: DatabasePool,
    ) -> None:
        await _login(client)
        conversation_id = await _create_conversation(client, pool)
        response = await client.patch(
            f"/api/v1/conversations/{conversation_id}",
            json={"agent_id": str(uuid4())},
        )
        assert response.status_code == 404
        assert response.json()["error"] == "agent_not_found"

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


# ---------------------------------------------------------------------------
# Persona (REQ-077/AC-091) e neutralidade da guarda (RN-035/AC-092)
# ---------------------------------------------------------------------------


def _expected_persona_prompt() -> str:
    """Prompt esperado da persona (padrão de ``agents/runner.py``)."""
    return (
        f"Você é {AGENT_NAME}, um agente com especialidade em "
        f"{AGENT_SPECIALTY}.\n{AGENT_INSTRUCTIONS}"
    )


def _build_capturing_factory(
    pool: DatabasePool, captured_requests: list[dict[str, Any]]
) -> ModelClientFactory:
    """Fábrica cujo cliente captura o corpo das requisições (messages)."""

    def handler(request: httpx.Request) -> httpx.Response:
        captured_requests.append(json.loads(request.content))
        return _sse_response()

    def client_factory(base_url: str, **kwargs: object) -> InferenceClient:
        return InferenceClient(
            LOOPBACK_INFERENCE_URL,
            model=str(kwargs.get("model", "m")),
            max_retries=0,
            retry_base_seconds=0.0,
            transport=httpx.MockTransport(handler),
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


async def _seed_agent(pool: DatabasePool) -> UUID:
    """Insere um agente de teste e retorna seu id."""
    async with pool.connection() as conn:
        row = await conn.fetchrow(
            "INSERT INTO agents (name, specialty, instructions)"
            " VALUES ($1, $2, $3) RETURNING id",
            AGENT_NAME,
            AGENT_SPECIALTY,
            AGENT_INSTRUCTIONS,
        )
    assert row is not None
    return UUID(str(row["id"]))


class TestConversationPersona:
    """Persona do agente molda o prompt; sem agente, comportamento atual."""

    # SDD: REQ-076, REQ-077, AC-091 (persona persiste e molda o turno)
    async def test_selected_agent_persona_shapes_prompt(
        self,
        app: FastAPI,
        client: httpx.AsyncClient,
        pool: DatabasePool,
    ) -> None:
        await _login(client)
        agent_id = await _seed_agent(pool)
        conversation_id = await _create_conversation(client, pool)

        patched = await client.patch(
            f"/api/v1/conversations/{conversation_id}",
            json={"agent_id": str(agent_id)},
        )
        assert patched.status_code == 200
        assert patched.json()["agent_id"] == str(agent_id)

        captured_requests: list[dict[str, Any]] = []
        factory = _build_capturing_factory(pool, captured_requests)
        runner = _build_turn_runner(
            pool, app.state.audit_repository, _placeholder_inference(), factory
        )

        await _send_message(client, conversation_id, "Olá!")
        payload = await _latest_turn_job(pool, conversation_id)
        await runner.run(payload)

        assert captured_requests, "turno não gerou requisição de inferência"
        messages = captured_requests[-1]["messages"]
        assert messages[0] == {
            "role": "system",
            "content": _expected_persona_prompt(),
        }

    # SDD: REQ-077, AC-091 (sem agente → comportamento idêntico ao atual)
    async def test_without_agent_prompt_unchanged(
        self,
        app: FastAPI,
        client: httpx.AsyncClient,
        pool: DatabasePool,
    ) -> None:
        await _login(client)
        conversation_id = await _create_conversation(client, pool)

        captured_requests: list[dict[str, Any]] = []
        factory = _build_capturing_factory(pool, captured_requests)
        runner = _build_turn_runner(
            pool, app.state.audit_repository, _placeholder_inference(), factory
        )

        await _send_message(client, conversation_id, "Olá!")
        payload = await _latest_turn_job(pool, conversation_id)
        await runner.run(payload)

        assert captured_requests, "turno não gerou requisição de inferência"
        messages = captured_requests[-1]["messages"]
        assert messages[0] == {"role": "system", "content": SYSTEM_PROMPT}

    # SDD: REQ-076/077 (limpar persona restaura o comportamento atual)
    async def test_cleared_agent_restores_default_prompt(
        self,
        app: FastAPI,
        client: httpx.AsyncClient,
        pool: DatabasePool,
    ) -> None:
        await _login(client)
        agent_id = await _seed_agent(pool)
        conversation_id = await _create_conversation(client, pool)
        patched = await client.patch(
            f"/api/v1/conversations/{conversation_id}",
            json={"agent_id": str(agent_id)},
        )
        assert patched.status_code == 200
        cleared = await client.patch(
            f"/api/v1/conversations/{conversation_id}", json={"agent_id": None}
        )
        assert cleared.status_code == 200
        assert cleared.json()["agent_id"] is None

        captured_requests: list[dict[str, Any]] = []
        factory = _build_capturing_factory(pool, captured_requests)
        runner = _build_turn_runner(
            pool, app.state.audit_repository, _placeholder_inference(), factory
        )
        await _send_message(client, conversation_id, "Olá!")
        payload = await _latest_turn_job(pool, conversation_id)
        await runner.run(payload)

        assert captured_requests, "turno não gerou requisição de inferência"
        messages = captured_requests[-1]["messages"]
        assert messages[0] == {"role": "system", "content": SYSTEM_PROMPT}


class _FakeDetectionInference:
    """InferenceClient fake: resposta de detecção determinística."""

    def __init__(self, response: str) -> None:
        self._response = response

    async def stream(
        self, messages: list[dict[str, str]], **kwargs: object
    ) -> AsyncIterator[Any]:
        yield StreamChunk(text=self._response)


class _RecordingGuard(PermissionGuard):
    """Guarda que registra as ações e sempre nega (fora da allowlist)."""

    def __init__(self) -> None:
        self.calls: list[ToolAction] = []

    async def authorize(self, action: ToolAction) -> AuthorizationDecision:
        self.calls.append(action)
        raise PermissionDeniedError("Tool is not in the allowlist")


async def _user_id(pool: DatabasePool) -> UUID:
    async with pool.connection() as conn:
        user_id = await conn.fetchval("SELECT id FROM users LIMIT 1")
        if user_id is None:
            user_id = await conn.fetchval(
                "INSERT INTO users (username, password_hash)"
                " VALUES ('seed-model-selection', $1) RETURNING id",
                hash_password(TEST_PASSWORD),
            )
    return UUID(str(user_id))


async def _seed_conversation_with_turn(
    pool: DatabasePool,
) -> tuple[UUID, UUID]:
    """Cria conversa + turno (mensagem do usuário + resposta da assistente)."""
    conversations = ConversationRepository(pool)
    user_id = await _user_id(pool)
    conversation = await conversations.create(user_id=user_id, title="Teste RN-035")
    messages = MessageRepository(pool)
    async with pool.transaction() as conn:
        await messages.create(
            conn,
            conversation_id=conversation.id,
            role="user",
            content="Pode usar a ferramenta externa para isso?",
        )
        assistant_message = await messages.create(
            conn,
            conversation_id=conversation.id,
            role="assistant",
            content="Claro — posso chamar a ferramenta externa.",
        )
    return conversation.id, assistant_message.id


async def _seed_external_tool(pool: DatabasePool) -> UUID:
    """Insere servidor MCP + ferramenta importada; retorna o id da tool."""
    async with pool.connection() as conn:
        server = await conn.fetchrow(
            "INSERT INTO mcp_servers (name, url) VALUES ($1, $2) RETURNING id",
            "mock-rn035",
            "http://127.0.0.1:9/",
        )
        tool = await conn.fetchrow(
            "INSERT INTO tools (name, description, enabled, mcp_server_id,"
            "  external_name)"
            " VALUES ($1, 'ferramenta de busca', TRUE, $2, 'search') RETURNING id",
            "mock__search",
            server["id"],
        )
    assert tool is not None
    return UUID(str(tool["id"]))


class TestPersonaDoesNotChangePermissions:
    """RN-035/AC-092: a persona não altera permissões nem propostas."""

    # SDD: RN-035, AC-092 (guarda invocada igualmente com persona ativa)
    async def test_guard_invoked_identically_with_persona(
        self, pool: DatabasePool
    ) -> None:
        conversation_id, assistant_message_id = (
            await _seed_conversation_with_turn(pool)
        )
        tool_id = await _seed_external_tool(pool)
        agent_id = await _seed_agent(pool)

        response = json.dumps(
            {
                "proposals": [
                    {
                        "action_type": "ferramenta_externa",
                        "params": {"name": "mock__search", "params": {}},
                        "justification": "Usuário pediu a ferramenta.",
                    }
                ]
            }
        )
        audit = AuditLogRepository(pool)
        activity_service = ActivityService(ActivityRepository(pool))
        approvals = ApprovalService(
            ApprovalRequestRepository(pool),
            activity_service,
            audit,
            ttl=CHAT_PROPOSAL_TTL,
        )
        guard = _RecordingGuard()
        detector = ProposalDetector(
            messages=MessageRepository(pool),
            conversations=ConversationService(
                pool,
                ConversationRepository(pool),
                MessageRepository(pool),
                None,  # type: ignore[arg-type] — job_service não usado
                None,  # type: ignore[arg-type] — memória não usada
            ),
            inference=_FakeDetectionInference(response),  # type: ignore[arg-type]
            proposal_approvals=approvals,
            activities=activity_service,
            audit=audit,
            jobs=JobService(pool, JobRepository(pool), audit, retry_base_seconds=0.0),
            tools=ToolRepository(pool),
            permission_guard=guard,
        )
        payload = {
            "conversation_id": str(conversation_id),
            "assistant_message_id": str(assistant_message_id),
        }

        # Run 1: sem persona.
        await detector.run(payload)
        assert len(guard.calls) == 1
        without_persona = guard.calls[0]

        # Run 2: persona ativa na mesma conversa.
        async with pool.connection() as conn:
            await conn.execute(
                "UPDATE conversations SET agent_id = $2 WHERE id = $1",
                conversation_id,
                agent_id,
            )
        await detector.run(payload)
        assert len(guard.calls) == 2
        with_persona = guard.calls[1]

        # A persona não altera a ação submetida à guarda (mesma ferramenta,
        # operação e payload) nem o resultado: negação sem cartão/proposta.
        assert with_persona.tool_id == without_persona.tool_id == tool_id
        assert with_persona.operation == without_persona.operation
        assert with_persona.agent_id == without_persona.agent_id is None
        assert with_persona.payload == without_persona.payload
        assert with_persona.payload is not None
        assert with_persona.payload["action_type"] == "ferramenta_externa"
        # Nada liberado pela persona: nenhuma solicitação de aprovação criada.
        async with pool.connection() as conn:
            count = await conn.fetchval(
                "SELECT COUNT(*) FROM approval_requests"
                " WHERE operation = $1 AND payload->>'conversation_id' = $2",
                CHAT_PROPOSAL_OPERATION,
                str(conversation_id),
            )
        assert count == 0


class TestCopilotTokenLifecycle:
    """RN-037/QA-003: turnos de modelos Copilot autenticam com token GitHub.

    O token vive criptografado na linha do modelo (RNF-019); a fábrica o
    descriptografa como credencial bearer do turno. Expiração local é
    detectada **antes** de qualquer chamada de inferência, com erro claro
    orientando reconectar em ``/models`` (RN-037).
    """

    def _vault(self) -> SecretVault:
        return SecretVault(
            COPILOT_VAULT_KEY,
            env_var="HANNA_MODELS_CREDENTIAL_KEY",
            label="credencial do modelo",
        )

    # SDD: REQ-080, RN-037, QA-003 (token válido autentica o turno)
    async def test_valid_github_token_is_used_as_bearer(
        self,
        app: FastAPI,
        client: httpx.AsyncClient,
        pool: DatabasePool,
    ) -> None:
        await _login(client)
        model_id, model_name = await _seed_copilot_model(
            pool, token_expired=False
        )
        conversation_id = await _create_conversation(
            client, pool, model_id=model_id
        )

        captured: list[dict[str, Any]] = []
        factory = _build_factory(pool, captured, vault=self._vault())
        runner = _build_turn_runner(
            pool, app.state.audit_repository, _placeholder_inference(), factory
        )

        await _send_message(client, conversation_id, "Olá!")
        payload = await _latest_turn_job(pool, conversation_id)
        await runner.run(payload)

        assert len(captured) == 1
        assert captured[0]["model"] == model_name
        # QA-003: o turno autentica com o token GitHub descriptografado.
        assert captured[0]["api_key"] == COPILOT_TOKEN

    # SDD: REQ-080, RN-037 (token expirado → erro claro, sem inference)
    async def test_expired_github_token_blocks_turn(
        self,
        app: FastAPI,
        client: httpx.AsyncClient,
        pool: DatabasePool,
    ) -> None:
        await _login(client)
        model_id, _model_name = await _seed_copilot_model(
            pool, token_expired=True
        )
        conversation_id = await _create_conversation(
            client, pool, model_id=model_id
        )

        captured: list[dict[str, Any]] = []
        factory = _build_factory(pool, captured, vault=self._vault())
        runner = _build_turn_runner(
            pool, app.state.audit_repository, _placeholder_inference(), factory
        )

        await _send_message(client, conversation_id, "Olá!")
        payload = await _latest_turn_job(pool, conversation_id)
        with pytest.raises(TokenInvalidError) as excinfo:
            await runner.run(payload)

        assert excinfo.value.code == "token_invalid"
        # Mensagem orienta reconectar em /models (RN-037).
        assert "/models" in str(excinfo.value)
        # Fail-closed: nenhum cliente de inferência foi criado/usado.
        assert captured == []
