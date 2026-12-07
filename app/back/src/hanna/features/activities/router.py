"""Rotas de atividades e auditoria (plano §4.2 — passo 11).

``GET /activities`` • ``GET /activities/{id}`` — REQ-014, RNF-005,
AC-015/021/024. Router apenas valida contratos e chama o Service.
"""

# SDD: REQ-014, RNF-005, AC-015, AC-021, AC-024
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from hanna.features.activities.dependencies import get_activity_service
from hanna.features.activities.dto import (
    ActivityDetailResponse,
    ActivityEventResponse,
    ActivityListResponse,
    ActivityResponse,
)
from hanna.features.activities.service import ActivityDetail, ActivityService

router = APIRouter(prefix="/activities", tags=["activities"])


def _to_response(activity_detail: ActivityDetail) -> ActivityDetailResponse:
    activity = activity_detail.activity
    return ActivityDetailResponse(
        id=activity.id,
        kind=activity.kind,
        status=activity.status,  # type: ignore[arg-type]
        summary=activity.summary,
        payload=activity.payload,
        created_at=activity.created_at,
        updated_at=activity.updated_at,
        events=[
            ActivityEventResponse(
                id=event.id,
                activity_id=event.activity_id,
                event_type=event.event_type,
                payload=event.payload,
                created_at=event.created_at,
            )
            for event in activity_detail.events
        ],
    )


@router.get(
    "",
    response_model=ActivityListResponse,
    status_code=status.HTTP_200_OK,
    summary="Lista atividades",
    responses={401: {"description": "Sem sessão válida"}},
)
async def list_activities(
    service: ActivityService = Depends(get_activity_service),
    kind: Annotated[str | None, Query(max_length=100)] = None,
    status_filter: Annotated[
        str | None,
        Query(
            alias="status",
            pattern="^(EM_ANDAMENTO|CONCLUIDA|FALHOU|CANCELADA)$",
        ),
    ] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ActivityListResponse:
    """Retorna atividades paginadas com filtros opcionais (AC-021)."""
    items, total = await service.list_page(
        kind=kind, status=status_filter, limit=limit, offset=offset
    )
    return ActivityListResponse(
        items=[
            ActivityResponse(
                id=activity.id,
                kind=activity.kind,
                status=activity.status,  # type: ignore[arg-type]
                summary=activity.summary,
                payload=activity.payload,
                created_at=activity.created_at,
                updated_at=activity.updated_at,
            )
            for activity in items
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{activity_id}",
    response_model=ActivityDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Obtém atividade com histórico",
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Atividade não encontrada"},
    },
)
async def get_activity(
    activity_id: UUID,
    service: ActivityService = Depends(get_activity_service),
) -> ActivityDetailResponse:
    """Retorna o detalhe da atividade com seu histórico de eventos."""
    return _to_response(await service.get(activity_id))
