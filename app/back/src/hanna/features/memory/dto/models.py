"""DTOs Pydantic v2 — memória persistente (plano §4.3)."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

MemoryKindDto = Literal["fato", "preferencia", "episodio"]


class MemoryCreateRequest(BaseModel):
    """Corpo de criação de memória."""

    kind: MemoryKindDto = Field(description="fato | preferencia | episodio.")
    content: str = Field(
        min_length=1, max_length=10_000, description="Conteúdo da memória."
    )


class MemoryUpdateRequest(BaseModel):
    """Corpo de edição de memória (reindexação transacional — REQ-006)."""

    content: str = Field(min_length=1, max_length=10_000, description="Novo conteúdo.")


class MemoryResponse(BaseModel):
    """Resposta com uma memória."""

    id: UUID = Field(description="Identificador da memória.")
    kind: MemoryKindDto = Field(description="Tipo da memória.")
    content: str = Field(description="Conteúdo da memória.")
    created_at: datetime = Field(description="Instante de criação.")
    updated_at: datetime | None = Field(
        default=None, description="Última edição, quando houver."
    )


class MemoryListResponse(BaseModel):
    """Listagem paginada de memórias."""

    items: list[MemoryResponse]
    total: int
    limit: int
    offset: int


class MemorySearchRequest(BaseModel):
    """Corpo da busca semântica por embeddings (REQ-005)."""

    query: str = Field(min_length=1, max_length=2_000, description="Consulta.")
    limit: int = Field(default=5, ge=1, le=50)


class MemorySearchItem(BaseModel):
    """Resultado de busca com a distância de similaridade."""

    memory: MemoryResponse
    distance: float = Field(description="Distância cosseno (menor = mais próxima).")


class MemorySearchResponse(BaseModel):
    """Resultados da busca semântica."""

    items: list[MemorySearchItem]
