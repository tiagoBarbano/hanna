"""Runner de criação de tarefas via job ``task_create`` (passo 10).

Handler do job enfileirado por ``TaskService.enqueue_create_via_job``
(criação de tarefa a partir de conversa — AC-013): o worker executa o
payload e cria a tarefa com o evento ``criada`` no histórico.
"""

# SDD: REQ-011, REQ-012, AC-013
from datetime import date
from typing import Any
from uuid import UUID

from hanna.features.tasks.service import TaskService


class TaskCreateRunner:
    """Handler do job ``task_create`` (registrado no worker — passo 10)."""

    def __init__(self, tasks: TaskService) -> None:
        self._tasks = tasks

    async def run(self, payload: dict[str, Any]) -> None:
        """Cria a tarefa do payload; levanta exceção em falha (retry/DEAD)."""
        await self._tasks.create(
            title=str(payload["title"]),
            description=payload.get("description"),
            priority=str(payload.get("priority", "media")),
            category=str(payload.get("category", "")),
            due_date=(
                date.fromisoformat(payload["due_date"])
                if payload.get("due_date")
                else None
            ),
            project_id=(
                UUID(payload["project_id"]) if payload.get("project_id") else None
            ),
        )


__all__ = ["TaskCreateRunner"]
