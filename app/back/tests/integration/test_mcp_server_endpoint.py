"""End-to-end do servidor MCP da HANNA (plano §7 passo 3 — AC-075/077/078).

Handshake completo do SDK oficial (``initialize`` → ``tools/list`` →
``tools/call``) contra o app real via ASGITransport, com o servidor ligado
(env ∧ toggle no app), token bearer válido e **dados reais do dono**
semeados antes da conexão. Cobre também:

- auditoria ``mcp_tool_called`` por chamada (sem argumentos crus);
- varredura dos payloads ``mcp_*`` por vazamento de token/hash (AC-077);
- ``ToolError`` → ``is_error=True`` com mensagem legível (RNF-016).

A sessão SDK é aberta **no corpo de cada teste** (não na fixture): os
context managers do cliente criam task groups anyio que exigem a mesma
tarefa na entrada e na saída, e o pytest-asyncio 1.5 executa o setup e o
teardown de fixtures assíncronas em tarefas diferentes (reproduzido no run
integracoes-mcp — mesma causa do ``lifespan_app`` em ``tests/conftest.py``).

# SDD: REQ-061, REQ-063, RNF-015, RNF-016, AC-075, AC-077, AC-078
"""

import json
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass
from uuid import UUID

import httpx2
import pytest
import pytest_asyncio
from fastapi import FastAPI
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from hanna.config.settings import Settings
from hanna.features.activities.repository import AuditLogRepository
from hanna.features.conversations.repository import MessageRepository
from hanna.features.mcp.repository import (
    McpServerConfigRepository,
    McpTokenRepository,
)
from hanna.features.mcp.service import McpTokenService, hash_token
from hanna.main import create_app
from hanna.shared.db import DatabasePool
from tests.conftest import lifespan_app

pytestmark = pytest.mark.integration

EXPECTED_TOOLS = {
    "hanna_search_memory",
    "hanna_list_conversations",
    "hanna_get_conversation",
    "hanna_list_schedules",
    "hanna_list_tasks",
}


@dataclass(frozen=True)
class McpContext:
    """App ligado + token do dono + identificadores dos dados semeados."""

    app: FastAPI
    token: str
    owner_id: UUID
    memory_id: UUID
    conversation_id: UUID
    schedule_id: UUID
    task_id: UUID

    @asynccontextmanager
    async def session(self) -> AsyncIterator[ClientSession]:
        """Abre uma sessão SDK autenticada contra o mount ``/mcp``."""
        async with AsyncExitStack() as stack:
            http_client = await stack.enter_async_context(
                httpx2.AsyncClient(
                    transport=httpx2.ASGITransport(app=self.app),
                    base_url="http://localhost:8000",
                    headers={"Authorization": f"Bearer {self.token}"},
                )
            )
            read_stream, write_stream = await stack.enter_async_context(
                streamable_http_client(
                    "http://localhost:8000/mcp", http_client=http_client
                )
            )
            session = await stack.enter_async_context(
                ClientSession(read_stream, write_stream)
            )
            await session.initialize()
            yield session


@pytest_asyncio.fixture
async def mcp_context(
    settings: Settings, pool: DatabasePool
) -> AsyncIterator[McpContext]:
    """App com servidor ligado + token + dados reais do dono semeados.

    Ordem: toggle no app → token → app (lifespan cria o dono) → seed dos
    dados do dono. A sessão SDK fica a cargo de cada teste (``session()``).
    """
    # Toggle do app ligado (camada 2 — REQ-064).
    config = McpServerConfigRepository(pool)
    async with pool.transaction() as conn:
        await config.set_enabled(conn, True)

    # Token bearer do dono (camada 3).
    tokens = McpTokenService(pool, McpTokenRepository(pool), AuditLogRepository(pool))
    created = await tokens.create(label="endpoint-test")

    # App com a camada de deployment ligada (env — REQ-064).
    app_settings = settings.model_copy(update={"mcp_server_enabled": True})
    async with lifespan_app(create_app(app_settings)) as app:
        # Dono único (RN-006) — bootstrap já executado pelo lifespan.
        owner = await app.state.users.find_single_user()
        assert owner is not None

        # Dados reais do dono (semeados pelos serviços do app).
        memory = await app.state.memory_service.create(
            user_id=owner.id,
            kind="preferencia",
            content="O usuário prefere café sem açúcar e trabalha de casa",
        )
        conversation = await app.state.conversation_service.create_conversation(
            user_id=owner.id, title="Conversa de teste MCP"
        )
        messages = MessageRepository(pool)
        async with pool.transaction() as conn:
            await messages.create(
                conn,
                conversation_id=conversation.id,
                role="user",
                content="Olá, qual é a minha bebida preferida?",
            )
        schedule = await app.state.schedule_service.create_schedule(
            user_id=owner.id,
            title="Resumo diário MCP",
            cron_expression="0 9 * * *",
        )
        task = await app.state.task_service.create(title="Tarefa de teste MCP")

        yield McpContext(
            app=app,
            token=created.plaintext,
            owner_id=owner.id,
            memory_id=memory.id,
            conversation_id=conversation.id,
            schedule_id=schedule.id,
            task_id=task.task.id,
        )


