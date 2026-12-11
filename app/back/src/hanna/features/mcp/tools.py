"""Ferramentas read-only expostas pelo servidor MCP da HANNA (REQ-061).

Cinco ferramentas, todas restritas aos dados do usuário dono do token
bearer (REQ-065): busca de memórias, conversas, agendamentos e tarefas.
Nenhuma ferramenta escreve dados — a superfície é somente leitura
(decisão 4 do plano; AC-078).

Escopo dos dados: memórias e conversas são filtradas pelo ``user_id`` do
dono único (RN-006 — o token bearer representa o dono); agendamentos e
tarefas seguem o mesmo escopo da API do app (visão do workspace —
``list_page``/``list_all`` sem filtro de usuário, como no router existente).

As funções retornam JSON serializado (``str``) de forma determinística e
não vazam campos internos (tokens, hashes, credenciais, embeddings).
Falhas esperadas (argumento inválido, recurso inexistente) viram
``ToolError`` — o SDK as converte em ``is_error=True`` com a mensagem
legível para o modelo (RNF-016). Falhas inesperadas viram
``UnexpectedToolError`` e o cliente vê apenas a mensagem genérica (sem
stack trace).

# SDD: REQ-061, REQ-065, RNF-016, AC-078
"""

import json
from uuid import UUID

from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import ToolAnnotations

from hanna.features.conversations.repository import Conversation, Message
from hanna.features.conversations.service import ConversationService
from hanna.features.memory.repository import Memory, ScoredMemory
from hanna.features.memory.service import MemoryService
from hanna.features.schedules.repository import Schedule
from hanna.features.schedules.service import ScheduleService
from hanna.features.tasks.repository import Task
from hanna.features.tasks.service import TaskService, TaskView
from hanna.shared.exceptions import NotFoundError

#: Teto de paginação aplicado às ferramentas MCP (defensivo; o default
#: das descrições é menor). Evita respostas gigantescas a um modelo.
_MAX_LIMIT = 100


def _read_only() -> ToolAnnotations:
    """Annotations de somente leitura (REQ-061/AC-078; snake_case do SDK)."""
    return ToolAnnotations(
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    )


def _dump(value: object) -> str:
    """Serializa um payload de ferramenta em JSON estável."""
    return json.dumps(value, ensure_ascii=False, default=str)


def _clamp_limit(limit: int) -> int:
    return max(1, min(limit, _MAX_LIMIT))


def _memory_fields(memory: Memory) -> dict[str, object]:
    """Campos públicos de uma memória (sem embedding, sem user_id)."""
    return {
        "id": str(memory.id),
        "kind": memory.kind,
        "content": memory.content,
        "created_at": memory.created_at.isoformat(),
    }


def _conversation_fields(conversation: Conversation) -> dict[str, object]:
    """Campos públicos de uma conversa (sem user_id)."""
    return {
        "id": str(conversation.id),
        "title": conversation.title,
        "created_at": conversation.created_at.isoformat(),
    }


def _message_fields(message: Message) -> dict[str, object]:
    """Campos públicos de uma mensagem."""
    return {
        "id": str(message.id),
        "role": message.role,
        "content": message.content,
        "created_at": message.created_at.isoformat(),
    }


def _schedule_fields(schedule: Schedule) -> dict[str, object]:
    """Campos públicos de um agendamento (sem instructions/config)."""
    return {
        "id": str(schedule.id),
        "title": schedule.title,
        "task_kind": schedule.task_kind,
        "cron_expression": schedule.cron_expression,
        "timezone": schedule.timezone,
        "status": schedule.status,
        "next_run_at": (
            schedule.next_run_at.isoformat() if schedule.next_run_at else None
        ),
    }


def _task_fields(task: Task) -> dict[str, object]:
    """Campos públicos de uma tarefa (sem user_id)."""
    return {
        "id": str(task.id),
        "title": task.title,
        "priority": task.priority,
        "category": task.category,
        "status": task.status,
        "due_date": task.due_date.isoformat() if task.due_date else None,
    }


async def hanna_search_memory(
    services: MemoryService,
    user_id: UUID,
    query: str,
    limit: int = 5,
) -> str:
    """Busca semântica nas memórias do usuário.

    Args:
        query: Texto da busca (linguagem natural).
        limit: Máximo de resultados (1–100; default 5).
    """
    limit = _clamp_limit(limit)
    results: list[ScoredMemory] = await services.search(
        user_id=user_id, query=query, limit=limit
    )
    memories = [
        {**_memory_fields(item.memory), "distance": round(item.distance, 4)}
        for item in results
    ]
    return _dump({"query": query, "count": len(memories), "memories": memories})


async def hanna_list_conversations(
    services: ConversationService,
    user_id: UUID,
    limit: int = 20,
) -> str:
    """Lista as conversas do usuário (mais recentes primeiro).

    Args:
        limit: Máximo de conversas (1–100; default 20).
    """
    limit = _clamp_limit(limit)
    conversations, total = await services.list_conversations(
        user_id=user_id, limit=limit, offset=0
    )
    items = [_conversation_fields(conversation) for conversation in conversations]
    return _dump({"count": len(items), "total": total, "conversations": items})


async def hanna_get_conversation(
    services: ConversationService,
    user_id: UUID,
    conversation_id: str,
) -> str:
    """Retorna uma conversa do usuário com suas mensagens em ordem cronológica.

    Args:
        conversation_id: ID (UUID) da conversa.
    """
    try:
        uuid_value = UUID(conversation_id)
    except ValueError:
        raise ToolError("conversation_id inválido: esperado UUID") from None
    try:
        conversation = await services.get_conversation(uuid_value)
    except NotFoundError:
        raise ToolError("Conversa não encontrada") from None
    # Escopo do dono (RN-006/RNF-015 — revisão independente, RISK 1): o
    # serviço busca por ID sem filtro de usuário; a ferramenta não expõe
    # conversa de outro usuário. Mensagem idêntica à de "não encontrada"
    # para não virar oráculo de existência.
    if conversation.user_id != user_id:
        raise ToolError("Conversa não encontrada")
    messages: list[Message] = await services.list_messages(uuid_value)
    return _dump(
        {
            "conversation": _conversation_fields(conversation),
            "messages": [_message_fields(message) for message in messages],
        }
    )


async def hanna_list_schedules(
    services: ScheduleService,
    user_id: UUID,
    status: str | None = None,
    limit: int = 20,
) -> str:
    """Lista os agendamentos do usuário.

    Args:
        status: Filtro opcional por status (domínio fechado do app).
        limit: Máximo de agendamentos (1–100; default 20).
    """
    limit = _clamp_limit(limit)
    schedules, total = await services.list_page(status=status, limit=limit, offset=0)
    items = [_schedule_fields(schedule) for schedule in schedules]
    return _dump({"count": len(items), "total": total, "schedules": items})


async def hanna_list_tasks(
    services: TaskService,
    user_id: UUID,
    status: str | None = None,
) -> str:
    """Lista as tarefas do usuário.

    Args:
        status: Filtro opcional por status (domínio fechado do app).
    """
    views: list[TaskView] = await services.list_all(status=status)
    items = [
        {**_task_fields(view.task), "project": view.project_name} for view in views
    ]
    return _dump({"count": len(items), "tasks": items})
