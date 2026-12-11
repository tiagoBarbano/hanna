"""Testes unitários das ferramentas read-only do servidor MCP (plano §7).

Cobre AC-075 (saída determinística das funções puras, sem vazar campos
internos — embeddings/user_id/credenciais), AC-084 (superfície somente
leitura: exatamente as 5 ferramentas, annotations readOnly, nenhuma
operação de escrita/remoção/execução) e RNF-016 (``ToolError`` com
mensagem legível para argumentos inválidos/recursos inexistentes).

Persistência e integração ponta a ponta são cobertas por
``tests/integration/test_mcp_server_endpoint.py``.

# SDD: REQ-061, RN-028, RNF-016, AC-075, AC-084
"""

import json
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import cast
from uuid import UUID, uuid4

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from hanna.features.conversations.service import ConversationService
from hanna.features.mcp import tools as mcp_tools
from hanna.features.mcp.server import McpServices, build_mcp_server
from hanna.features.memory.service import MemoryService
from hanna.features.schedules.service import ScheduleService
from hanna.features.tasks.service import TaskService
from hanna.shared.exceptions import NotFoundError

pytestmark = pytest.mark.unit


# ---------------------------------------------------------------------------
# Stubs mínimos (as funções puras só tocam os métodos exercitados aqui)
# ---------------------------------------------------------------------------


class _StubConversations:
    """Stub de ConversationService para os testes unitários."""

    def __init__(
        self, *, not_found: bool = False, owner_id: UUID | None = None
    ) -> None:
        self._not_found = not_found
        self._owner_id = owner_id

    async def get_conversation(self, conversation_id: UUID) -> object:
        if self._not_found:
            raise NotFoundError("Conversation not found")
        return SimpleNamespace(
            id=conversation_id,
            title="Conversa stub",
            created_at=datetime(2026, 12, 11, 12, 0, tzinfo=UTC),
            user_id=self._owner_id if self._owner_id is not None else uuid4(),
        )

    async def list_messages(self, conversation_id: UUID) -> list[object]:
        return [
            SimpleNamespace(
                id=uuid4(),
                role="user",
                content="mensagem stub",
                created_at=datetime(2026, 12, 11, 12, 0, tzinfo=UTC),
            )
        ]


class _StubSchedules:
    async def list_page(self, *, status: str | None, limit: int, offset: int) -> object:
        return ([], 0)


class _StubTasks:
    async def list_all(self, *, status: str | None) -> list[object]:
        return []


def _stub_services() -> McpServices:
    """McpServices com stubs — a construção não chama nenhum serviço."""
    return McpServices(
        memory=cast(MemoryService, None),
        conversations=cast(ConversationService, None),
        schedules=cast(ScheduleService, _StubSchedules()),
        tasks=cast(TaskService, _StubTasks()),
    )


# ---------------------------------------------------------------------------
# Helpers puros
# ---------------------------------------------------------------------------


def test_clamp_limit_bounds() -> None:
    """Limit é limitado a 1–100 (defensivo; evita respostas gigantes)."""
    assert mcp_tools._clamp_limit(0) == 1
    assert mcp_tools._clamp_limit(-5) == 1
    assert mcp_tools._clamp_limit(7) == 7
    assert mcp_tools._clamp_limit(100) == 100
    assert mcp_tools._clamp_limit(10_000) == mcp_tools._MAX_LIMIT


def test_dump_is_deterministic_json() -> None:
    """``_dump`` serializa objetos com ``str`` default (datetime etc.)."""
    value = {"when": datetime(2026, 12, 11, tzinfo=UTC), "n": 1}
    first = mcp_tools._dump(value)
    second = mcp_tools._dump(value)
    assert first == second
    loaded = json.loads(first)
    assert loaded["n"] == 1
    assert "2026-12-11" in loaded["when"]


def test_field_projections_do_not_leak_internals() -> None:
    """Projeções omitem user_id/embedding/instructions (RNF-015/AC-075)."""
    now = datetime(2026, 12, 11, tzinfo=UTC)
    memory = SimpleNamespace(
        id=uuid4(),
        kind="fato",
        content="stub",
        created_at=now,
        user_id=uuid4(),
        embedding=[0.1, 0.2],
    )
    fields = mcp_tools._memory_fields(cast("object", memory))  # type: ignore[arg-type]
    assert fields["kind"] == "fato"
    assert "user_id" not in fields
    assert "embedding" not in fields

    task = SimpleNamespace(
        id=uuid4(),
        title="stub",
        priority="media",
        category="",
        status="pendente",
        due_date=None,
        user_id=uuid4(),
    )
    task_fields = mcp_tools._task_fields(cast("object", task))  # type: ignore[arg-type]
    assert "user_id" not in task_fields

    schedule = SimpleNamespace(
        id=uuid4(),
        title="stub",
        task_kind="analise_local",
        cron_expression="0 9 * * *",
        timezone="UTC",
        status="ativo",
        next_run_at=now,
        instructions="instrução secreta",
        external_config={"token": "x"},
    )
    schedule_fields = mcp_tools._schedule_fields(  # type: ignore[arg-type]
        cast("object", schedule)
    )
    assert "instructions" not in schedule_fields
    assert "external_config" not in schedule_fields


