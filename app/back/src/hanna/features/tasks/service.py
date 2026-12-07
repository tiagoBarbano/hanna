"""Serviço de tarefas (REQ-011/012, plano §4.5).

Regras do domínio de tarefas:
- criação cria a tarefa (status ``ABERTA``) e o evento ``criada``;
- atualização parcial registra evento no histórico IMUTÁVEL na MESMA
  transação da mudança (AC-012);
- mudança de status segue a máquina de estados da REQ-011
  (``ABERTA → EM_ANDAMENTO → CONCLUIDA|CANCELADA``); transição inválida
  resulta em 409 (``ConflictError``);
- tarefas finais (``CONCLUIDA``/``CANCELADA``) não aceitam novas mudanças.
"""

# SDD: REQ-011, REQ-012, AC-011, AC-012, AC-013
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from uuid import UUID

import asyncpg

from hanna.features.jobs.service import JobService
from hanna.features.tasks.repository import (
    Task,
    TaskEvent,
    TaskRepository,
    validate_task_values,
)
from hanna.shared.db import DatabasePool
from hanna.shared.exceptions import ConflictError, NotFoundError
from hanna.shared.logging import get_logger

logger = get_logger(__name__)

#: Kind do job de criação de tarefa via conversa (plano §4.4 — passo 10).
TASK_CREATE_JOB = "task_create"

#: Statuses finais: não aceitam mais mudanças (REQ-011).
_FINAL_STATUSES = frozenset({"CONCLUIDA", "CANCELADA"})

#: Transições de status permitidas (REQ-011 — §11 da specification).
_ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    "ABERTA": frozenset({"EM_ANDAMENTO", "CANCELADA"}),
    "EM_ANDAMENTO": frozenset({"CONCLUIDA", "CANCELADA"}),
    "CONCLUIDA": frozenset(),
    "CANCELADA": frozenset(),
}


def allowed_next_statuses(status: str) -> frozenset[str]:
    """Statuses alcançáveis a partir de ``status`` (máquina da REQ-011)."""
    return _ALLOWED_TRANSITIONS.get(status, frozenset())


def _validate_transition(current: str, target: str) -> None:
    """Valida a transição na máquina de estados da REQ-011 (409 se inválida)."""
    if target not in allowed_next_statuses(current):
        msg = f"transição de status inválida: {current} → {target}"
        raise ConflictError(msg)


@dataclass(frozen=True)
class TaskView:
    """Projeção de leitura de tarefa (entrega da API)."""

    task: Task
    project_name: str | None


@dataclass(frozen=True)
class ProjectView:
    """Projeção de leitura de projeto (entrega da API)."""

    id: UUID
    name: str
    created_at: datetime


