"""Repositório de tarefas, histórico e projetos (asyncpg; plano §4.6).

Tabelas ``tasks``/``task_events``/``projects`` da migration V006 (REQ-011/012):
tarefa, histórico imutável e projeto mínimo.
"""

# SDD: REQ-011, REQ-012, AC-011, AC-012, AC-013
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from uuid import UUID

import asyncpg

from hanna.shared.db import DatabasePool
from hanna.shared.mapping import map_rows

_TASK_COLUMNS = (
    "id, project_id, title, description, priority, category, status,"
    "due_date, created_at, updated_at"
)
_EVENT_COLUMNS = "id, task_id, event_type, payload, created_at"

_PRIORITIES = frozenset({"baixa", "media", "alta"})
_STATUSES = frozenset({"ABERTA", "EM_ANDAMENTO", "CONCLUIDA", "CANCELADA"})


@dataclass(frozen=True)
class Task:
    """Entidade de domínio ``Task`` (REQ-011)."""

    id: UUID
    project_id: UUID | None
    title: str
    description: str | None
    priority: str
    category: str
    status: str
    due_date: date | None
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class TaskEvent:
    """Evento do histórico imutável de uma tarefa (AC-012)."""

    id: UUID
    task_id: UUID
    event_type: str
    payload: dict[str, Any]
    created_at: datetime


@dataclass(frozen=True)
class Project:
    """Entidade de domínio ``Project`` — projeto mínimo (REQ-011)."""

    id: UUID
    name: str
    created_at: datetime


