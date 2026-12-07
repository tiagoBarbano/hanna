"""Verificação das migrations Alembic V001–V011 aplicadas em testcontainer.

SDD: RN-006, RNF-001, RN-008 (tabelas de identidade e tool_executions — emenda INC-01)
SDD: REQ-016, REQ-020, RN-014 (schedules/schedule_runs — V011)
"""

import asyncpg
import pytest

from hanna.shared.db import DatabasePool

EXPECTED_TABLES = {
    "users",
    "user_sessions",
    "conversations",
    "messages",
    "memories",
    "agents",
    "agent_runs",
    "agent_run_logs",
    "projects",
    "tasks",
    "task_events",
    "approval_requests",
    "tools",
    "tool_permissions",
    "tool_executions",
    "activities",
    "activity_events",
    "notifications",
    "jobs",
    "audit_logs",
    "schedules",
    "schedule_runs",
}


async def test_migrations_apply_all_expected_tables(
    pool: DatabasePool,
) -> None:
    async with pool.connection() as conn:
        rows = await conn.fetch(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
        )
    tables = {row["tablename"] for row in rows}
    assert EXPECTED_TABLES.issubset(tables)


async def test_pgvector_extension_installed(pool: DatabasePool) -> None:
    async with pool.connection() as conn:
        row = await conn.fetchrow(
            "SELECT extname FROM pg_extension WHERE extname = 'vector'"
        )
    assert row is not None


async def test_schedules_have_user_id_fk(pool: DatabasePool) -> None:
    """RN-014: agendamentos e execuções nascem com entidade de usuário."""
    async with pool.connection() as conn:
        rows = await conn.fetch(
            "SELECT table_name FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = 'schedules' "
            "AND column_name = 'user_id'"
        )
    assert len(rows) == 1


async def test_schedule_runs_uniqueness_constraint(pool: DatabasePool) -> None:
    """Unicidade (schedule_id, scheduled_at) — idempotência por ocorrência."""
    async with pool.connection() as conn:
        await conn.execute(
            "INSERT INTO schedules (user_id, title, cron_expression)"
            " SELECT id, 'teste unicidade', '* * * * *' FROM users LIMIT 1"
        )
        row = await conn.fetchrow("SELECT id FROM schedules LIMIT 1")
        schedule_id = row["id"]
        await conn.execute(
            "INSERT INTO schedule_runs (schedule_id, scheduled_at)"
            " VALUES ($1, '2026-12-07T12:00:00+00')",
            schedule_id,
        )
        with pytest.raises(asyncpg.UniqueViolationError):
            await conn.execute(
                "INSERT INTO schedule_runs (schedule_id, scheduled_at)"
                " VALUES ($1, '2026-12-07T12:00:00+00')",
                schedule_id,
            )


async def test_memories_has_vector_column(pool: DatabasePool) -> None:
    async with pool.connection() as conn:
        row = await conn.fetchrow(
            "SELECT attname, format_type(atttypid, atttypmod) AS type "
            "FROM pg_attribute "
            "WHERE attrelid = 'memories'::regclass AND attname = 'embedding'"
        )
    assert row is not None
    assert "vector(384)" in str(row["type"])
