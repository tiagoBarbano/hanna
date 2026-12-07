"""Repositórios de ferramentas, permissões e utilização (asyncpg).

Cobre as tabelas ``tools``, ``tool_permissions`` e ``tool_executions``
(migrations V007; emenda INC-01 do plano).
"""

# SDD: RN-001, RN-008, REQ-009
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

import asyncpg

from hanna.shared.db import DatabasePool
from hanna.shared.mapping import map_rows

PermissionLevel = str  # "LIVRE" | "CONDICIONADA" | "PROTEGIDA" (CHECK no banco)


@dataclass(frozen=True)
class Tool:
    """Entidade de domínio ``Tool`` (allowlist de ferramentas)."""

    id: UUID
    name: str
    description: str
    enabled: bool
    created_at: datetime


@dataclass(frozen=True)
class ToolPermission:
    """Grant de permissão por ferramenta e agente opcional (RN-001)."""

    id: UUID
    tool_id: UUID
    agent_id: UUID | None
    permission: PermissionLevel
    created_at: datetime


@dataclass(frozen=True)
class ToolExecution:
    """Registro de utilização de ferramenta (RN-008; INC-01)."""

    id: UUID
    tool_id: UUID
    agent_run_id: UUID | None
    status: str
    output: str | None
    error: str | None
    started_at: datetime
    finished_at: datetime | None


_TOOL_COLUMNS = "id, name, description, enabled, created_at"
_PERMISSION_COLUMNS = "id, tool_id, agent_id, permission, created_at"
_EXECUTION_COLUMNS = (
    "id, tool_id, agent_run_id, status, output, error, started_at, finished_at"
)


class ToolRepository:
    """Persistência de ferramentas."""

    def __init__(self, pool: DatabasePool) -> None:
        self._pool = pool

    async def find_by_id(self, tool_id: UUID) -> Tool | None:
        """Busca ferramenta por id."""
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                f"SELECT {_TOOL_COLUMNS} FROM tools WHERE id = $1", tool_id
            )
        return _row_to_tool(row)

    async def list_page(
        self, *, limit: int = 50, offset: int = 0
    ) -> tuple[list[Tool], int]:
        """Lista ferramentas paginadas com contagem total."""
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                f"SELECT {_TOOL_COLUMNS} FROM tools ORDER BY name LIMIT $1 OFFSET $2",
                limit,
                offset,
            )
            total = await conn.fetchval("SELECT COUNT(*) FROM tools")
        return map_rows(rows, _row_to_tool), int(total or 0)


class ToolPermissionRepository:
    """Persistência de permissões por ferramenta/agente (revogável — RN-001)."""

    def __init__(self, pool: DatabasePool) -> None:
        self._pool = pool

    async def find(self, tool_id: UUID, agent_id: UUID | None) -> ToolPermission | None:
        """Busca o grant específico (agente+tool ou global quando agent_id é None)."""
        async with self._pool.connection() as conn:
            if agent_id is None:
                row = await conn.fetchrow(
                    f"SELECT {_PERMISSION_COLUMNS} FROM tool_permissions "
                    "WHERE tool_id = $1 AND agent_id IS NULL",
                    tool_id,
                )
            else:
                row = await conn.fetchrow(
                    f"SELECT {_PERMISSION_COLUMNS} FROM tool_permissions "
                    "WHERE tool_id = $1 AND agent_id = $2",
                    tool_id,
                    agent_id,
                )
        return _row_to_permission(row)

    async def list_for_tool(self, tool_id: UUID) -> list[ToolPermission]:
        """Lista todos os grants de uma ferramenta (agente específico e global)."""
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                f"SELECT {_PERMISSION_COLUMNS} FROM tool_permissions "
                "WHERE tool_id = $1 ORDER BY created_at",
                tool_id,
            )
        return map_rows(rows, _row_to_permission)

    async def upsert(
        self, tool_id: UUID, agent_id: UUID | None, permission: PermissionLevel
    ) -> ToolPermission:
        """Cria ou atualiza o grant (chave natural tool_id+agent_id).

        Raises:
            asyncpg.UniqueViolationError: quando não há restrição de unicidade
                disponível no esquema (defensivo; o upsert abaixo é atômico).
        """
        async with self._pool.transaction() as conn:
            if agent_id is None:
                existing = await conn.fetchrow(
                    "SELECT id FROM tool_permissions "
                    "WHERE tool_id = $1 AND agent_id IS NULL FOR UPDATE",
                    tool_id,
                )
            else:
                existing = await conn.fetchrow(
                    "SELECT id FROM tool_permissions "
                    "WHERE tool_id = $1 AND agent_id = $2 FOR UPDATE",
                    tool_id,
                    agent_id,
                )
            if existing is not None:
                row = await conn.fetchrow(
                    "UPDATE tool_permissions SET permission = $3 "
                    "WHERE id = $1 "
                    f"RETURNING {_PERMISSION_COLUMNS}",
                    existing["id"],
                    tool_id,
                    permission,
                )
            else:
                row = await conn.fetchrow(
                    "INSERT INTO tool_permissions (tool_id, agent_id, permission) "
                    "VALUES ($1, $2, $3) "
                    f"RETURNING {_PERMISSION_COLUMNS}",
                    tool_id,
                    agent_id,
                    permission,
                )
        result = _row_to_permission(row)
        if result is None:  # pragma: no cover — INSERT/UPDATE RETURNING sempre retorna
            raise RuntimeError("upsert em tool_permissions não retornou linha")
        return result

    async def revoke(self, tool_id: UUID, agent_id: UUID | None) -> int:
        """Revoga grants (RN-001/AC-024): remove linhas do grant.

        Args:
            tool_id: Ferramenta alvo da revogação.
            agent_id: Agente específico; ``None`` revoga apenas o grant global.

        Returns:
            Quantidade de grants removidos.
        """
        async with self._pool.connection() as conn:
            if agent_id is None:
                result = await conn.execute(
                    "DELETE FROM tool_permissions "
                    "WHERE tool_id = $1 AND agent_id IS NULL",
                    tool_id,
                )
            else:
                result = await conn.execute(
                    "DELETE FROM tool_permissions WHERE tool_id = $1 AND agent_id = $2",
                    tool_id,
                    agent_id,
                )
        return int(result.split()[-1])


