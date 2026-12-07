"""Pool de conexões asyncpg (padrão ``python-sql-asyncpg.md``)."""

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import asyncpg


async def _init_connection(conn: asyncpg.Connection) -> None:
    """Decodifica json/jsonb como objetos Python (padrão do asyncpg: str)."""
    await conn.set_type_codec(
        "json", encoder=json.dumps, decoder=json.loads, schema="pg_catalog"
    )
    await conn.set_type_codec(
        "jsonb", encoder=json.dumps, decoder=json.loads, schema="pg_catalog"
    )


class DatabasePool:
    """Pool de conexões assíncronas com configuração explícita."""

    def __init__(self, dsn: str, pool_size: int = 20) -> None:
        self._dsn = dsn
        self._pool_size = pool_size
        self._pool: asyncpg.Pool | None = None

    async def init(self) -> None:
        """Cria o pool de conexões."""
        self._pool = await asyncpg.create_pool(
            dsn=self._dsn,
            min_size=1,
            max_size=self._pool_size,
            max_queries=10000,
            max_inactive_connection_lifetime=300.0,
            init=_init_connection,
        )

    async def close(self) -> None:
        """Fecha o pool de conexões."""
        if self._pool is not None:
            await self._pool.close()
            self._pool = None

    @property
    def pool(self) -> asyncpg.Pool:
        """Pool subjacente (erro se ainda não inicializado)."""
        if self._pool is None:
            raise RuntimeError("Database pool not initialized")
        return self._pool

    @asynccontextmanager
    async def connection(self) -> AsyncIterator[asyncpg.Connection]:
        """Adquire uma conexão do pool."""
        async with self.pool.acquire() as conn:
            yield conn

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[asyncpg.Connection]:
        """Adquire uma conexão dentro de uma transação explícita."""
        async with self.connection() as conn, conn.transaction():
            yield conn
