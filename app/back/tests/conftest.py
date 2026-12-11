"""Fixtures compartilhadas (testcontainers pgvector + migrations Alembic)."""

import asyncio
import os
import subprocess
import sys
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
import pytest
import pytest_asyncio
from fastapi import FastAPI
from testcontainers.community.postgres import PostgresContainer

from hanna.config.settings import Settings
from hanna.main import create_app
from hanna.shared.db import DatabasePool

PROJECT_ROOT = Path(__file__).resolve().parents[1]

TEST_USERNAME = "owner"
TEST_PASSWORD = "test-password"


@pytest.fixture(scope="session")
def pg_container() -> Iterator[PostgresContainer]:
    """Container PostgreSQL com pgvector para a suíte (session-scoped)."""
    with PostgresContainer(
        image="pgvector/pgvector:pg16",
        username="hanna",
        password="hanna_test",
        dbname="hanna_test",
    ) as container:
        yield container


@pytest.fixture(scope="session")
def migrated_dsn(pg_container: PostgresContainer) -> str:
    """Aplica as migrations Alembic V001–V012 no testcontainer.

    Returns:
        DSN asyncpg do banco migrado (evidência de aplicação das migrations).
    """
    host = pg_container.get_container_host_ip()
    port = pg_container.get_exposed_port(5432)
    dsn = f"postgresql://hanna:hanna_test@{host}:{port}/hanna_test"
    env = {**os.environ, "HANNA_DATABASE_URL": dsn}
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "alembic",
            "-c",
            str(PROJECT_ROOT / "alembic.ini"),
            "upgrade",
            "head",
        ],
        cwd=PROJECT_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, f"alembic falhou:\n{result.stdout}\n{result.stderr}"
    return dsn


@pytest.fixture
def settings(migrated_dsn: str) -> Settings:
    """Settings de teste apontando para o banco migrado."""
    return Settings(
        environment="test",
        database_url=migrated_dsn,
        single_user_username=TEST_USERNAME,
        single_user_password=TEST_PASSWORD,
        secure_cookies=False,
        log_level="WARNING",
    )


@asynccontextmanager
async def lifespan_app(application: FastAPI) -> AsyncIterator[FastAPI]:
    """Executa o lifespan da aplicação numa tarefa dedicada.

    O session manager do servidor MCP (``session_manager.run()``, V-03)
    mantém um cancel scope anyio, que exige a MESMA tarefa na entrada e na
    saída — o pytest-asyncio step-a o gerador assíncrono da fixture em
    tarefas diferentes entre setup e teardown (reproduzido em
    2026-12-11, run integracoes-mcp). A tarefa dedicada garante a
    afinidade do cancel scope.
    """
    started = asyncio.Event()
    shutdown = asyncio.Event()

    async def _run_lifespan() -> None:
        async with application.router.lifespan_context(application):
            started.set()
            await shutdown.wait()

    lifespan_task = asyncio.create_task(_run_lifespan())
    started_wait = asyncio.ensure_future(started.wait())
    await asyncio.wait(
        {started_wait, lifespan_task}, return_when=asyncio.FIRST_COMPLETED
    )
    if not started.is_set():
        # Boot falhou: propaga a exceção do lifespan (antes do yield).
        started_wait.cancel()
        await lifespan_task
    try:
        yield application
    finally:
        shutdown.set()
        await lifespan_task


@pytest_asyncio.fixture
async def app(settings: Settings) -> AsyncIterator[FastAPI]:
    """Aplicação FastAPI com lifespan executado (pool + bootstrap)."""
    async with lifespan_app(create_app(settings)) as application:
        yield application


@pytest_asyncio.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    """Cliente HTTP assíncrono contra a aplicação (sem rede externa)."""
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://test"
    ) as async_client:
        yield async_client


@pytest_asyncio.fixture
async def pool(settings: Settings) -> AsyncIterator[DatabasePool]:
    """Pool asyncpg direto para asserções no banco."""
    database_pool = DatabasePool(settings.database_url)
    await database_pool.init()
    yield database_pool
    await database_pool.close()