class ToolExecutionRepository:
    """Registro de utilização de ferramentas (RN-008; tabela V007/INC-01)."""

    def __init__(self, pool: DatabasePool) -> None:
        self._pool = pool

    async def record(
        self,
        *,
        tool_id: UUID,
        status: str,
        agent_run_id: UUID | None = None,
        output: str | None = None,
        error: str | None = None,
        started_at: datetime | None = None,
        finished_at: datetime | None = None,
        conn: asyncpg.Connection | None = None,
    ) -> ToolExecution:
        """Registra uma utilização de ferramenta (SUCCEEDED/FAILED)."""
        query = (
            "INSERT INTO tool_executions "
            "(tool_id, agent_run_id, status, output, error, started_at, finished_at) "
            "VALUES ($1, $2, $3, $4, $5, COALESCE($6, now()), $7) "
            f"RETURNING {_EXECUTION_COLUMNS}"
        )
        params = (tool_id, agent_run_id, status, output, error, started_at, finished_at)
        if conn is not None:
            row = await conn.fetchrow(query, *params)
        else:
            async with self._pool.connection() as conn:
                row = await conn.fetchrow(query, *params)
        execution = _row_to_execution(row)
        if execution is None:  # pragma: no cover — INSERT RETURNING sempre retorna
            raise RuntimeError("INSERT em tool_executions não retornou linha")
        return execution

    async def list_for_tool(
        self, tool_id: UUID, *, limit: int = 50, offset: int = 0
    ) -> list[ToolExecution]:
        """Lista utilizações recentes de uma ferramenta."""
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                f"SELECT {_EXECUTION_COLUMNS} FROM tool_executions "
                "WHERE tool_id = $1 ORDER BY started_at DESC LIMIT $2 OFFSET $3",
                tool_id,
                limit,
                offset,
            )
        return map_rows(rows, _row_to_execution)


def _row_to_tool(row: asyncpg.Record | None) -> Tool | None:
    if row is None:
        return None
    return Tool(
        id=row["id"],
        name=row["name"],
        description=row["description"],
        enabled=row["enabled"],
        created_at=row["created_at"],
    )


def _row_to_permission(row: asyncpg.Record | None) -> ToolPermission | None:
    if row is None:
        return None
    return ToolPermission(
        id=row["id"],
        tool_id=row["tool_id"],
        agent_id=row["agent_id"],
        permission=row["permission"],
        created_at=row["created_at"],
    )


def _row_to_execution(row: asyncpg.Record | None) -> ToolExecution | None:
    if row is None:
        return None
    return ToolExecution(
        id=row["id"],
        tool_id=row["tool_id"],
        agent_run_id=row["agent_run_id"],
        status=row["status"],
        output=row["output"],
        error=row["error"],
        started_at=row["started_at"],
        finished_at=row["finished_at"],
    )
