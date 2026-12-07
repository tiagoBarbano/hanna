"""Repositórios de atividades e auditoria (asyncpg, SQL parametrizado).

Passo 11 do plano §7: registro rastreável com histórico e cancelamento
(REQ-014/AC-015), consultas com filtros (AC-021) e auditoria de operações
em ``audit_logs`` (RNF-005).
"""

# SDD: REQ-014, RNF-005, RN-004, AC-015, AC-021
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

import asyncpg

from hanna.shared.db import DatabasePool
from hanna.shared.mapping import map_rows


@dataclass(frozen=True)
class Activity:
    """Entidade de domínio ``Activity`` (estado rastreável, REQ-014)."""

    id: UUID
    kind: str
    status: str
    summary: str
    payload: dict[str, Any]
    created_at: datetime
    updated_at: datetime | None


@dataclass(frozen=True)
class ActivityEvent:
    """Evento do histórico de uma atividade (activity_events)."""

    id: UUID
    activity_id: UUID
    event_type: str
    payload: dict[str, Any]
    created_at: datetime


_ACTIVITY_COLUMNS = "id, kind, status, summary, payload, created_at, updated_at"


class ActivityRepository:
    """Persistência de atividades e seus eventos de histórico."""

    def __init__(self, pool: DatabasePool) -> None:
        self._pool = pool

    async def create(
        self,
        kind: str,
        *,
        summary: str = "",
        payload: dict[str, Any] | None = None,
        status: str = "EM_ANDAMENTO",
    ) -> Activity:
        """Cria uma atividade com estado inicial."""
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                "INSERT INTO activities (kind, status, summary, payload) "
                "VALUES ($1, $2, $3, $4) "
                f"RETURNING {_ACTIVITY_COLUMNS}",
                kind,
                status,
                summary,
                _json(payload),
            )
        activity = _row_to_activity(row)
        if activity is None:  # pragma: no cover — INSERT RETURNING sempre retorna
            raise RuntimeError("INSERT em activities não retornou linha")
        return activity

    async def add_event(
        self,
        activity_id: UUID,
        event_type: str,
        *,
        payload: dict[str, Any] | None = None,
        conn: asyncpg.Connection | None = None,
    ) -> ActivityEvent:
        """Adiciona um evento ao histórico de uma atividade."""
        query = (
            "INSERT INTO activity_events (activity_id, event_type, payload) "
            "VALUES ($1, $2, $3) "
            "RETURNING id, activity_id, event_type, payload, created_at"
        )
        if conn is not None:
            row = await conn.fetchrow(query, activity_id, event_type, _json(payload))
        else:
            async with self._pool.connection() as conn:
                row = await conn.fetchrow(
                    query, activity_id, event_type, _json(payload)
                )
        event = _row_to_event(row)
        if event is None:  # pragma: no cover — INSERT RETURNING sempre retorna
            raise RuntimeError("INSERT em activity_events não retornou linha")
        return event

    async def set_status(
        self,
        activity_id: UUID,
        status: str,
        *,
        summary: str | None = None,
        now: datetime | None = None,
        conn: asyncpg.Connection | None = None,
    ) -> bool:
        """Atualiza o estado (e resumo opcional) de uma atividade."""
        query = (
            "UPDATE activities SET status = $2, "
            "summary = COALESCE($3, summary), updated_at = $4 "
            "WHERE id = $1"
        )
        params: tuple[object, ...] = (
            activity_id,
            status,
            summary,
            now or datetime.now(),
        )
        if conn is not None:
            result = await conn.execute(query, *params)
        else:
            async with self._pool.connection() as conn:
                result = await conn.execute(query, *params)
        return int(result.split()[-1]) == 1

    async def find_by_payload_key(
        self, kind: str, key: str, value: str
    ) -> Activity | None:
        """Busca a atividade mais recente cujo payload possui ``key=value``."""
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                f"SELECT {_ACTIVITY_COLUMNS} FROM activities "
                "WHERE kind = $1 AND payload->>$2 = $3 "
                "ORDER BY created_at DESC LIMIT 1",
                kind,
                key,
                value,
            )
        return _row_to_activity(row)

    async def get(self, activity_id: UUID) -> Activity | None:
        """Obtém uma atividade pelo id (404 quando inexistente)."""
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                f"SELECT {_ACTIVITY_COLUMNS} FROM activities WHERE id = $1",
                activity_id,
            )
        return _row_to_activity(row)

    async def events(self, activity_id: UUID) -> list[ActivityEvent]:
        """Histórico imutável de eventos de uma atividade (REQ-014)."""
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                "SELECT id, activity_id, event_type, payload, created_at "
                "FROM activity_events WHERE activity_id = $1 "
                "ORDER BY created_at, id",
                activity_id,
            )
        return map_rows(rows, _row_to_event)

    async def list_page(
        self,
        *,
        kind: str | None = None,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Activity], int]:
        """Lista atividades paginadas com filtros opcionais e contagem total."""
        conditions: list[str] = []
        params: list[object] = []
        if kind is not None:
            params.append(kind)
            conditions.append(f"kind = ${len(params)}")
        if status is not None:
            params.append(status)
            conditions.append(f"status = ${len(params)}")
        where = f" WHERE {' AND '.join(conditions)}" if conditions else ""
        limit_param = len(params) + 1
        offset_param = len(params) + 2
        query = (
            f"SELECT {_ACTIVITY_COLUMNS} FROM activities{where} "
            f"ORDER BY created_at DESC, id DESC "
            f"LIMIT ${limit_param} OFFSET ${offset_param}"
        )
        async with self._pool.connection() as conn:
            rows = await conn.fetch(query, *params, limit, offset)
            total = await conn.fetchval(
                f"SELECT COUNT(*) FROM activities{where}", *params
            )
        return map_rows(rows, _row_to_activity), int(total or 0)


