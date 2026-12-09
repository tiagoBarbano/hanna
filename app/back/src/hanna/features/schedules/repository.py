"""Repositório de agendamentos e execuções (asyncpg; tabelas V011).

``ScheduleRepository`` e ``ScheduleRunRepository`` concentram o SQL
parametrizado (padrão ``python-sql-asyncpg.md``): agendamentos criados
explicitamente pelo usuário (RN-012), estado rastreável das execuções
(REQ-020) e unicidade ``(schedule_id, scheduled_at)`` para idempotência
por ocorrência (plano §2.4).
"""

# SDD: REQ-016, REQ-017, REQ-020, RN-012, RN-014, AC-027, AC-032
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

import asyncpg

from hanna.shared.db import DatabasePool
from hanna.shared.mapping import map_rows

#: Statuses de agendamento (decisão do plano §2.6/§3.2).
SCHEDULE_STATUSES = frozenset({"ATIVO", "PAUSADO", "CANCELADO"})

#: Statuses de execução (decisão do plano §2.6/§3.2).
SCHEDULE_RUN_STATUSES = frozenset(
    {"PENDENTE", "EM_ANDAMENTO", "CONCLUIDA", "FALHOU", "CANCELADA"}
)

#: Statuses terminais de execução: não aceitam mais mudanças.
FINAL_RUN_STATUSES = frozenset({"CONCLUIDA", "FALHOU", "CANCELADA"})

#: Tipos de tarefa aceitos (enum fechado — decisão V-02 do gate planValidation).
TASK_KINDS = frozenset({"analise_local", "comando_local"})

#: Provedores externos aceitos (registro fechado — plano §2.2; V-03).
#: SDD: REQ-025 ("site" adicionado pela V012 — espelha o CHECK da migration).
EXTERNAL_PROVIDERS = frozenset({"coingecko", "site"})

_SCHEDULE_COLUMNS = (
    "id, user_id, title, instructions, task_kind, cron_expression, timezone,"
    " external_provider, external_config, status, next_run_at, last_run_at,"
    " created_at, updated_at"
)

_RUN_COLUMNS = (
    "id, schedule_id, scheduled_at, status, result, error, activity_id,"
    " job_id, started_at, finished_at, created_at, updated_at"
)


@dataclass(frozen=True)
class Schedule:
    """Entidade de domínio ``Schedule`` (REQ-016; RN-014)."""

    id: UUID
    user_id: UUID
    title: str
    instructions: str
    task_kind: str
    cron_expression: str
    timezone: str
    external_provider: str | None
    external_config: dict[str, Any]
    status: str
    next_run_at: datetime | None
    last_run_at: datetime | None
    created_at: datetime
    updated_at: datetime | None


@dataclass(frozen=True)
class ScheduleRun:
    """Entidade de domínio ``ScheduleRun`` (REQ-020)."""

    id: UUID
    schedule_id: UUID
    scheduled_at: datetime
    status: str
    result: dict[str, Any] | None
    error: str | None
    activity_id: UUID | None
    job_id: UUID | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime
    updated_at: datetime | None


