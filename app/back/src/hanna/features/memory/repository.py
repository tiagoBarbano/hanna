"""Repositório de memória persistente com pgvector (plano §2.6/§4.6).

Tabela ``memories`` da migration V004: fatos, preferências e episódios com
``embedding vector(384)`` e índice HNSW (cosine). Toda escrita (criação,
edição, exclusão) acontece DENTRO da transação do chamador, garantindo a
reindexação transacional exigida pelo REQ-006/plano §2.6 — nunca há
"reindex global" no caminho automático.
"""

# SDD: REQ-005, REQ-006, AC-005, AC-006
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

import asyncpg

from hanna.shared.db import DatabasePool
from hanna.shared.mapping import map_rows

_COLUMNS = "id, user_id, kind, content, created_at, updated_at"

#: Kind de memória aceitos (CHECK da V004).
MemoryKind = str  # "fato" | "preferencia" | "episodio"


@dataclass(frozen=True)
class Memory:
    """Entidade de domínio ``Memory`` (fatos/preferências/episódios)."""

    id: UUID
    user_id: UUID
    kind: MemoryKind
    content: str
    created_at: datetime
    updated_at: datetime | None


@dataclass(frozen=True)
class ScoredMemory:
    """Memória com a distância cosseno calculada na busca semântica."""

    memory: Memory
    distance: float


class MemoryRepository:
    """Persistência de memórias e busca vetorial pgvector (HNSW)."""

    def __init__(self, pool: DatabasePool) -> None:
        self._pool = pool

    async def create(
        self,
        conn: asyncpg.Connection,
        *,
        user_id: UUID,
        kind: MemoryKind,
        content: str,
        embedding: list[float],
    ) -> Memory:
        """Cria memória com embedding DENTRO da transação do chamador."""
        row = await conn.fetchrow(
            "INSERT INTO memories (user_id, kind, content, embedding) "
            "VALUES ($1, $2, $3, $4::vector) "
            f"RETURNING {_COLUMNS}",
            user_id,
            kind,
            content,
            _vector_literal(embedding),
        )
        memory = _row_to_memory(row)
        if memory is None:  # pragma: no cover — INSERT RETURNING sempre retorna
            raise RuntimeError("INSERT em memories não retornou linha")
        return memory

    async def find_by_id(self, memory_id: UUID) -> Memory | None:
        """Busca memória por id (sem o embedding)."""
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                f"SELECT {_COLUMNS} FROM memories WHERE id = $1", memory_id
            )
        return _row_to_memory(row)

    async def list_page(
        self,
        user_id: UUID,
        *,
        kind: MemoryKind | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Memory], int]:
        """Lista memórias do usuário (filtro opcional por kind) com total."""
        clauses = ["user_id = $1"]
        params: list[Any] = [user_id]
        if kind is not None:
            params.append(kind)
            clauses.append(f"kind = ${len(params)}")
        where = " AND ".join(clauses)
        params.extend([limit, offset])
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                f"SELECT {_COLUMNS} FROM memories WHERE {where} "
                "ORDER BY created_at DESC "
                f"LIMIT ${len(params) - 1} OFFSET ${len(params)}",
                *params,
            )
            total = await conn.fetchval(
                f"SELECT COUNT(*) FROM memories WHERE {where}", *params[:-2]
            )
        return map_rows(rows, _row_to_memory), int(total or 0)

    async def update(
        self,
        conn: asyncpg.Connection,
        *,
        memory_id: UUID,
        content: str,
        embedding: list[float],
    ) -> Memory | None:
        """Atualiza conteúdo e embedding na MESMA transação (REQ-006)."""
        row = await conn.fetchrow(
            "UPDATE memories SET content = $2, embedding = $3::vector, "
            "updated_at = now() WHERE id = $1 "
            f"RETURNING {_COLUMNS}",
            memory_id,
            content,
            _vector_literal(embedding),
        )
        return _row_to_memory(row)

    async def delete(self, conn: asyncpg.Connection, *, memory_id: UUID) -> bool:
        """Exclui a memória (linha e embedding somem juntos — REQ-006)."""
        result = await conn.execute("DELETE FROM memories WHERE id = $1", memory_id)
        return int(result.split()[-1]) == 1

    async def search_similar(
        self,
        *,
        user_id: UUID,
        embedding: list[float],
        limit: int = 5,
    ) -> list[ScoredMemory]:
        """Busca semântica por similaridade de cosseno (índice HNSW).

        Args:
            user_id: Dono da memória (isolamento por usuário, RN-006).
            embedding: Vetor da consulta (384 dims).
            limit: Quantidade máxima de resultados.

        Returns:
            Memórias ordenadas da mais próxima (distância menor) à consulta.
        """
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                f"SELECT {_COLUMNS}, embedding <=> $2::vector AS distance "
                "FROM memories WHERE user_id = $1 AND embedding IS NOT NULL "
                "ORDER BY embedding <=> $2::vector "
                "LIMIT $3",
                user_id,
                _vector_literal(embedding),
                limit,
            )
        return [
            ScoredMemory(
                memory=Memory(
                    id=row["id"],
                    user_id=row["user_id"],
                    kind=row["kind"],
                    content=row["content"],
                    created_at=row["created_at"],
                    updated_at=row["updated_at"],
                ),
                distance=float(row["distance"]),
            )
            for row in rows
        ]


def _vector_literal(embedding: list[float]) -> str:
    """Serializa o vetor no formato de texto aceito pelo pgvector."""
    return "[" + ",".join(repr(value) for value in embedding) + "]"


def _row_to_memory(row: asyncpg.Record | None) -> Memory | None:
    if row is None:
        return None
    return Memory(
        id=row["id"],
        user_id=row["user_id"],
        kind=row["kind"],
        content=row["content"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )
