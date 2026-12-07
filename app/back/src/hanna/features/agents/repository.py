"""Repositório de agentes e execuções (asyncpg; plano §4.6).

Tabelas ``agents``/``agent_runs``/``agent_run_logs`` da migration V005
(REQ-007/008): cadastro de agentes, ciclo de vida de execuções
(``QUEUED → RUNNING → SUCCEEDED | FAILED | CANCELLED``) e logs de execução.
"""

# SDD: REQ-007, REQ-008, AC-007, AC-008, AC-015
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

import asyncpg

from hanna.shared.db import DatabasePool
from hanna.shared.mapping import map_rows

_AGENT_COLUMNS = "id, name, specialty, instructions, settings, created_at, updated_at"
_RUN_COLUMNS = (
    "id, agent_id, status, input, result, error, created_at, started_at, finished_at"
)
_LOG_COLUMNS = "id, agent_run_id, level, message, created_at"

#: Estados terminais de uma execução (não aceitam mais transição).
FINAL_RUN_STATUSES = frozenset({"SUCCEEDED", "FAILED", "CANCELLED"})

#: Transições válidas do ciclo de vida (REQ-008; plano §4.4).
_ALLOWED_RUN_TRANSITIONS: dict[str, frozenset[str]] = {
    "QUEUED": frozenset({"RUNNING", "CANCELLED"}),
    "RUNNING": frozenset({"SUCCEEDED", "FAILED", "CANCELLED"}),
    "SUCCEEDED": frozenset(),
    "FAILED": frozenset(),
    "CANCELLED": frozenset(),
}


def allowed_run_transitions(status: str) -> frozenset[str]:
    """Estados alcançáveis a partir de ``status`` (máquina da REQ-008)."""
    return _ALLOWED_RUN_TRANSITIONS.get(status, frozenset())


@dataclass(frozen=True)
class Agent:
    """Entidade de domínio ``Agent`` (REQ-007)."""

    id: UUID
    name: str
    specialty: str
    instructions: str
    settings: dict[str, Any]
    created_at: datetime
    updated_at: datetime | None


@dataclass(frozen=True)
class AgentRun:
    """Entidade de domínio ``AgentRun`` (execução de agente — REQ-008)."""

    id: UUID
    agent_id: UUID
    status: str
    input: dict[str, Any]
    result: dict[str, Any] | None
    error: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


@dataclass(frozen=True)
class AgentRunLog:
    """Linha de log de uma execução (observabilidade — REQ-008)."""

    id: UUID
    agent_run_id: UUID
    level: str
    message: str
    created_at: datetime


