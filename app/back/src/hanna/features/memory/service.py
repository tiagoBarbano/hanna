"""Serviço de memória persistente (REQ-005/006, plano §2.6/§4.5).

CRUD completo (fatos/preferências/episódios), busca semântica por embeddings
e reindexação transacional: criação/edição/exclusão atualizam linha e
embedding na MESMA transação do efeito de negócio (sem reindex global no
caminho automático — plano §2.6). A geração de embeddings é local (RN-009).
"""

# SDD: REQ-005, REQ-006, AC-005, AC-006, RN-009
from uuid import UUID

from hanna.features.memory.repository import (
    Memory,
    MemoryKind,
    MemoryRepository,
    ScoredMemory,
)
from hanna.inference.embeddings import EmbeddingClient
from hanna.shared.db import DatabasePool
from hanna.shared.exceptions import NotFoundError
from hanna.shared.logging import get_logger

logger = get_logger(__name__)

#: Kinds válidos de memória (CHECK da V004).
VALID_MEMORY_KINDS = frozenset({"fato", "preferencia", "episodio"})


class MemoryService:
    """CRUD, busca semântica e reindexação transacional de memórias."""

    def __init__(
        self,
        pool: DatabasePool,
        repository: MemoryRepository,
        embeddings: EmbeddingClient,
    ) -> None:
        self._pool = pool
        self._repository = repository
        self._embeddings = embeddings

    async def create(self, *, user_id: UUID, kind: MemoryKind, content: str) -> Memory:
        """Cria memória com embedding gerado localmente na mesma transação."""
        _validate_kind(kind)
        embedding = await self._embeddings.embed(content)
        async with self._pool.transaction() as conn:
            memory = await self._repository.create(
                conn, user_id=user_id, kind=kind, content=content, embedding=embedding
            )
        logger.info("memory_created", memory_id=str(memory.id), kind=kind)
        return memory

    async def update(self, *, memory_id: UUID, content: str) -> Memory:
        """Edita memória; o embedding é reindexado na mesma transação."""
        embedding = await self._embeddings.embed(content)
        async with self._pool.transaction() as conn:
            memory = await self._repository.update(
                conn, memory_id=memory_id, content=content, embedding=embedding
            )
        if memory is None:
            raise NotFoundError("Memory not found", code="memory_not_found")
        logger.info("memory_updated", memory_id=str(memory_id))
        return memory

    async def delete(self, *, memory_id: UUID) -> bool:
        """Exclui memória (linha + embedding, atomicamente — REQ-006)."""
        async with self._pool.transaction() as conn:
            deleted = await self._repository.delete(conn, memory_id=memory_id)
        if deleted:
            logger.info("memory_deleted", memory_id=str(memory_id))
        return deleted

    async def get(self, *, memory_id: UUID, user_id: UUID) -> Memory:
        """Retorna memória pelo id; 404 se não existe ou não pertence ao usuário."""
        memory = await self._repository.find_by_id(memory_id)
        if memory is None or memory.user_id != user_id:
            raise NotFoundError("Memory not found", code="memory_not_found")
        return memory

    async def list_page(
        self,
        *,
        user_id: UUID,
        kind: MemoryKind | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Memory], int]:
        """Lista memórias do usuário paginadas (filtro opcional por kind)."""
        if kind is not None:
            _validate_kind(kind)
        return await self._repository.list_page(
            user_id, kind=kind, limit=limit, offset=offset
        )

    async def search(
        self, *, user_id: UUID, query: str, limit: int = 5
    ) -> list[ScoredMemory]:
        """Busca semântica: embedding da consulta + similaridade pgvector."""
        embedding = await self._embeddings.embed(query)
        return await self._repository.search_similar(
            user_id=user_id, embedding=embedding, limit=limit
        )


def _validate_kind(kind: str) -> None:
    if kind not in VALID_MEMORY_KINDS:
        raise ValueError(f"Invalid memory kind '{kind}'")