class ScheduleRepository:
    """Persistência de agendamentos (tabela ``schedules``, V011)."""

    def __init__(self, pool: DatabasePool) -> None:
        self._pool = pool

    async def create(
        self,
        conn: asyncpg.Connection,
        *,
        user_id: UUID,
        title: str,
        instructions: str,
        task_kind: str,
        cron_expression: str,
        timezone: str,
        external_provider: str | None,
        external_config: dict[str, Any] | None,
        next_run_at: datetime,
    ) -> Schedule:
        row = await conn.fetchrow(
            "INSERT INTO schedules (user_id, title, instructions, task_kind,"
            " cron_expression, timezone, external_provider, external_config,"
            " status, next_run_at, updated_at)"
            " VALUES ($1, $2, $3, $4, $5, $6, $7, $8, 'ATIVO', $9, now())"
            f" RETURNING {_SCHEDULE_COLUMNS}",
            user_id,
            title,
            instructions,
            task_kind,
            cron_expression,
            timezone,
            external_provider,
            external_config if external_config is not None else {},
            next_run_at,
        )
        return _row_to_schedule(row)  # type: ignore[return-value]

    async def get(self, schedule_id: UUID) -> Schedule | None:
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                f"SELECT {_SCHEDULE_COLUMNS} FROM schedules WHERE id = $1",
                schedule_id,
            )
        return _row_to_schedule(row)

    async def get_for_update(
        self, conn: asyncpg.Connection, schedule_id: UUID
    ) -> Schedule | None:
        row = await conn.fetchrow(
            f"SELECT {_SCHEDULE_COLUMNS} FROM schedules WHERE id = $1 FOR UPDATE",
            schedule_id,
        )
        return _row_to_schedule(row)

    async def list_page(
        self, *, status: str | None = None, limit: int = 50, offset: int = 0
    ) -> tuple[list[Schedule], int]:
        where = " WHERE status = $1" if status is not None else ""
        params: tuple[object, ...] = (status,) if status is not None else ()
        query = (
            f"SELECT {_SCHEDULE_COLUMNS} FROM schedules{where}"
            " ORDER BY created_at DESC, id DESC"
            f" LIMIT ${len(params) + 1} OFFSET ${len(params) + 2}"
        )
        async with self._pool.connection() as conn:
            rows = await conn.fetch(query, *params, limit, offset)
            total = await conn.fetchval(
                f"SELECT COUNT(*) FROM schedules{where}", *params
            )
        return map_rows(rows, _row_to_schedule), int(total or 0)

    async def update_fields(
        self,
        conn: asyncpg.Connection,
        *,
        schedule: Schedule,
        title: str | None,
        instructions: str | None,
        task_kind: str | None,
        cron_expression: str | None,
        timezone: str | None,
        external_provider: str | bool | None,
        external_config: dict[str, Any] | None,
        next_run_at: datetime | None,
    ) -> Schedule:
        """Atualização parcial sob transação (edição — premissa P5/V-01).

        ``external_provider`` aceita ``False`` para limpar (SET NULL).
        """
        sets: list[str] = []
        args: list[Any] = []

        def add(clause: str, value: object) -> None:
            args.append(value)
            sets.append(f"{clause} = ${len(args)}")

        if title is not None:
            add("title", title)
        if instructions is not None:
            add("instructions", instructions)
        if task_kind is not None:
            add("task_kind", task_kind)
        if cron_expression is not None:
            add("cron_expression", cron_expression)
        if timezone is not None:
            add("timezone", timezone)
        if external_provider is not None:
            add(
                "external_provider",
                None if external_provider is False else external_provider,
            )
        if external_config is not None:
            add("external_config", external_config)
        if next_run_at is not None:
            add("next_run_at", next_run_at)

        if not sets:  # nenhuma alteração: mantém updated_at
            return schedule

        args.append(schedule.id)
        sets.append("updated_at = now()")
        row = await conn.fetchrow(
            f"UPDATE schedules SET {', '.join(sets)}"
            f" WHERE id = ${len(args)} RETURNING {_SCHEDULE_COLUMNS}",
            *args,
        )
        return _row_to_schedule(row)  # type: ignore[return-value]

    async def update_status(
        self, conn: asyncpg.Connection, *, schedule: Schedule, status: str
    ) -> Schedule:
        row = await conn.fetchrow(
            f"UPDATE schedules SET status = $2, updated_at = now()"
            f" WHERE id = $1 RETURNING {_SCHEDULE_COLUMNS}",
            schedule.id,
            status,
        )
        return _row_to_schedule(row)  # type: ignore[return-value]

    async def list_due(
        self, conn: asyncpg.Connection, *, now: datetime
    ) -> list[Schedule]:
        """Agendamentos ``ATIVO`` com ``next_run_at <= now`` (varredura).

        ``FOR UPDATE SKIP LOCKED``: passagens concorrentes/repetidas da
        varredura nunca disputam o mesmo agendamento.
        """
        rows = await conn.fetch(
            f"SELECT {_SCHEDULE_COLUMNS} FROM schedules"
            " WHERE status = 'ATIVO' AND next_run_at <= $1"
            " ORDER BY next_run_at"
            " FOR UPDATE SKIP LOCKED",
            now,
        )
        return map_rows(rows, _row_to_schedule)

    async def mark_last_run(
        self, conn: asyncpg.Connection, *, schedule_id: UUID, at: datetime
    ) -> None:
        await conn.execute(
            "UPDATE schedules SET last_run_at = $2, updated_at = now() WHERE id = $1",
            schedule_id,
            at,
        )