class AgentRepository:
    """Persistência de agentes, execuções e logs (REQ-007/008)."""

    def __init__(self, pool: DatabasePool) -> None:
        self._pool = pool

    # ---------------------------------------------------------------- agentes

    async def create(
        self,
        *,
        conn: asyncpg.Connection,
        name: str,
        specialty: str,
        instructions: str,
        settings: dict[str, Any],
    ) -> Agent:
        row = await conn.fetchrow(
            "INSERT INTO agents (name, specialty, instructions, settings)"
            " VALUES ($1, $2, $3, $4)"
            f" RETURNING {_AGENT_COLUMNS}",
            name,
            specialty,
            instructions,
            settings,
        )
        return _row_to_agent(row)  # type: ignore[return-value]

    async def get(self, agent_id: UUID) -> Agent | None:
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                f"SELECT {_AGENT_COLUMNS} FROM agents WHERE id = $1", agent_id
            )
        return _row_to_agent(row)

    async def list_all(self) -> list[Agent]:
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                f"SELECT {_AGENT_COLUMNS} FROM agents ORDER BY created_at"
            )
        return map_rows(rows, _row_to_agent)

    async def update(
        self,
        conn: asyncpg.Connection,
        *,
        agent: Agent,
        name: str | None,
        specialty: str | None,
        instructions: str | None,
        settings: dict[str, Any] | None,
    ) -> Agent:
        sets: list[str] = []
        args: list[Any] = []

        def add(clause: str, value: object) -> None:
            args.append(value)
            sets.append(f"{clause} = ${len(args)}")

        if name is not None:
            add("name", name)
        if specialty is not None:
            add("specialty", specialty)
        if instructions is not None:
            add("instructions", instructions)
        if settings is not None:
            add("settings", settings)

        args.append(agent.id)
        if not sets:
            row = await conn.fetchrow(
                f"SELECT {_AGENT_COLUMNS} FROM agents WHERE id = $1", agent.id
            )
            return _row_to_agent(row)  # type: ignore[return-value]
        sets.append("updated_at = now()")
        row = await conn.fetchrow(
            f"UPDATE agents SET {', '.join(sets)}"
            f" WHERE id = ${len(args)} RETURNING {_AGENT_COLUMNS}",
            *args,
        )
        return _row_to_agent(row)  # type: ignore[return-value]

    async def delete(self, agent_id: UUID) -> None:
        async with self._pool.connection() as conn:
            await conn.execute("DELETE FROM agents WHERE id = $1", agent_id)

    # ----------------------------------------------------------------- runs

    async def create_run(
        self,
        conn: asyncpg.Connection,
        *,
        agent_id: UUID,
        input_data: dict[str, Any],
    ) -> AgentRun:
        row = await conn.fetchrow(
            "INSERT INTO agent_runs (agent_id, status, input)"
            " VALUES ($1, 'QUEUED', $2)"
            f" RETURNING {_RUN_COLUMNS}",
            agent_id,
            input_data,
        )
        return _row_to_run(row)  # type: ignore[return-value]

    async def get_run(self, run_id: UUID) -> AgentRun | None:
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                f"SELECT {_RUN_COLUMNS} FROM agent_runs WHERE id = $1", run_id
            )
        return _row_to_run(row)

    async def list_runs(self, *, agent_id: UUID | None = None) -> list[AgentRun]:
        query = f"SELECT {_RUN_COLUMNS} FROM agent_runs"
        args: list[Any] = []
        if agent_id is not None:
            args.append(agent_id)
            query += f" WHERE agent_id = ${len(args)}"
        query += " ORDER BY created_at DESC"
        async with self._pool.connection() as conn:
            rows = await conn.fetch(query, *args)
        return map_rows(rows, _row_to_run)

    async def transition_run(
        self,
        conn: asyncpg.Connection,
        *,
        run: AgentRun,
        status: str,
        result: dict[str, Any] | None = None,
        error: str | None = None,
        mark_started: bool = False,
        mark_finished: bool = False,
    ) -> AgentRun:
        """Transiciona o estado sob transação (chamado pelo Service).

        ``mark_started``/``mark_finished`` preenchem os timestamps de
        início/fim conforme a transição (plano §4.4).
        """
        args: list[Any] = [run.id, status]
        sets = ["status = $2"]
        if mark_started:
            sets.append("started_at = COALESCE(started_at, now())")
        if mark_finished:
            sets.append("finished_at = now()")
        if result is not None:
            args.append(result)
            sets.append(f"result = ${len(args)}")
        if error is not None:
            args.append(error)
            sets.append(f"error = ${len(args)}")
        row = await conn.fetchrow(
            f"UPDATE agent_runs SET {', '.join(sets)}"
            f" WHERE id = $1 RETURNING {_RUN_COLUMNS}",
            *args,
        )
        return _row_to_run(row)  # type: ignore[return-value]

    async def cancel_run(self, run_id: UUID) -> AgentRun | None:
        """Cancela uma execução ainda ativa (QUEUED/RUNNING) — AC-015."""
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                "SELECT status FROM agent_runs WHERE id = $1 FOR UPDATE", run_id
            )
            if row is None:
                return None
            if row["status"] in FINAL_RUN_STATUSES:
                return _row_to_run(
                    await conn.fetchrow(
                        f"SELECT {_RUN_COLUMNS} FROM agent_runs WHERE id = $1",
                        run_id,
                    )
                )
            updated = await conn.fetchrow(
                f"UPDATE agent_runs SET status = 'CANCELLED',"
                " finished_at = now()"
                f" WHERE id = $1 RETURNING {_RUN_COLUMNS}",
                run_id,
            )
        return _row_to_run(updated)

    # ----------------------------------------------------------------- logs

    async def add_log(
        self,
        conn: asyncpg.Connection,
        *,
        run_id: UUID,
        level: str,
        message: str,
    ) -> AgentRunLog:
        row = await conn.fetchrow(
            "INSERT INTO agent_run_logs (agent_run_id, level, message)"
            " VALUES ($1, $2, $3)"
            f" RETURNING {_LOG_COLUMNS}",
            run_id,
            level,
            message,
        )
        return _row_to_log(row)  # type: ignore[return-value]

    async def logs(self, run_id: UUID) -> list[AgentRunLog]:
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                f"SELECT {_LOG_COLUMNS} FROM agent_run_logs"
                " WHERE agent_run_id = $1 ORDER BY created_at, id",
                run_id,
            )
        return map_rows(rows, _row_to_log)


# ------------------------------------------------------------------ mapeadores


def _row_to_agent(row: asyncpg.Record | None) -> Agent | None:
    if row is None:
        return None
    return Agent(
        id=row["id"],
        name=row["name"],
        specialty=row["specialty"],
        instructions=row["instructions"],
        settings=row["settings"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _row_to_run(row: asyncpg.Record | None) -> AgentRun | None:
    if row is None:
        return None
    return AgentRun(
        id=row["id"],
        agent_id=row["agent_id"],
        status=row["status"],
        input=row["input"],
        result=row["result"],
        error=row["error"],
        created_at=row["created_at"],
        started_at=row["started_at"],
        finished_at=row["finished_at"],
    )


def _row_to_log(row: asyncpg.Record | None) -> AgentRunLog | None:
    if row is None:
        return None
    return AgentRunLog(
        id=row["id"],
        agent_run_id=row["agent_run_id"],
        level=row["level"],
        message=row["message"],
        created_at=row["created_at"],
    )
