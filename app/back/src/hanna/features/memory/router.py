"""Rotas de memória persistente (plano §4.2).

``GET/POST /memories`` • ``GET /memories/search`` • ``PATCH/DELETE
/memories/{id}`` — REQ-005/006, AC-005/006: controle total do usuário
(visualizar, buscar, editar, excluir) com busca semântica por embeddings.
"""

# SDD: REQ-005, REQ-006, AC-005, AC-006
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from hanna.features.auth.dependencies import get_current_session
from hanna.features.auth.service import AuthenticatedSession
from hanna.features.memory.dependencies import get_memory_service
from hanna.features.memory.dto import (
    MemoryCreateRequest,
    MemoryKindDto,
    MemoryListResponse,
    MemoryResponse,
    MemorySearchItem,
    MemorySearchResponse,
    MemoryUpdateRequest,
)
from hanna.features.memory.repository import Memory
from hanna.features.memory.service import MemoryService
from hanna.shared.exceptions import NotFoundError

router = APIRouter(prefix="/memories", tags=["memories"])


def _to_response(memory: Memory) -> MemoryResponse:
    return MemoryResponse(
        id=memory.id,
        kind=memory.kind,  # type: ignore[arg-type]
        content=memory.content,
        created_at=memory.created_at,
        updated_at=memory.updated_at,
    )


@router.get(
    "",
    response_model=MemoryListResponse,
    summary="Lista memórias do usuário",
    responses={401: {"description": "Sem sessão válida"}},
)
async def list_memories(
    service: MemoryService = Depends(get_memory_service),
    session: AuthenticatedSession = Depends(get_current_session),
    kind: Annotated[MemoryKindDto | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> MemoryListResponse:
    """Retorna memórias paginadas (filtro opcional por tipo)."""
    items, total = await service.list_page(
        user_id=session.user.id, kind=kind, limit=limit, offset=offset
    )
    return MemoryListResponse(
        items=[_to_response(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "",
    response_model=MemoryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Cria uma memória",
    description=(
        "O embedding é gerado localmente (RN-009) e gravado na MESMA "
        "transação da linha (reindexação transacional — plano §2.6)."
    ),
    responses={401: {"description": "Sem sessão válida"}},
)
async def create_memory(
    payload: MemoryCreateRequest,
    service: MemoryService = Depends(get_memory_service),
    session: AuthenticatedSession = Depends(get_current_session),
) -> MemoryResponse:
    """Cria fato, preferência ou episódio com embedding local."""
    memory = await service.create(
        user_id=session.user.id, kind=payload.kind, content=payload.content
    )
    return _to_response(memory)


@router.get(
    "/search",
    response_model=MemorySearchResponse,
    summary="Busca semântica por embeddings (pgvector HNSW)",
    responses={401: {"description": "Sem sessão válida"}},
)
async def search_memories(
    service: MemoryService = Depends(get_memory_service),
    session: AuthenticatedSession = Depends(get_current_session),
    q: Annotated[str, Query(min_length=1, max_length=2000)] = "",
    limit: Annotated[int, Query(ge=1, le=50)] = 5,
) -> MemorySearchResponse:
    """Busca memórias por similaridade semântica com a consulta."""
    if not q:
        raise NotFoundError("Query parameter 'q' is required", code="query_required")
    results = await service.search(user_id=session.user.id, query=q, limit=limit)
    return MemorySearchResponse(
        items=[
            MemorySearchItem(memory=_to_response(item.memory), distance=item.distance)
            for item in results
        ]
    )


@router.patch(
    "/{memory_id}",
    response_model=MemoryResponse,
    summary="Edita uma memória",
    description=(
        "Conteúdo e embedding são reindexados na MESMA transação "
        "(REQ-006 — sem reindex global no caminho automático)."
    ),
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Memória não encontrada"},
    },
)
async def update_memory(
    memory_id: UUID,
    payload: MemoryUpdateRequest,
    service: MemoryService = Depends(get_memory_service),
    session: AuthenticatedSession = Depends(get_current_session),
) -> MemoryResponse:
    """Edita o conteúdo e reindexa o embedding transacionalmente."""
    await _authorize(service, memory_id, session)
    memory = await service.update(memory_id=memory_id, content=payload.content)
    return _to_response(memory)


@router.delete(
    "/{memory_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Exclui uma memória",
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Memória não encontrada"},
    },
)
async def delete_memory(
    memory_id: UUID,
    service: MemoryService = Depends(get_memory_service),
    session: AuthenticatedSession = Depends(get_current_session),
) -> None:
    """Exclui a memória (linha e embedding, atomicamente — REQ-006)."""
    await _authorize(service, memory_id, session)
    await service.delete(memory_id=memory_id)


async def _authorize(
    service: MemoryService, memory_id: UUID, session: AuthenticatedSession
) -> None:
    """Garante posse da memória pelo usuário autenticado.

    ``MemoryService.get`` já levanta ``NotFoundError`` (404) quando a memória
    não existe ou não pertence ao usuário — sem re-emissão redundante.
    """
    await service.get(memory_id=memory_id, user_id=session.user.id)