class AuditLogRepository:
    """Persistência de auditoria (audit_logs, RNF-005)."""

    def __init__(self, pool: DatabasePool) -> None:
        self._pool = pool

    async def record(
        self,
        *,
        actor: str = "system",
        action: str,
        target: str | None = None,
        payload: dict[str, Any] | None = None,
        conn: asyncpg.Connection | None = None,
    ) -> None:
        """Registra uma entrada de auditoria."""
        query = (
            "INSERT INTO audit_logs (actor, action, target, payload) "
            "VALUES ($1, $2, $3, $4)"
        )
        params = (actor, action, target, _json(payload))
        if conn is not None:
            await conn.execute(query, *params)
        else:
            async with self._pool.connection() as conn:
                await conn.execute(query, *params)

    async def list_page(
        self,
        *,
        action: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[AuditLogEntry], int]:
        """Lista entradas de auditoria paginadas (filtro opcional por ação)."""
        where = " WHERE action = $1" if action is not None else ""
        params: tuple[object, ...] = (action,) if action is not None else ()
        query = (
            "SELECT id, actor, action, target, payload, created_at "
            f"FROM audit_logs{where} ORDER BY created_at DESC, id DESC "
            f"LIMIT ${len(params) + 1} OFFSET ${len(params) + 2}"
        )
        async with self._pool.connection() as conn:
            rows = await conn.fetch(query, *params, limit, offset)
            total = await conn.fetchval(
                f"SELECT COUNT(*) FROM audit_logs{where}", *params
            )
        return map_rows(rows, _row_to_audit_entry), int(total or 0)


@dataclass(frozen=True)
class AuditLogEntry:
    """Entrada do registro de auditoria (audit_logs)."""

    id: UUID
    actor: str
    action: str
    target: str | None
    payload: dict[str, Any]
    created_at: datetime


def _row_to_audit_entry(row: asyncpg.Record | None) -> AuditLogEntry | None:
    if row is None:
        return None
    return AuditLogEntry(
        id=row["id"],
        actor=row["actor"],
        action=row["action"],
        target=row["target"],
        payload=row["payload"],
        created_at=row["created_at"],
    )


def _json(payload: dict[str, Any] | None) -> dict[str, Any]:
    """Payload pronto para o codec jsonb do pool (dict → jsonb via codec)."""
    return payload if payload is not None else {}


def _row_to_activity(row: asyncpg.Record | None) -> Activity | None:
    if row is None:
        return None
    return Activity(
        id=row["id"],
        kind=row["kind"],
        status=row["status"],
        summary=row["summary"],
        payload=row["payload"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _row_to_event(row: asyncpg.Record | None) -> ActivityEvent | None:
    if row is None:
        return None
    return ActivityEvent(
        id=row["id"],
        activity_id=row["activity_id"],
        event_type=row["event_type"],
        payload=row["payload"],
        created_at=row["created_at"],
    )
