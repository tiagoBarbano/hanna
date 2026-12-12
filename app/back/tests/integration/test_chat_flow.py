"""Testes de integração do fluxo de chat (passo 7).

``test_chat_send_and_receive`` (AC-002): envio pelo POST, turno executado
pelo handler do worker e resposta recebida via SSE + persistida no banco.
``test_turn_uses_local_inference`` (AC-003): o turno é resolvido
exclusivamente pelo ``InferenceClient`` apontando para o endpoint local.
``test_context_recovery_from_history`` (AC-004): a montagem de contexto
recupera histórico da conversa e memória aplicável.

A inferência é simulada por ``httpx.MockTransport`` (transporte do próprio
``InferenceClient`` — sem rede); o restante usa o banco real via
testcontainers (padrão ``python-pytest.md`` §4). Os embeddings desses
testes são constantes/determinísticos; a semântica real é coberta por
``test_memory_semantic_search`` (AC-005).
"""

# SDD: REQ-002, REQ-003, REQ-004, AC-002, AC-003, AC-004
import asyncio
import contextlib
import json
from collections.abc import AsyncIterator, Sequence
from typing import Any
from uuid import UUID

import httpx
import pytest_asyncio
import uvicorn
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
from hanna.shared.db import DatabasePool
from hanna.worker.poller import Poller
from tests.conftest import TEST_PASSWORD

ASSISTANT_REPLY = "Olá! Você me perguntou sobre o projeto HANNA."
LOOPBACK_INFERENCE_URL = "http://127.0.0.1:8080/v1"


@pytest_asyncio.fixture
async def live_base_url(app: FastAPI) -> AsyncIterator[str]:
    """Uvicorn real em porta efêmera para testar streaming SSE de verdade.

    O ``ASGITransport`` do httpx acumula o corpo da resposta antes de
    devolvê-la — inviável para streams infinitos como o tailer SSE. O
    lifespan já foi executado pela fixture ``app``, então o uvicorn roda
    com ``lifespan="off"`` (mesma aplicação, mesmos serviços).
    """
    config = uvicorn.Config(app, host="127.0.0.1", port=0, lifespan="off")
    server = uvicorn.Server(config)
    serve_task = asyncio.create_task(server.serve())
    try:
        async with asyncio.timeout(20):
            while not server.started:
                await asyncio.sleep(0.02)
        port = server.servers[0].sockets[0].getsockname()[1]
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        with contextlib.suppress(asyncio.CancelledError, TimeoutError):
            await asyncio.wait_for(serve_task, timeout=10)


def _sse_client(base_url: str) -> httpx.AsyncClient:
    """Cliente HTTP apontando para o servidor uvicorn efêmero."""
    return httpx.AsyncClient(base_url=base_url, timeout=httpx.Timeout(60.0))


class ConstantEmbeddings:
    """Embeddings determinísticos (vetor constante) para testes rápidos.

    Implementa estruturalmente o contrato ``EmbeddingClient``; a qualidade
    semântica é coberta por ``test_memory_semantic_search`` (AC-005) com o
    modelo local real.
    """

    async def embed(self, text: str) -> list[float]:
        return [0.5] * EMBEDDING_DIMENSION

    async def embed_many(self, texts: Sequence[str]) -> list[list[float]]:
        return [[0.5] * EMBEDDING_DIMENSION for _ in texts]