def _payload(result: object) -> dict[str, object]:
    """Extrai o JSON da primeira mensagem de texto de um CallToolResult."""
    from mcp_types import CallToolResult

    assert isinstance(result, CallToolResult)
    assert not result.is_error
    texts = [
        block.text for block in result.content if getattr(block, "type", None) == "text"
    ]
    assert texts, "resultado sem conteúdo de texto"
    loaded = json.loads(texts[0])
    assert isinstance(loaded, dict)
    return loaded


async def _audit_payloads(pool: DatabasePool, action_pattern: str) -> list[str]:
    """Payloads (JSON como texto) das entradas de auditoria do padrão."""
    async with pool.connection() as conn:
        rows = await conn.fetch(
            "SELECT payload FROM audit_logs WHERE action LIKE $1",
            action_pattern,
        )
    return [str(row["payload"]) for row in rows]


async def test_initialize_and_tools_list(mcp_context: McpContext) -> None:
    """AC-075: handshake OK e ``tools/list`` expõe exatamente as 5 ferramentas.

    AC-078: todas com ``read_only_hint=True`` (superfície somente leitura).
    """
    async with mcp_context.session() as session:
        tools_result = await session.list_tools()
        names = {tool.name for tool in tools_result.tools}
        assert names == EXPECTED_TOOLS
        for tool in tools_result.tools:
            annotations = tool.annotations
            assert annotations is not None
            assert annotations.read_only_hint is True
            assert annotations.destructive_hint is False


async def test_search_memory_returns_owner_data(mcp_context: McpContext) -> None:
    """AC-075: busca semântica devolve a memória semeada do dono."""
    async with mcp_context.session() as session:
        result = await session.call_tool(
            "hanna_search_memory", {"query": "café sem açúcar", "limit": 10}
        )
    payload = _payload(result)
    memories = payload["memories"]
    assert isinstance(memories, list)
    memory_ids = {item["id"] for item in memories}  # type: ignore[union-attr]
    assert str(mcp_context.memory_id) in memory_ids


async def test_list_and_get_conversation(mcp_context: McpContext) -> None:
    """AC-075: listagem e detalhe da conversa do dono (com mensagens)."""
    async with mcp_context.session() as session:
        listed = _payload(await session.call_tool("hanna_list_conversations", {}))
        detail = _payload(
            await session.call_tool(
                "hanna_get_conversation",
                {"conversation_id": str(mcp_context.conversation_id)},
            )
        )
    conversations = listed["conversations"]
    assert isinstance(conversations, list)
    conversation_ids = {item["id"] for item in conversations}  # type: ignore[union-attr]
    assert str(mcp_context.conversation_id) in conversation_ids

    messages = detail["messages"]
    assert isinstance(messages, list)
    assert any(
        "bebida preferida" in str(message["content"])
        for message in messages  # type: ignore[union-attr]
    )


async def test_invalid_conversation_id_is_tool_error(mcp_context: McpContext) -> None:
    """RNF-016: ``ToolError`` vira ``is_error=True`` com mensagem legível."""
    from mcp_types import CallToolResult

    async with mcp_context.session() as session:
        result = await session.call_tool(
            "hanna_get_conversation", {"conversation_id": "não-é-uuid"}
        )
    assert isinstance(result, CallToolResult)
    assert result.is_error is True
    texts = " ".join(str(getattr(block, "text", "")) for block in result.content)
    assert "UUID" in texts


async def test_list_schedules_and_tasks(mcp_context: McpContext) -> None:
    """AC-075: agendamentos e tarefas do dono retornam os dados semeados."""
    async with mcp_context.session() as session:
        schedules = _payload(await session.call_tool("hanna_list_schedules", {}))
        tasks = _payload(await session.call_tool("hanna_list_tasks", {}))
    schedule_items = schedules["schedules"]
    assert isinstance(schedule_items, list)
    schedule_ids = {item["id"] for item in schedule_items}  # type: ignore[union-attr]
    assert str(mcp_context.schedule_id) in schedule_ids

    task_items = tasks["tasks"]
    assert isinstance(task_items, list)
    task_ids = {item["id"] for item in task_items}  # type: ignore[union-attr]
    assert str(mcp_context.task_id) in task_ids


async def test_tool_calls_audited_without_secrets(
    mcp_context: McpContext, pool: DatabasePool
) -> None:
    """AC-077: cada chamada vira ``mcp_tool_called``; nenhum segredo vaza.

    A varredura cobre token cru e hash em **todos** os payloads ``mcp_*``
    (RNF-015): o payload da chamada leva apenas ferramenta + resultado.
    """
    async with mcp_context.session() as session:
        await session.call_tool("hanna_list_tasks", {})
    denied_payloads = await _audit_payloads(pool, "mcp_request_denied")
    tool_payloads = await _audit_payloads(pool, "mcp_tool_called")
    assert tool_payloads, "nenhuma chamada de ferramenta auditada"

    token = mcp_context.token
    token_hash = hash_token(token)
    for payload in denied_payloads + tool_payloads:
        assert token not in payload
        assert token_hash not in payload
