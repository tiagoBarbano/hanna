"""Verificação das migrations Alembic V001–V015 aplicadas em testcontainer.

SDD: RN-006, RNF-001, RN-008 (tabelas de identidade e tool_executions — emenda INC-01)
SDD: REQ-016, REQ-020, RN-014 (schedules/schedule_runs — V011)
SDD: REQ-022, REQ-025, RN-019 (external_sites + CHECK estendido — V012)
SDD: REQ-072, REQ-074, RN-030 (inference_models + seleção em conversas — V015)
"""

import asyncpg
import pytest

from hanna.shared.db import DatabasePool
from hanna.shared.security import hash_password
from tests.conftest import TEST_PASSWORD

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
    "external_sites",
    "inference_models",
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
    """Unicidade (schedule_id, scheduled_at) — idempotência por ocorrência.

    S-03: autossuficiente em relação à ordem de execução — garante um
    usuário no banco antes de inserir o agendamento (antes dependia de
    outro teste ter criado o usuário; falhava com ``test_migrations.py``
    isolado em banco sem usuário).
    """
    async with pool.connection() as conn:
        user_id = await conn.fetchval("SELECT id FROM users LIMIT 1")
        if user_id is None:
            # Hash válido: ``find_single_user`` retorna o usuário mais
            # antigo (RN-006); apenas garante a existências de um usuário.
            user_id = await conn.fetchval(
                "INSERT INTO users (username, password_hash)"
                " VALUES ('seed-test-user', $1) RETURNING id",
                hash_password(TEST_PASSWORD),
            )
        row = await conn.fetchrow(
            "INSERT INTO schedules (user_id, title, cron_expression)"
            " VALUES ($1, 'teste unicidade', '* * * * *') RETURNING id",
            user_id,
        )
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


# SDD: REQ-022, RN-014, RN-018 (V012)
async def test_external_sites_have_user_id_fk(pool: DatabasePool) -> None:
    """RN-014/RN-018: allowlist nasce com entidade de usuário (FK)."""
    async with pool.connection() as conn:
        row = await conn.fetchrow(
            "SELECT tc.constraint_name FROM information_schema.table_constraints tc"
            " JOIN information_schema.key_column_usage kcu"
            "   ON tc.constraint_name = kcu.constraint_name"
            " WHERE tc.table_name = 'external_sites' AND tc.constraint_type ="
            " 'FOREIGN KEY' AND kcu.column_name = 'user_id'"
        )
    assert row is not None


# SDD: REQ-025 (R-06 — CHECK coordenado com enum Python/zod)
async def test_schedules_external_provider_check_includes_site(
    pool: DatabasePool,
) -> None:
    """V012: registro fechado de provedores aceita 'coingecko' e 'site'."""
    async with pool.connection() as conn:
        row = await conn.fetchrow(
            "SELECT pg_get_constraintdef(oid) AS definition FROM pg_constraint"
            " WHERE conrelid = 'schedules'::regclass"
            " AND conname = 'schedules_external_provider_check'"
        )
    assert row is not None
    definition = str(row["definition"])
    assert "coingecko" in definition
    assert "site" in definition


# SDD: REQ-072, REQ-074, REQ-076, RN-030 (V015 — ux-navegacao-selecao-modelo)
async def test_inference_models_table_has_selection_columns(
    pool: DatabasePool,
) -> None:
    """V015: registry de modelos + colunas de seleção em conversas."""
    async with pool.connection() as conn:
        cols = await conn.fetch(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = 'conversations' "
            "AND column_name IN ('model_id', 'agent_id')"
        )
    assert {row["column_name"] for row in cols} == {"model_id", "agent_id"}


async def test_inference_models_default_unique_partial_index(
    pool: DatabasePool,
) -> None:
    """RN-030: índice único parcial garante no máximo um padrão no banco."""
    async with pool.connection() as conn:
        row = await conn.fetchrow(
            "SELECT indexdef FROM pg_indexes "
            "WHERE tablename = 'inference_models' "
            "AND indexname = 'uq_inference_models_default'"
        )
    assert row is not None
    definition = str(row["indexdef"])
    assert "UNIQUE" in definition
    assert "WHERE is_default" in definition