def make_fake_inference(
    captured: list[dict[str, Any]], *, reply: str = ASSISTANT_REPLY
) -> InferenceClient:
    """``InferenceClient`` com MockTransport que simula o llama-server local."""

    def handler(request: httpx.Request) -> httpx.Response:
        body: dict[str, Any] = json.loads(request.content)
        captured.append({"url": str(request.url), "body": body})
        words = reply.split(" ")
        sse = ""
        for word in words:
            sse += (
                "data: "
                + json.dumps({"choices": [{"delta": {"content": word + " "}}]})
                + "\n\n"
            )
        # Chunk final com usage/timings (stream_options.include_usage —
        # métricas de geração persistidas na mensagem, migration V010).
        sse += (
            "data: "
            + json.dumps(
                {
                    "choices": [],
                    "usage": {"completion_tokens": len(words), "prompt_tokens": 12},
                    "timings": {"predicted_per_second": 42.0},
                }
            )
            + "\n\n"
        )
        sse += "data: [DONE]\n\n"
        return httpx.Response(
            200,
            content=sse.encode("utf-8"),
            headers={"Content-Type": "text/event-stream"},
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


async def _create_conversation(client: httpx.AsyncClient, title: str = "") -> UUID:
    response = await client.post("/api/v1/conversations", json={"title": title})
    assert response.status_code == 201
    return UUID(response.json()["id"])


async def _clean_jobs(pool: DatabasePool) -> None:
    """Zera jobs residuais de testes anteriores (isolamento do poller)."""
    async with pool.connection() as conn:
        await conn.execute("DELETE FROM jobs")


async def _latest_turn_job(pool: DatabasePool, conversation_id: UUID) -> dict[str, Any]:
    """Payload do job ``assistant_turn`` mais recente da conversa."""
    async with pool.connection() as conn:
        row = await conn.fetchrow(
            "SELECT payload FROM jobs WHERE kind = $1 AND payload->>'conversation_id' "
            "= $2 ORDER BY created_at DESC LIMIT 1",
            ASSISTANT_TURN_JOB_KIND,
            str(conversation_id),
        )
    assert row is not None
    return dict(row["payload"])


def _build_turn_runner(
    pool: DatabasePool,
    audit_repository: AuditLogRepository,
    inference: InferenceClient,
    *,
    memory_service: MemoryService | None = None,
) -> AssistantTurnRunner:
    """Compõe o runner do turno como o processo worker compõe (passo 7)."""
    memories = memory_service or MemoryService(
        pool,
        MemoryRepository(pool),
        ConstantEmbeddings(),  # type: ignore[arg-type]
    )
    conversations = ConversationService(
        pool,
        ConversationRepository(pool),
        MessageRepository(pool),
        JobService(pool, JobRepository(pool), audit_repository),
        memories,
    )
    return AssistantTurnRunner(
        pool, conversations, inference, ActivityService(ActivityRepository(pool))
    )


class TestChatFlow:
    """Envio e recebimento no chat com resposta do assistente (AC-002)."""

    async def test_chat_send_and_receive(
        self,
        app: FastAPI,
        client: httpx.AsyncClient,
        pool: DatabasePool,
        live_base_url: str,
    ) -> None:
        """Mensagem do usuário → turno no worker → resposta via SSE e no banco."""
        await _login(client)
        conversation_id = await _create_conversation(client, "Fluxo de chat")
        captured: list[dict[str, Any]] = []
        inference = make_fake_inference(captured)
        runner = _build_turn_runner(pool, app.state.audit_repository, inference)
        poller = Poller(
            JobService(pool, JobRepository(pool), app.state.audit_repository),
            handlers={ASSISTANT_TURN_JOB_KIND: runner.run},
        )

        # Isola o poller de jobs residuais de testes anteriores.
        await _clean_jobs(pool)
        send = await client.post(
            f"/api/v1/conversations/{conversation_id}/messages",
            json={"content": "Sobre o que é o projeto HANNA?"},
        )
        assert send.status_code == 201

        # Outbox: o job do turno foi enfileirado na mesma transação (plano §2.2).
        payload = await _latest_turn_job(pool, conversation_id)
        assert payload["conversation_id"] == str(conversation_id)
        assert payload["user_message_id"]

        # Worker executa o turno pelo handler registrado (como em __main__).
        dispatched = await poller.poll_once()
        assert dispatched == 1

        # Resposta recebida via SSE da conversa (REQ-002) — HTTP real via
        # uvicorn efêmero: o ASGITransport do httpx bufferiza o corpo e não
        # serve para streams infinitos (transporte, não aplicação).
        async with _sse_client(live_base_url) as sse_client:
            await _login(sse_client)
            sse_messages = await _read_sse_until_assistant(sse_client, conversation_id)
        assistant_events = [m for m in sse_messages if m["role"] == "assistant"]
        assert assistant_events, "SSE não entregou a resposta do assistente"
        assert assistant_events[-1]["content"].strip() == ASSISTANT_REPLY
        # Métricas de geração no evento SSE (tokens/s — V010).
        sse_metrics = assistant_events[-1]["metrics"]
        assert sse_metrics["tokens_per_second"] == 42.0
        assert sse_metrics["completion_tokens"] == len(ASSISTANT_REPLY.split(" "))

        # Resposta persistida no banco (fonte de verdade — plano §2.10).
        messages = await client.get(f"/api/v1/conversations/{conversation_id}/messages")
        assert messages.status_code == 200
        roles = [m["role"] for m in messages.json()["items"]]
        assert roles == ["user", "assistant"]
        # Métricas persistidas na mensagem do assistente (exibidas no chat).
        assistant_message = messages.json()["items"][-1]
        assert assistant_message["metrics"]["tokens_per_second"] == 42.0
        assert assistant_message["metrics"]["completion_tokens"] == len(
            ASSISTANT_REPLY.split(" ")
        )
        # Mensagem do usuário não tem métricas de geração.
        assert messages.json()["items"][0]["metrics"] is None

        # Atividade do turno registrada no histórico (mínimo do passo 7).
        async with pool.connection() as conn:
            activity = await conn.fetchrow(
                "SELECT status FROM activities WHERE payload->>'conversation_id' = $1 "
                "ORDER BY created_at DESC LIMIT 1",
                str(conversation_id),
            )
        assert activity is not None
        assert activity["status"] == "CONCLUIDA"

    async def test_chat_send_requires_session(self, client: httpx.AsyncClient) -> None:
        """Envio sem sessão válida é bloqueado (RNF-001, AC-017)."""
        response = await client.post(
            "/api/v1/conversations/00000000-0000-0000-0000-000000000000/messages",
            json={"content": "oi"},
        )
        assert response.status_code == 401

    async def test_sse_events_require_session(self, client: httpx.AsyncClient) -> None:
        """O stream SSE exige sessão válida (RNF-001, AC-017)."""
        response = await client.get(
            "/api/v1/conversations/00000000-0000-0000-0000-000000000000/events"
        )
        assert response.status_code == 401


class TestTurnUsesLocalInference:
    """O turno resolve exclusivamente via inferência local (AC-003)."""

    async def test_turn_uses_local_inference(
        self, app: FastAPI, client: httpx.AsyncClient, pool: DatabasePool
    ) -> None:
        """A geração do turno usa somente o endpoint local configurado."""
        await _login(client)
        conversation_id = await _create_conversation(client)
        captured: list[dict[str, Any]] = []
        inference = make_fake_inference(captured)
        runner = _build_turn_runner(pool, app.state.audit_repository, inference)

        await client.post(
            f"/api/v1/conversations/{conversation_id}/messages",
            json={"content": "Olá, HANNA!"},
        )
        payload = await _latest_turn_job(pool, conversation_id)
        await runner.run(payload)

        assert len(captured) == 1, "turno não usou exclusivamente o cliente local"
        request = captured[0]
        assert request["url"].startswith(LOOPBACK_INFERENCE_URL)
        assert request["body"]["model"] == "modelo-teste"
        roles = [m["role"] for m in request["body"]["messages"]]
        assert roles[0] == "system"
        assert "user" in roles

    async def test_duplicate_turn_does_not_duplicate_message(
        self, app: FastAPI, client: httpx.AsyncClient, pool: DatabasePool
    ) -> None:
        """Reexecução do mesmo turno (cenário de retry) não duplica resposta."""
        await _login(client)
        conversation_id = await _create_conversation(client)
        captured: list[dict[str, Any]] = []
        inference = make_fake_inference(captured)
        runner = _build_turn_runner(pool, app.state.audit_repository, inference)

        await client.post(
            f"/api/v1/conversations/{conversation_id}/messages",
            json={"content": "Pergunta única"},
        )
        payload = await _latest_turn_job(pool, conversation_id)
        await runner.run(payload)
        await runner.run(payload)  # reexecução manual (retry após commit)

        messages = await client.get(f"/api/v1/conversations/{conversation_id}/messages")
        items = messages.json()["items"]
        assistant_contents = [m["content"] for m in items if m["role"] == "assistant"]
        assert len(assistant_contents) == 1


class TestTurnIntegrationNote:
    """Prompt do turno menciona integrações externas ativas.

    Validação em uso: o texto do assistente é gerado antes da detecção de
    propostas e negava acesso a serviços que o sistema buscava via
    conectores MCP (chegando a pedir credenciais no chat). A nota dinâmica
    informa as ferramentas externas habilitadas; sem conectores ativos o
    prompt não muda.
    """

    async def test_prompt_mentions_enabled_external_tools(
        self, app: FastAPI, client: httpx.AsyncClient, pool: DatabasePool
    ) -> None:
        """Com ferramenta MCP habilitada, a nota sai no prompt com o nome."""
        await _login(client)
        conversation_id = await _create_conversation(client)
        # Seed direto no schema V014: servidor MCP + ferramenta importada.
        # O banco é compartilhado na sessão de testes — o cleanup (finally)
        # devolve o estado conhecido aos testes seguintes.
        async with pool.connection() as conn:
            server_id = await conn.fetchval(
                "INSERT INTO mcp_servers (name, url) "
                "VALUES ('GitHub Teste', 'https://github.invalid/mcp') "
                "RETURNING id"
            )
            await conn.execute(
                "INSERT INTO tools (name, description, enabled, mcp_server_id, "
                "external_name) VALUES ($1, $2, TRUE, $3, $4)",
                "github-teste__get_me",
                "Retorna o perfil do usuário autenticado",
                server_id,
                "get_me",
            )
        try:
            captured: list[dict[str, Any]] = []
            inference = make_fake_inference(captured)
            runner = _build_turn_runner(pool, app.state.audit_repository, inference)

            await client.post(
                f"/api/v1/conversations/{conversation_id}/messages",
                json={"content": "Mostre meu perfil do GitHub"},
            )
            payload = await _latest_turn_job(pool, conversation_id)
            await runner.run(payload)

            assert len(captured) == 1
            messages = captured[0]["body"]["messages"]
            system_contents = [
                m["content"] for m in messages if m["role"] == "system"
            ]
            notes = [c for c in system_contents if "integrações externas ativas" in c]
            assert len(notes) == 1
            assert "github-teste__get_me" in notes[0]
            assert "NÃO diga que não tem acesso" in notes[0]
            # A nota vem logo após o prompt de sistema base.
            assert messages[0]["role"] == "system"
            assert messages[1]["role"] == "system"
        finally:
            async with pool.connection() as conn:
                await conn.execute(
                    "DELETE FROM tools WHERE name = 'github-teste__get_me'"
                )
                await conn.execute(
                    "DELETE FROM mcp_servers WHERE name = 'GitHub Teste'"
                )

    async def test_prompt_unchanged_without_external_tools(
        self, app: FastAPI, client: httpx.AsyncClient, pool: DatabasePool
    ) -> None:
        """Sem integrações ativas, o prompt não ganha nota (default inalterado)."""
        await _login(client)
        # Estado conhecido: remove ferramentas externas semeadas por testes
        # anteriores (banco compartilhado na sessão).
        async with pool.connection() as conn:
            await conn.execute(
                "DELETE FROM tools WHERE mcp_server_id IS NOT NULL"
            )
        conversation_id = await _create_conversation(client)
        captured: list[dict[str, Any]] = []
        inference = make_fake_inference(captured)
        runner = _build_turn_runner(pool, app.state.audit_repository, inference)

        await client.post(
            f"/api/v1/conversations/{conversation_id}/messages",
            json={"content": "Olá, HANNA!"},
        )
        payload = await _latest_turn_job(pool, conversation_id)
        await runner.run(payload)

        assert len(captured) == 1
        messages = captured[0]["body"]["messages"]
        assert not any(
            "integrações externas ativas" in m["content"] for m in messages
        )


class TestContextRecovery:
    """Recuperação de histórico e memória na montagem de contexto (AC-004)."""

    async def test_context_recovery_from_history(
        self, app: FastAPI, client: httpx.AsyncClient, pool: DatabasePool
    ) -> None:
        """Retomar conversa recupera histórico + memória aplicável no prompt."""
        await _login(client)
        conversation_id = await _create_conversation(client)

        # Memória aplicável ao usuário (embedding constante nos testes).
        memory_service = MemoryService(
            pool,
            MemoryRepository(pool),
            ConstantEmbeddings(),  # type: ignore[arg-type]
        )
        user_id = await _single_user_id(pool)
        await memory_service.create(
            user_id=user_id,
            kind="fato",
            content="O usuário se chama Tiago e trabalha com HANNA.",
        )

        # Histórico anterior e a mensagem atual da conversa retomada.
        await client.post(
            f"/api/v1/conversations/{conversation_id}/messages",
            json={"content": "Meu nome é Tiago."},
        )
        await client.post(
            f"/api/v1/conversations/{conversation_id}/messages",
            json={"content": "Qual meu nome?"},
        )

        captured: list[dict[str, Any]] = []
        inference = make_fake_inference(captured)
        runner = _build_turn_runner(
            pool, app.state.audit_repository, inference, memory_service=memory_service
        )
        payload = await _latest_turn_job(pool, conversation_id)
        await runner.run(payload)

        assert len(captured) == 1
        contents = [m["content"] for m in captured[0]["body"]["messages"]]
        # Histórico recuperado da conversa (REQ-004).
        assert any("Meu nome é Tiago" in c for c in contents)
        # Memória aplicável recuperada por busca semântica (REQ-005).
        assert any("se chama Tiago" in c for c in contents)
        # A mensagem atual também compõe o prompt.
        assert any("Qual meu nome?" in c for c in contents)


class TestConversationTitles:
    """Títulos de conversa: automático na primeira mensagem + renomear."""

    async def test_first_message_sets_automatic_title(
        self, app: FastAPI, client: httpx.AsyncClient
    ) -> None:
        """Conversa sem título ganha o título da primeira mensagem."""
        await _login(client)
        conversation_id = await _create_conversation(client, "")

        sent = await client.post(
            f"/api/v1/conversations/{conversation_id}/messages",
            json={"content": "Primeira linha\nSegunda linha"},
        )
        assert sent.status_code == 201

        conversation = await client.get(f"/api/v1/conversations/{conversation_id}")
        assert conversation.status_code == 200
        # Título automático: primeira linha, compactada.
        assert conversation.json()["title"] == "Primeira linha"

    async def test_automatic_title_truncates_long_messages(
        self, app: FastAPI, client: httpx.AsyncClient
    ) -> None:
        """Título automático trunca mensagens longas com reticências."""
        await _login(client)
        conversation_id = await _create_conversation(client, "")
        content = "x" * 200

        sent = await client.post(
            f"/api/v1/conversations/{conversation_id}/messages",
            json={"content": content},
        )
        assert sent.status_code == 201

        conversation = await client.get(f"/api/v1/conversations/{conversation_id}")
        title = conversation.json()["title"]
        assert len(title) == 61  # 60 caracteres + reticências
        assert title.endswith("…")

    async def test_explicit_title_is_not_overwritten(
        self, app: FastAPI, client: httpx.AsyncClient
    ) -> None:
        """Título escolhido na criação não é sobrescrito pelo automático."""
        await _login(client)
        conversation_id = await _create_conversation(client, "Meu título")

        sent = await client.post(
            f"/api/v1/conversations/{conversation_id}/messages",
            json={"content": "outra mensagem"},
        )
        assert sent.status_code == 201

        conversation = await client.get(f"/api/v1/conversations/{conversation_id}")
        assert conversation.json()["title"] == "Meu título"

    async def test_rename_conversation(
        self, app: FastAPI, client: httpx.AsyncClient
    ) -> None:
        """PATCH renomeia a conversa e reflete no detalhe/lista."""
        await _login(client)
        conversation_id = await _create_conversation(client, "")

        renamed = await client.patch(
            f"/api/v1/conversations/{conversation_id}",
            json={"title": "Assunto novo"},
        )
        assert renamed.status_code == 200
        assert renamed.json()["title"] == "Assunto novo"

        conversation = await client.get(f"/api/v1/conversations/{conversation_id}")
        assert conversation.json()["title"] == "Assunto novo"

    async def test_rename_validation(
        self, app: FastAPI, client: httpx.AsyncClient
    ) -> None:
        """Título vazio ou longo demais é rejeitado com 422."""
        await _login(client)
        conversation_id = await _create_conversation(client, "")

        empty = await client.patch(
            f"/api/v1/conversations/{conversation_id}", json={"title": ""}
        )
        assert empty.status_code == 422

        too_long = await client.patch(
            f"/api/v1/conversations/{conversation_id}",
            json={"title": "x" * 301},
        )
        assert too_long.status_code == 422

    async def test_rename_unknown_conversation(
        self, app: FastAPI, client: httpx.AsyncClient
    ) -> None:
        """Renomear conversa inexistente retorna 404."""
        await _login(client)
        response = await client.patch(
            "/api/v1/conversations/00000000-0000-0000-0000-000000000000",
            json={"title": "Fantasma"},
        )
        assert response.status_code == 404


async def _read_sse_until_assistant(
    client: httpx.AsyncClient, conversation_id: UUID
) -> list[dict[str, Any]]:
    """Consome o stream SSE até aparecer a mensagem do assistente."""
    messages: list[dict[str, Any]] = []
    async with asyncio.timeout(30):
        async with client.stream(
            "GET", f"/api/v1/conversations/{conversation_id}/events"
        ) as response:
            assert response.status_code == 200
            event_type: str | None = None
            async for line in response.aiter_lines():
                if line.startswith("event: "):
                    event_type = line[len("event: ") :]
                elif line.startswith("data: ") and event_type == "message":
                    data: dict[str, Any] = json.loads(line[len("data: ") :])
                    messages.append(data)
                    if data["role"] == "assistant":
                        break
    return messages


async def _single_user_id(pool: DatabasePool) -> UUID:
    """ID do usuário single-user bootstrapado no lifespan (RN-006)."""
    async with pool.connection() as conn:
        row = await conn.fetchrow("SELECT id FROM users ORDER BY created_at LIMIT 1")
    assert row is not None
    return UUID(str(row["id"]))