class ScheduleRunRepository:
    """Persistência de execuções (tabela ``schedule_runs``, V011)."""

    def __init__(self, pool: DatabasePool) -> None:
        self._pool = pool

    async def create(
        self,
        conn: asyncpg.Connection,
        *,
        schedule_id: UUID,
        scheduled_at: datetime,
        job_id: UUID | None = None,
    ) -> ScheduleRun:
        """Cria execução ``PENDENTE`` (unicidade por ocorrência — V011)."""
        row = await conn.fetchrow(
            "INSERT INTO schedule_runs (schedule_id, scheduled_at, job_id)"
            " VALUES ($1, $2, $3)"
            f" RETURNING {_RUN_COLUMNS}",
            schedule_id,
            scheduled_at,
            job_id,
        )
        return _row_to_run(row)  # type: ignore[return-value]

    async def get(self, run_id: UUID) -> ScheduleRun | None:
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                f"SELECT {_RUN_COLUMNS} FROM schedule_runs WHERE id = $1", run_id
            )
        return _row_to_run(row)

    async def get_for_update(
        self, conn: asyncpg.Connection, run_id: UUID
    ) -> ScheduleRun | None:
        row = await conn.fetchrow(
            f"SELECT {_RUN_COLUMNS} FROM schedule_runs WHERE id = $1 FOR UPDATE",
            run_id,
        )
        return _row_to_run(row)

    async def get_by_occurrence(
        self, schedule_id: UUID, scheduled_at: datetime
    ) -> ScheduleRun | None:
        """Localiza a execução de uma ocorrência (idempotência do runner)."""
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                f"SELECT {_RUN_COLUMNS} FROM schedule_runs"
                " WHERE schedule_id = $1 AND scheduled_at = $2",
                schedule_id,
                scheduled_at,
            )
        return _row_to_run(row)

    async def list_page(
        self,
        *,
        schedule_id: UUID | None = None,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[ScheduleRun], int]:
        conditions: list[str] = []
        params: list[object] = []
        if schedule_id is not None:
            params.append(schedule_id)
            conditions.append(f"schedule_id = ${len(params)}")
        if status is not None:
            params.append(status)
            conditions.append(f"status = ${len(params)}")
        where = f" WHERE {' AND '.join(conditions)}" if conditions else ""
        query = (
            f"SELECT {_RUN_COLUMNS} FROM schedule_runs{where}"
            " ORDER BY scheduled_at DESC, id DESC"
            f" LIMIT ${len(params) + 1} OFFSET ${len(params) + 2}"
        )
        async with self._pool.connection() as conn:
            rows = await conn.fetch(query, *params, limit, offset)
            total = await conn.fetchval(
                f"SELECT COUNT(*) FROM schedule_runs{where}", *params
            )
        return map_rows(rows, _row_to_run), int(total or 0)

    async def transition(
        self,
        conn: asyncpg.Connection,
        *,
        run: ScheduleRun,
        status: str,
        result: dict[str, Any] | None = None,
        error: str | None = None,
        activity_id: UUID | None = None,
        mark_started: bool = False,
        mark_finished: bool = False,
    ) -> ScheduleRun:
        """Transiciona o estado sob transação (chamado pelo Service/runner)."""
        sets: list[str] = []
        args: list[Any] = []

        def add(clause: str, value: object) -> None:
            args.append(value)
            sets.append(f"{clause} = ${len(args)}")

        add("status", status)
        sets.append("updated_at = now()")
        if result is not None:
            add("result", result)
        if error is not None:
            add("error", error)
        if activity_id is not None:
            add("activity_id", activity_id)
        if mark_started:
            sets.append("started_at = COALESCE(started_at, now())")
        if mark_finished:
            sets.append("finished_at = COALESCE(finished_at, now())")
        args.append(run.id)
        row = await conn.fetchrow(
            f"UPDATE schedule_runs SET {', '.join(sets)}"
            f" WHERE id = ${len(args)} RETURNING {_RUN_COLUMNS}",
            *args,
        )
        return _row_to_run(row)  # type: ignore[return-value]


def validate_schedule_values(
    *,
    status: str | None = None,
    task_kind: str | None = None,
    external_provider: str | None = None,
) -> None:
    """Garante domínio fechado dos enums (CHECKs da migration V011)."""
    if status is not None and status not in SCHEDULE_STATUSES:
        msg = f"status de agendamento inválido: {status}"
        raise ValueError(msg)
    if task_kind is not None and task_kind not in TASK_KINDS:
        msg = f"task_kind inválido: {task_kind}"
        raise ValueError(msg)
    if external_provider is not None and external_provider not in EXTERNAL_PROVIDERS:
        msg = f"provedor externo inválido: {external_provider}"
        raise ValueError(msg)


def validate_run_transition(current: str, target: str) -> None:
    """Máquina de estados de execução (plano §2.6).

    ``PENDENTE → EM_ANDAMENTO → CONCLUIDA | FALHOU``; cancelamento de
    pendente (``PENDENTE → CANCELADA``); terminais não saem.
    """
    allowed: dict[str, frozenset[str]] = {
        "PENDENTE": frozenset({"EM_ANDAMENTO", "CANCELADA"}),
        "EM_ANDAMENTO": frozenset({"CONCLUIDA", "FALHOU"}),
        "CONCLUIDA": frozenset(),
        "FALHOU": frozenset(),
        "CANCELADA": frozenset(),
    }
    if target not in allowed.get(current, frozenset()):
        msg = f"transição de execução inválida: {current} → {target}"
        raise ValueError(msg)


# ------------------------------------------------------------------ mapeadores


def _row_to_schedule(row: asyncpg.Record | None) -> Schedule | None:
    if row is None:
        return None
    return Schedule(
        id=row["id"],
        user_id=row["user_id"],
        title=row["title"],
        instructions=row["instructions"],
        task_kind=row["task_kind"],
        cron_expression=row["cron_expression"],
        timezone=row["timezone"],
        external_provider=row["external_provider"],
        external_config=row["external_config"],
        status=row["status"],
        next_run_at=row["next_run_at"],
        last_run_at=row["last_run_at"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _row_to_run(row: asyncpg.Record | None) -> ScheduleRun | None:
    if row is None:
        return None
    return ScheduleRun(
        id=row["id"],
        schedule_id=row["schedule_id"],
        scheduled_at=row["scheduled_at"],
        status=row["status"],
        result=row["result"],
        error=row["error"],
        activity_id=row["activity_id"],
        job_id=row["job_id"],
        started_at=row["started_at"],
        finished_at=row["finished_at"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )
