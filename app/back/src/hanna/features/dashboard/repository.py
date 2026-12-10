"""Repositório de agregações do dashboard (asyncpg).

Cinco elementos do REQ-013/AC-014: saudação contextual (montada no
Service), atividades em andamento, tarefas prioritárias, notificações e
agentes ativos (execuções ``QUEUED``/``RUNNING``).
"""

# SDD: REQ-013, AC-014
from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID

from hanna.shared.db import DatabasePool
from hanna.shared.mapping import map_rows


@dataclass(frozen=True)
class DashboardActivity:
    """Atividade em andamento para o dashboard."""

    id: UUID
    kind: str
    summary: str
    status: str
    created_at: datetime


@dataclass(frozen=True)
class DashboardTask:
    """Tarefa prioritária para o dashboard."""

    id: UUID
    title: str
    priority: str
    status: str
    due_date: date | None
    created_at: datetime


@dataclass(frozen=True)
class DashboardNotification:
    """Notificação in-app pendente para o dashboard."""

    id: UUID
    kind: str
    message: str
    created_at: datetime


@dataclass(frozen=True)
class ActiveAgent:
    """Agente com execução ativa (``QUEUED``/``RUNNING``) no momento."""

    id: UUID
    name: str
    run_id: UUID
    run_status: str


@dataclass(frozen=True)
class DashboardScheduleRun:
    """Últimas execuções de agendamento para o dashboard (REQ-028/REQ-035)."""

    id: UUID
    schedule_id: UUID
    schedule_title: str
    scheduled_at: datetime
    finished_at: datetime
    summary: str
    status: str
    error: str | None


class DashboardRepository:
    """Consultas de agregação dos cinco elementos do dashboard."""

    def __init__(self, pool: DatabasePool) -> None:
        self._pool = pool

    async def activities_in_progress(
        self, *, limit: int = 10
    ) -> list[DashboardActivity]:
        """Atividades em andamento (REQ-013)."""
        query = (
            "SELECT id, kind, summary, status, created_at FROM activities "
            "WHERE status = 'EM_ANDAMENTO' "
            "ORDER BY created_at DESC, id DESC LIMIT $1"
        )
        async with self._pool.connection() as conn:
            rows = await conn.fetch(query, limit)
        return map_rows(
            rows,
            lambda row: DashboardActivity(
                id=row["id"],
                kind=row["kind"],
                summary=row["summary"],
                status=row["status"],
                created_at=row["created_at"],
            ),
        )

    async def priority_tasks(self, *, limit: int = 10) -> list[DashboardTask]:
        """Tarefas abertas/em andamento, prioridade alta primeiro (REQ-013)."""
        query = (
            "SELECT id, title, priority, status, due_date, created_at FROM tasks "
            "WHERE status IN ('ABERTA', 'EM_ANDAMENTO') "
            "ORDER BY CASE priority WHEN 'alta' THEN 0 WHEN 'media' THEN 1 "
            "ELSE 2 END, due_date ASC NULLS LAST, created_at ASC LIMIT $1"
        )
        async with self._pool.connection() as conn:
            rows = await conn.fetch(query, limit)
        return map_rows(
            rows,
            lambda row: DashboardTask(
                id=row["id"],
                title=row["title"],
                priority=row["priority"],
                status=row["status"],
                due_date=row["due_date"],
                created_at=row["created_at"],
            ),
        )

    async def notifications(self, *, limit: int = 10) -> list[DashboardNotification]:
        """Notificações in-app não lidas (REQ-013/RN-007)."""
        query = (
            "SELECT id, kind, message, created_at FROM notifications "
            "WHERE read = FALSE ORDER BY created_at DESC, id DESC LIMIT $1"
        )
        async with self._pool.connection() as conn:
            rows = await conn.fetch(query, limit)
        return map_rows(
            rows,
            lambda row: DashboardNotification(
                id=row["id"],
                kind=row["kind"],
                message=row["message"],
                created_at=row["created_at"],
            ),
        )

    async def active_agents(self, *, limit: int = 10) -> list[ActiveAgent]:
        """Agentes com execução ativa no momento (REQ-013)."""
        query = (
            "SELECT DISTINCT ON (a.id) a.id, a.name, r.id AS run_id, "
            "r.status AS run_status FROM agents a "
            "JOIN agent_runs r ON r.agent_id = a.id "
            "WHERE r.status IN ('QUEUED', 'RUNNING') "
            "ORDER BY a.id, r.created_at DESC LIMIT $1"
        )
        async with self._pool.connection() as conn:
            rows = await conn.fetch(query, limit)
        return map_rows(
            rows,
            lambda row: ActiveAgent(
                id=row["id"],
                name=row["name"],
                run_id=row["run_id"],
                run_status=row["run_status"],
            ),
        )

    async def recent_schedule_runs(
        self, *, limit: int = 5
    ) -> list[DashboardScheduleRun]:
        # SDD: REQ-028, REQ-035, AC-042, AC-048
        """Últimas execuções de agendamentos para o dashboard.

        Inclui CONCLUIDA e FALHOU (REQ-035 — falhas destacadas no mural;
        CANCELADA e pendentes continuam fora). Mais recentes primeiro
        (``finished_at DESC``); o resumo vem de ``result->>'summary'``
        com COALESCE e o motivo de falha de ``error`` (V-02 da
        validação do plano).
        """
        query = (
            "SELECT r.id, r.schedule_id, s.title AS schedule_title, "
            "r.scheduled_at, r.finished_at, r.status, r.error, "
            "COALESCE(r.result->>'summary', '') AS summary "
            "FROM schedule_runs r "
            "JOIN schedules s ON s.id = r.schedule_id "
            "WHERE r.status IN ('CONCLUIDA', 'FALHOU') "
            "AND r.finished_at IS NOT NULL "
            "ORDER BY r.finished_at DESC, r.id DESC LIMIT $1"
        )
        async with self._pool.connection() as conn:
            rows = await conn.fetch(query, limit)
        return map_rows(
            rows,
            lambda row: DashboardScheduleRun(
                id=row["id"],
                schedule_id=row["schedule_id"],
                schedule_title=row["schedule_title"],
                scheduled_at=row["scheduled_at"],
                finished_at=row["finished_at"],
                summary=row["summary"],
                status=row["status"],
                error=row["error"],
            ),
        )