# ---------------------------------------------------------------------------
# AC-084 — superfície somente leitura
# ---------------------------------------------------------------------------


async def test_tool_surface_is_read_only() -> None:
    """Exatamente as 5 ferramentas; todas readOnly; nenhuma de escrita.

    SDD: AC-084 (RN-028 — nenhuma operação de escrita/remoção/execução).
    """
    server = build_mcp_server(_stub_services())
    tool_list = await server.list_tools()
    names = {tool.name for tool in tool_list}
    assert names == {
        "hanna_search_memory",
        "hanna_list_conversations",
        "hanna_get_conversation",
        "hanna_list_schedules",
        "hanna_list_tasks",
    }
    forbidden_fragments = {
        "create",
        "update",
        "delete",
        "remove",
        "write",
        "save",
        "run",
        "execute",
        "import",
        "revoke",
    }
    for tool in tool_list:
        assert not any(fragment in tool.name for fragment in forbidden_fragments)
        annotations = tool.annotations
        assert annotations is not None
        assert annotations.read_only_hint is True
        assert annotations.destructive_hint is False
        assert annotations.idempotent_hint is True


# ---------------------------------------------------------------------------
# RNF-016 — ToolError com mensagem legível
# ---------------------------------------------------------------------------


async def test_get_conversation_invalid_uuid_raises_tool_error() -> None:
    """conversation_id não-UUID → ToolError (antes de tocar o serviço)."""
    with pytest.raises(ToolError, match="UUID"):
        await mcp_tools.hanna_get_conversation(
            cast(ConversationService, None),  # type: ignore[arg-type]
            uuid4(),
            "não-é-uuid",
        )


async def test_get_conversation_not_found_raises_tool_error() -> None:
    """Conversa inexistente → ToolError legível (não stack trace)."""
    services = cast(ConversationService, _StubConversations(not_found=True))
    with pytest.raises(ToolError, match="não encontrada"):
        await mcp_tools.hanna_get_conversation(services, uuid4(), str(uuid4()))


async def test_get_conversation_success_returns_json() -> None:
    """Sucesso → JSON com conversa + mensagens (sem campos internos)."""
    owner_id = uuid4()
    services = cast(ConversationService, _StubConversations(owner_id=owner_id))
    raw = await mcp_tools.hanna_get_conversation(
        services, owner_id, str(uuid4())
    )
    payload = json.loads(raw)
    assert payload["conversation"]["title"] == "Conversa stub"
    assert payload["messages"][0]["role"] == "user"
    assert "user_id" not in payload["conversation"]


async def test_get_conversation_other_user_not_found() -> None:
    """Conversa de outro usuário → ToolError idêntico a 'não encontrada'
    (sem oráculo de existência — revisão independente, RISK 1)."""
    services = cast(ConversationService, _StubConversations(owner_id=uuid4()))
    with pytest.raises(ToolError, match="não encontrada"):
        await mcp_tools.hanna_get_conversation(services, uuid4(), str(uuid4()))


# ---------------------------------------------------------------------------
# AC-075 — listagens com stubs vazios (forma do payload)
# ---------------------------------------------------------------------------


async def test_list_schedules_and_tasks_shapes() -> None:
    """Listagens vazias devolvem a forma contratada (count + itens)."""
    schedules = json.loads(
        await mcp_tools.hanna_list_schedules(
            cast(ScheduleService, _StubSchedules()),  # type: ignore[arg-type]
            uuid4(),
            status=None,
            limit=20,
        )
    )
    assert schedules == {"count": 0, "total": 0, "schedules": []}

    tasks = json.loads(
        await mcp_tools.hanna_list_tasks(
            cast(TaskService, _StubTasks()),  # type: ignore[arg-type]
            uuid4(),
            status=None,
        )
    )
    assert tasks == {"count": 0, "tasks": []}