class TaskService:
    """Operações de tarefas, histórico e projetos (REQ-011/012)."""

    def __init__(
        self, pool: DatabasePool, repository: TaskRepository, jobs: JobService
    ) -> None:
        self._pool = pool
        self._repo = repository
        self._jobs = jobs

    # ------------------------------------------------------------------ leitura

    async def list_all(
        self, *, status: str | None = None, project_id: UUID | None = None
    ) -> list[TaskView]:
        validate_task_values(None, status)
        tasks = await self._repo.list_all(status=status, project_id=project_id)
        return [await self._view(task) for task in tasks]

    async def get(self, task_id: UUID) -> TaskView:
        task = await self._repo.get(task_id)
        if task is None:
            msg = f"tarefa {task_id} não encontrada"
            raise NotFoundError(msg)
        return await self._view(task)

    async def history(self, task_id: UUID) -> list[TaskEvent]:
        """Histórico imutável da tarefa (AC-012)."""
        if await self._repo.get(task_id) is None:
            msg = f"tarefa {task_id} não encontrada"
            raise NotFoundError(msg)
        return await self._repo.history(task_id)

    # ------------------------------------------------------------------ escrita

    async def create(
        self,
        *,
        title: str,
        description: str | None = None,
        priority: str = "media",
        category: str = "",
        due_date: date | None = None,
        project_id: UUID | None = None,
    ) -> TaskView:
        """Cria tarefa + evento ``criada`` na MESMA transação (AC-011)."""
        validate_task_values(priority, None)
        async with self._pool.transaction() as conn:
            if project_id is not None and not await self._repo.project_exists(
                conn, project_id
            ):
                msg = f"projeto {project_id} não encontrado"
                raise NotFoundError(msg)
            task = await self._repo.create(
                conn,
                project_id=project_id,
                title=title,
                description=description,
                priority=priority,
                category=category,
                due_date=due_date,
            )
            await self._repo.record_event(
                conn,
                task_id=task.id,
                event_type="criada",
                payload={
                    "title": title,
                    "priority": priority,
                    "category": category,
                    "due_date": due_date.isoformat() if due_date else None,
                    "project_id": str(project_id) if project_id else None,
                },
            )
        logger.info("task created", extra={"task_id": str(task.id)})
        return await self._view(task)

    async def update(
        self,
        task_id: UUID,
        *,
        title: str | None = None,
        description: str | None = None,
        priority: str | None = None,
        category: str | None = None,
        due_date: date | bool | None = None,
        project_id: UUID | bool | None = None,
        status: str | None = None,
        actor: str | None = None,
    ) -> Task:
        """Atualização parcial com evento no histórico na mesma transação.

        ``due_date``/``project_id`` aceitam ``False`` para limpar (SET NULL).
        ``actor`` identifica quem atualizou (ex.: agente) no evento do
        histórico (AC-013).
        """
        validate_task_values(priority, status)
        async with self._pool.transaction() as conn:
            task = await self._get_task_for_update(conn, task_id)
            if task.status in _FINAL_STATUSES:
                msg = f"tarefa {task_id} está finalizada ({task.status})"
                raise ConflictError(msg)
            wants_status_change = status is not None and status != task.status
            if wants_status_change:
                assert status is not None
                _validate_transition(task.status, status)
            changing_project = (
                project_id is not None
                and project_id is not False
                and project_id != task.project_id
            )
            if changing_project:
                assert isinstance(project_id, UUID)
                if not await self._repo.project_exists(conn, project_id):
                    msg = f"projeto {project_id} não encontrado"
                    raise NotFoundError(msg)
            before = task
            task = await self._repo.update_fields(
                conn,
                task=task,
                title=title,
                description=description,
                priority=priority,
                category=category,
                due_date=due_date,
                project_id=project_id,
            )
            if wants_status_change:
                assert status is not None
                task = await self._repo.update_status(conn, task=task, status=status)
            payload = self._change_payload(
                before,
                title=title,
                description=description,
                priority=priority,
                category=category,
                due_date=due_date,
                project_id=project_id,
                status=status,
            )
            if actor is not None:
                payload["actor"] = actor
            await self._repo.record_event(
                conn,
                task_id=task.id,
                event_type="atualizada",
                payload=payload,
            )
        logger.info("task updated", extra={"task_id": str(task.id)})
        return task

    async def transition_status(self, task_id: UUID, *, status: str) -> Task:
        """Transição direta de status com evento no histórico."""
        validate_task_values(None, status)
        async with self._pool.transaction() as conn:
            task = await self._get_task_for_update(conn, task_id)
            if status == task.status:
                return task
            _validate_transition(task.status, status)
            previous = task.status
            task = await self._repo.update_status(conn, task=task, status=status)
            await self._repo.record_event(
                conn,
                task_id=task.id,
                event_type="status",
                payload={"previous_status": previous, "new_status": status},
            )
        return task

    async def delete(self, task_id: UUID) -> None:
        if await self._repo.get(task_id) is None:
            msg = f"tarefa {task_id} não encontrada"
            raise NotFoundError(msg)
        await self._repo.delete(task_id)

    async def enqueue_create_via_job(
        self,
        *,
        conversation_id: UUID,
        title: str,
        description: str | None = None,
        priority: str = "media",
        category: str = "",
        due_date: date | None = None,
        project_id: UUID | None = None,
    ) -> None:
        """Enfileira criação de tarefa no worker (criação via conversa)."""
        validate_task_values(priority, None)
        payload: dict[str, Any] = {
            "conversation_id": str(conversation_id),
            "title": title,
            "description": description,
            "priority": priority,
            "category": category,
            "due_date": due_date.isoformat() if due_date else None,
            "project_id": str(project_id) if project_id else None,
        }
        await self._jobs.enqueue(kind=TASK_CREATE_JOB, payload=payload)

    # -------------------------------------------------------------- projetos

    async def create_project(self, *, name: str) -> ProjectView:
        async with self._pool.transaction() as conn:
            project = await self._repo.create_project(conn, name=name)
            return ProjectView(
                id=project.id, name=project.name, created_at=project.created_at
            )

    async def list_all_projects(self) -> list[ProjectView]:
        projects = await self._repo.list_all_projects()
        return [
            ProjectView(id=p.id, name=p.name, created_at=p.created_at) for p in projects
        ]

    # -------------------------------------------------------------- privados

    async def _get_task_for_update(
        self, conn: asyncpg.Connection, task_id: UUID
    ) -> Task:
        row = await conn.fetchrow(
            "SELECT id FROM tasks WHERE id = $1 FOR UPDATE", task_id
        )
        if row is None:
            msg = f"tarefa {task_id} não encontrada"
            raise NotFoundError(msg)
        task = await self._repo.get(task_id)
        if task is None:  # pragma: no cover — corrida teórica
            msg = f"tarefa {task_id} não encontrada"
            raise NotFoundError(msg)
        return task

    @staticmethod
    def _change_payload(
        before: Task,
        *,
        title: str | None,
        description: str | None,
        priority: str | None,
        category: str | None,
        due_date: date | bool | None,
        project_id: UUID | bool | None,
        status: str | None,
    ) -> dict[str, Any]:
        """Compõe o payload do evento ``atualizada`` (histórico imutável).

        ``before`` é o estado ANTERIOR à atualização (comparação campo a
        campo). Eventos de status registram o par anterior/novo (AC-012).
        """
        changes: list[str] = []
        if title is not None and title != before.title:
            changes.append("titulo")
        if description is not None and description != before.description:
            changes.append("descricao")
        if priority is not None and priority != before.priority:
            changes.append("prioridade")
        if category is not None and category != before.category:
            changes.append("categoria")
        if due_date is not None:
            changes.append("prazo")
        if (
            project_id is not None
            and project_id is not False
            and project_id != before.project_id
        ):
            changes.append("projeto")
        status_changed = status is not None and status != before.status
        if status_changed:
            changes.append("status")
        payload: dict[str, Any] = {"changes": changes}
        if status_changed:
            assert status is not None
            payload["previous_status"] = before.status
            payload["new_status"] = status
        return payload

    async def _view(self, task: Task) -> TaskView:
        project_name = (
            await self._repo.project_name(task.project_id)
            if task.project_id is not None
            else None
        )
        return TaskView(task=task, project_name=project_name)


__all__ = [
    "TASK_CREATE_JOB",
    "ProjectView",
    "TaskService",
    "TaskView",
    "allowed_next_statuses",
]
