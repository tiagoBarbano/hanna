"""Testes de integração da memória persistente via API (passo 7).

``test_memory_full_crud_and_search`` (AC-006): visualizar, buscar, editar e
excluir memória pela API com controle total do usuário.
``test_memory_semantic_search`` (AC-005): inserção com embeddings reais
(modelo local sentence-transformers) e busca por similaridade no pgvector
(índice HNSW).
"""

# SDD: REQ-005, REQ-006, AC-005, AC-006
from collections.abc import Sequence
from typing import Any
from uuid import UUID

import httpx
from fastapi import FastAPI

from hanna.features.memory.repository import MemoryRepository
from hanna.features.memory.service import MemoryService
from hanna.inference.embeddings import (
    EMBEDDING_DIMENSION,
    LocalEmbeddingClient,
)
from hanna.shared.db import DatabasePool
from tests.conftest import TEST_PASSWORD


class ConstantEmbeddings:
    """Embeddings determinísticos (vetor constante) para o CRUD determinístico."""

    async def embed(self, text: str) -> list[float]:
        return [0.5] * EMBEDDING_DIMENSION

    async def embed_many(self, texts: Sequence[str]) -> list[list[float]]:
        return [[0.5] * EMBEDDING_DIMENSION for _ in texts]


async def _login(client: httpx.AsyncClient) -> None:
    response = await client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD})
    assert response.status_code == 200


async def _clean_memories(pool: DatabasePool) -> None:
    """Isola o teste de memórias residuais (suíte compartilha o testcontainer)."""
    async with pool.connection() as conn:
        await conn.execute("DELETE FROM memories")


class TestMemoryFullCrudAndSearch:
    """CRUD completo + busca pela API (AC-006)."""

    async def test_memory_full_crud_and_search(
        self, app: FastAPI, client: httpx.AsyncClient, pool: DatabasePool
    ) -> None:
        """Criar → listar → buscar → editar → excluir memória via API."""
        await _clean_memories(pool)
        app.state.memory_service = MemoryService(
            pool,
            MemoryRepository(pool),
            ConstantEmbeddings(),  # type: ignore[arg-type]
        )
        await _login(client)

        # Criar (embedding gerado localmente na mesma transação — REQ-006).
        created = await client.post(
            "/api/v1/memories",
            json={
                "kind": "preferencia",
                "content": "O usuário prefere respostas curtas.",
            },
        )
        assert created.status_code == 201
        memory_id = UUID(created.json()["id"])
        assert created.json()["kind"] == "preferencia"

        # Listar.
        listed = await client.get("/api/v1/memories")
        assert listed.status_code == 200
        listed_ids = [item["id"] for item in listed.json()["items"]]
        assert str(memory_id) in listed_ids

        # Filtro por kind.
        filtered = await client.get("/api/v1/memories", params={"kind": "fato"})
        assert filtered.status_code == 200
        assert all(item["kind"] == "fato" for item in filtered.json()["items"])

        # Busca semântica (endpoint de busca — REQ-005/006).
        search = await client.get(
            "/api/v1/memories/search", params={"q": "preferências de formato"}
        )
        assert search.status_code == 200
        assert any(
            item["memory"]["id"] == str(memory_id) for item in search.json()["items"]
        )

        # Editar (reindexação transacional do embedding — REQ-006).
        patched = await client.patch(
            f"/api/v1/memories/{memory_id}",
            json={"content": "O usuário prefere respostas em português."},
        )
        assert patched.status_code == 200
        assert patched.json()["content"] == "O usuário prefere respostas em português."
        assert patched.json()["updated_at"] is not None

        # Excluir.
        deleted = await client.delete(f"/api/v1/memories/{memory_id}")
        assert deleted.status_code == 204

        listed_after = await client.get("/api/v1/memories")
        assert str(memory_id) not in [
            item["id"] for item in listed_after.json()["items"]
        ]

    async def test_memory_routes_require_session(
        self, client: httpx.AsyncClient
    ) -> None:
        """Rotas de memória exigem sessão válida (RNF-001, AC-017)."""
        response = await client.get("/api/v1/memories")
        assert response.status_code == 401

    async def test_invalid_kind_is_rejected(
        self, app: FastAPI, client: httpx.AsyncClient, pool: DatabasePool
    ) -> None:
        """Kind fora do domínio (fato/preferencia/episodio) falha no contrato."""
        await _clean_memories(pool)
        app.state.memory_service = MemoryService(
            pool,
            MemoryRepository(pool),
            ConstantEmbeddings(),  # type: ignore[arg-type]
        )
        await _login(client)
        response = await client.post(
            "/api/v1/memories",
            json={"kind": "segredo", "content": "inválido"},
        )
        assert response.status_code == 422


class TestMemorySemanticSearch:
    """Busca semântica com embeddings reais do modelo local (AC-005)."""

    async def test_memory_semantic_search(
        self, app: FastAPI, client: httpx.AsyncClient, pool: DatabasePool
    ) -> None:
        """A memória semanticamente mais próxima da consulta rankeia primeiro."""
        await _clean_memories(pool)
        # Caminho real: LocalEmbeddingClient (sentence-transformers local,
        # RN-009) — nenhuma API de embeddings externa.
        assert isinstance(app.state.embedding_client, LocalEmbeddingClient)
        await _login(client)

        payloads: list[tuple[str, str]] = [
            ("preferencia", "O usuário prefere café sem açúcar e chá verde."),
            ("fato", "A capital da França é Paris."),
            ("episodio", "O usuário adotou um gato chamado Mel em 2024."),
        ]
        for kind, content in payloads:
            response = await client.post(
                "/api/v1/memories", json={"kind": kind, "content": content}
            )
            assert response.status_code == 201

        # Embeddings gravados no banco (384 dims — V004).
        async with pool.connection() as conn:
            count = await conn.fetchval(
                "SELECT COUNT(*) FROM memories WHERE embedding IS NOT NULL"
            )
        assert count >= len(payloads)

        search = await client.get(
            "/api/v1/memories/search",
            params={"q": "qual bebida o usuário gosta de tomar"},
        )
        assert search.status_code == 200
        items: list[dict[str, Any]] = search.json()["items"]
        assert items, "busca semântica não retornou resultados"
        # distances crescentes (ordem HNSW/cosseno).
        distances = [item["distance"] for item in items]
        assert distances == sorted(distances)
        top_content = items[0]["memory"]["content"]
        assert "café" in top_content, (
            f"esperava a memória sobre café como mais próxima, obtive: {top_content!r}"
        )