class TaskRepository:
    """Persistência de tarefas, histórico e projetos (REQ-011/012)."""

    def __init__(self, pool: DatabasePool) -> None:
        self._pool = pool

    # ---------------------------------------------------------------- tarefas

    async def create(
        self,
        conn: asyncpg.Connection,
        *,
        project_id: UUID | None,
        title: str,
        description: str | None,
        priority: str,
        category: str,
        due_date: date | None,
    ) -> Task:
        row = await conn.fetchrow(
            "INSERT INTO tasks (project_id, title, description, priority,"
            " category, status, due_date, updated_at)"
            " VALUES ($1, $2, $3, $4, $5, 'ABERTA', $6, now())"
            f" RETURNING {_TASK_COLUMNS}",
            project_id,
            title,
            description if description is not None else "",  # NOT NULL DEFAULT ''
            priority,
            category,
            due_date,
        )
        return _row_to_task(row)  # type: ignore[return-value]

    async def get(self, task_id: UUID) -> Task | None:
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                f"SELECT {_TASK_COLUMNS} FROM tasks WHERE id = $1", task_id
            )
        return _row_to_task(row)

    async def list_all(
        self, *, status: str | None = None, project_id: UUID | None = None
    ) -> list[Task]:
        query = f"SELECT {_TASK_COLUMNS} FROM tasks"
        clauses: list[str] = []
        args: list[Any] = []
        if status is not None:
            args.append(status)
            clauses.append(f"status = ${len(args)}")
        if project_id is not None:
            args.append(project_id)
            clauses.append(f"project_id = ${len(args)}")
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY created_at"
        async with self._pool.connection() as conn:
            rows = await conn.fetch(query, *args)
        return map_rows(rows, _row_to_task)

    async def update_fields(
        self,
        conn: asyncpg.Connection,
        *,
        task: Task,
        title: str | None,
        description: str | None,
        priority: str | None,
        category: str | None,
        due_date: date | bool | None,
        project_id: UUID | bool | None,
    ) -> Task:
        """Atualização parcial sob transação (chamado pelo Service).

        ``due_date``/``project_id`` aceitam ``False`` para limpar (SET NULL).
        """
        sets: list[str] = []
        args: list[Any] = []

        def add(clause: str, value: object) -> None:
            args.append(value)
            sets.append(f"{clause} = ${len(args)}")

        if title is not None:
            add("title", title)
        if description is not None:
            add("description", description)
        if priority is not None:
            add("priority", priority)
        if category is not None:
            add("category", category)
        if due_date is not None:
            add("due_date", None if due_date is False else due_date)
        if project_id is not None:
            add("project_id", None if project_id is False else project_id)

        if not sets:  # nenhuma alteração: mantém updated_at
            row = await conn.fetchrow(
                f"SELECT {_TASK_COLUMNS} FROM tasks WHERE id = $1", task.id
            )
            return _row_to_task(row)  # type: ignore[return-value]

        args.append(task.id)
        sets.append("updated_at = now()")
        row = await conn.fetchrow(
            f"UPDATE tasks SET {', '.join(sets)}"
            f" WHERE id = ${len(args)} RETURNING {_TASK_COLUMNS}",
            *args,
        )
        return _row_to_task(row)  # type: ignore[return-value]

    async def update_status(
        self, conn: asyncpg.Connection, *, task: Task, status: str
    ) -> Task:
        """Transiciona o status sob transação (chamado pelo Service)."""
        row = await conn.fetchrow(
            f"UPDATE tasks SET status = $2, updated_at = now()"
            f" WHERE id = $1 RETURNING {_TASK_COLUMNS}",
            task.id,
            status,
        )
        return _row_to_task(row)  # type: ignore[return-value]

    async def delete(self, task_id: UUID) -> None:
        async with self._pool.connection() as conn:
            await conn.execute("DELETE FROM tasks WHERE id = $1", task_id)

    async def project_exists(self, conn: asyncpg.Connection, project_id: UUID) -> bool:
        row = await conn.fetchrow(
            "SELECT 1 AS present FROM projects WHERE id = $1", project_id
        )
        return row is not None

    async def project_name(self, project_id: UUID) -> str | None:
        async with self._pool.connection() as conn:
            row: str | None = await conn.fetchval(
                "SELECT name FROM projects WHERE id = $1", project_id
            )
        return row

    # ---------------------------------------------------------------- eventos

    async def record_event(
        self,
        conn: asyncpg.Connection,
        *,
        task_id: UUID,
        event_type: str,
        payload: dict[str, Any],
    ) -> TaskEvent:
        """Registra evento no histórico imutável (mesma transação da mudança)."""
        row = await conn.fetchrow(
            "INSERT INTO task_events (task_id, event_type, payload)"
            " VALUES ($1, $2, $3)"
            f" RETURNING {_EVENT_COLUMNS}",
            task_id,
            event_type,
            payload,
        )
        return _row_to_event(row)  # type: ignore[return-value]

    async def history(self, task_id: UUID) -> list[TaskEvent]:
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                f"SELECT {_EVENT_COLUMNS} FROM task_events"
                " WHERE task_id = $1 ORDER BY created_at, id",
                task_id,
            )
        return map_rows(rows, _row_to_event)

    # -------------------------------------------------------------- projetos

    async def create_project(self, conn: asyncpg.Connection, *, name: str) -> Project:
        row = await conn.fetchrow(
            "INSERT INTO projects (name) VALUES ($1) RETURNING id, name, created_at",
            name,
        )
        return _row_to_project(row)  # type: ignore[return-value]

    async def list_all_projects(self) -> list[Project]:
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                "SELECT id, name, created_at FROM projects ORDER BY created_at"
            )
        return map_rows(rows, _row_to_project)


def validate_task_values(priority: str | None, status: str | None) -> None:
    """Garante domínio fechado de prioridade/status (CHECK da migration V006)."""
    if priority is not None and priority not in _PRIORITIES:
        msg = f"prioridade inválida: {priority}"
        raise ValueError(msg)
    if status is not None and status not in _STATUSES:
        msg = f"status inválido: {status}"
        raise ValueError(msg)


# ------------------------------------------------------------------ mapeadores


def _row_to_task(row: asyncpg.Record | None) -> Task | None:
    if row is None:
        return None
    return Task(
        id=row["id"],
        project_id=row["project_id"],
        title=row["title"],
        description=row["description"],
        priority=row["priority"],
        category=row["category"],
        status=row["status"],
        due_date=row["due_date"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _row_to_event(row: asyncpg.Record | None) -> TaskEvent | None:
    if row is None:
        return None
    return TaskEvent(
        id=row["id"],
        task_id=row["task_id"],
        event_type=row["event_type"],
        payload=row["payload"],
        created_at=row["created_at"],
    )


def _row_to_project(row: asyncpg.Record | None) -> Project | None:
    if row is None:
        return None
    return Project(id=row["id"], name=row["name"], created_at=row["created_at"])
