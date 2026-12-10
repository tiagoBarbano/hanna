"""Rotas de agendamentos e execuções (plano §4.1).

``GET/POST /schedules`` • ``GET/PATCH /schedules/{id}`` •
``POST /schedules/{id}/pause|cancel`` • ``GET /schedules/{id}/runs`` •
``GET /schedule-runs/{id}`` • ``POST /schedule-runs/{id}/cancel`` —
REQ-016..021, AC-027/031/032. Router apenas valida contratos e chama o
Service; os pontos de entrada de ``create_schedule`` são este router e o
executor de propostas do chat (apenas após aprovação humana explícita —
RN-012, verificado por ``test_schedule_no_autonomous_creation``).
"""

# SDD: REQ-016, REQ-017, REQ-019, REQ-020, RN-012, AC-027, AC-031, AC-032
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from hanna.features.schedules.dependencies import (
    get_current_user_id,
    get_schedule_service,
)
from hanna.features.schedules.dto import (
    ScheduleCreateRequest,
    ScheduleListResponse,
    ScheduleResponse,
    ScheduleRunListResponse,
    ScheduleRunResponse,
    ScheduleUpdateRequest,
)
from hanna.features.schedules.repository import Schedule, ScheduleRun
from hanna.features.schedules.service import ScheduleService

router = APIRouter(tags=["schedules"])


def _to_schedule_response(schedule: Schedule) -> ScheduleResponse:
    return ScheduleResponse(
        id=schedule.id,
        title=schedule.title,
        instructions=schedule.instructions,
        task_kind=schedule.task_kind,  # type: ignore[arg-type]
        cron_expression=schedule.cron_expression,
        timezone=schedule.timezone,
        external_provider=schedule.external_provider,  # type: ignore[arg-type]
        external_config=schedule.external_config,
        status=schedule.status,  # type: ignore[arg-type]
        next_run_at=schedule.next_run_at,
        last_run_at=schedule.last_run_at,
        created_at=schedule.created_at,
        updated_at=schedule.updated_at,
    )


def _to_run_response(run: ScheduleRun) -> ScheduleRunResponse:
    return ScheduleRunResponse(
        id=run.id,
        schedule_id=run.schedule_id,
        scheduled_at=run.scheduled_at,
        status=run.status,  # type: ignore[arg-type]
        result=run.result,
        error=run.error,
        activity_id=run.activity_id,
        job_id=run.job_id,
        started_at=run.started_at,
        finished_at=run.finished_at,
        created_at=run.created_at,
        updated_at=run.updated_at,
    )


# ------------------------------------------------------------------ agendamentos


@router.get(
    "/schedules",
    response_model=ScheduleListResponse,
    summary="Lista agendamentos",
    responses={401: {"description": "Sem sessão válida"}},
)
async def list_schedules(
    service: ScheduleService = Depends(get_schedule_service),
    status_filter: Annotated[
        str | None,
        Query(alias="status", pattern="^(ATIVO|PAUSADO|CANCELADO)$"),
    ] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ScheduleListResponse:
    """Retorna agendamentos paginados com filtro opcional por status."""
    items, total = await service.list_page(
        status=status_filter, limit=limit, offset=offset
    )
    return ScheduleListResponse(
        items=[_to_schedule_response(item) for item in items], total=total
    )


@router.post(
    "/schedules",
    response_model=ScheduleResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Cria agendamento (autenticado)",
    responses={
        401: {"description": "Sem sessão válida"},
        409: {"description": "comando_local desabilitado (default-deny)"},
        422: {"description": "Cron/timezone inválidos"},
    },
)
async def create_schedule(
    body: ScheduleCreateRequest,
    service: ScheduleService = Depends(get_schedule_service),
    user_id: UUID = Depends(get_current_user_id),
) -> ScheduleResponse:
    """Cria agendamento validado (cron + timezone) com ``next_run_at``."""
    schedule = await service.create_schedule(
        user_id=user_id,
        title=body.title,
        instructions=body.instructions,
        task_kind=body.task_kind,
        cron_expression=body.cron_expression,
        timezone=body.timezone,
        external_provider=body.external_provider,
        external_config=body.external_config,
    )
    return _to_schedule_response(schedule)


@router.get(
    "/schedules/{schedule_id}",
    response_model=ScheduleResponse,
    summary="Obtém agendamento",
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Agendamento não encontrado"},
    },
)
async def get_schedule(
    schedule_id: UUID,
    service: ScheduleService = Depends(get_schedule_service),
) -> ScheduleResponse:
    """Detalhe do agendamento (incl. ``next_run_at``)."""
    return _to_schedule_response(await service.get(schedule_id))


@router.patch(
    "/schedules/{schedule_id}",
    response_model=ScheduleResponse,
    summary="Edita agendamento (premissa P5/V-01)",
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Agendamento não encontrado"},
        409: {"description": "Agendamento cancelado"},
        422: {"description": "Cron/timezone inválidos"},
    },
)
async def update_schedule(
    schedule_id: UUID,
    body: ScheduleUpdateRequest,
    service: ScheduleService = Depends(get_schedule_service),
) -> ScheduleResponse:
    """Edição parcial em ``ATIVO``/``PAUSADO``; recalcula ``next_run_at``
    quando cron/timezone mudam. ``external_provider: null`` explícito limpa
    o acesso externo."""
    fields_set = body.model_fields_set
    provider: str | None | bool = None
    if "external_provider" in fields_set:
        provider = body.external_provider if body.external_provider else False
    return _to_schedule_response(
        await service.update_schedule(
            schedule_id,
            title=body.title,
            instructions=body.instructions,
            task_kind=body.task_kind,
            cron_expression=body.cron_expression,
            timezone=body.timezone,
            external_provider=provider,
            external_config=body.external_config,
        )
    )


@router.post(
    "/schedules/{schedule_id}/pause",
    response_model=ScheduleResponse,
    summary="Pausa agendamento (ATIVO → PAUSADO)",
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Agendamento não encontrado"},
        409: {"description": "Transição inválida"},
    },
)
async def pause_schedule(
    schedule_id: UUID,
    service: ScheduleService = Depends(get_schedule_service),
) -> ScheduleResponse:
    """Pausa: o agendamento deixa de ser enfileirado (REQ-019)."""
    return _to_schedule_response(await service.pause(schedule_id))


@router.post(
    "/schedules/{schedule_id}/cancel",
    response_model=ScheduleResponse,
    summary="Cancela agendamento (terminal)",
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Agendamento não encontrado"},
        409: {"description": "Transição inválida"},
    },
)
async def cancel_schedule(
    schedule_id: UUID,
    service: ScheduleService = Depends(get_schedule_service),
) -> ScheduleResponse:
    """Cancela: ``ATIVO|PAUSADO → CANCELADO`` (terminal; AC-031)."""
    return _to_schedule_response(await service.cancel(schedule_id))


@router.get(
    "/schedules/{schedule_id}/runs",
    response_model=ScheduleRunListResponse,
    summary="Histórico de execuções do agendamento",
    responses={401: {"description": "Sem sessão válida"}},
)
async def list_schedule_runs(
    schedule_id: UUID,
    service: ScheduleService = Depends(get_schedule_service),
    status_filter: Annotated[
        str | None,
        Query(
            alias="status",
            pattern=("^(PENDENTE|EM_ANDAMENTO|CONCLUIDA|FALHOU|CANCELADA)$"),
        ),
    ] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ScheduleRunListResponse:
    """Histórico paginado com estado e resultado (REQ-020/AC-032)."""
    items, total = await service.list_runs(
        schedule_id=schedule_id, status=status_filter, limit=limit, offset=offset
    )
    return ScheduleRunListResponse(
        items=[_to_run_response(item) for item in items], total=total
    )


# -------------------------------------------------------------------- execuções


@router.get(
    "/schedule-runs/{run_id}",
    response_model=ScheduleRunResponse,
    summary="Obtém execução de agendamento",
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Execução não encontrada"},
    },
)
async def get_schedule_run(
    run_id: UUID,
    service: ScheduleService = Depends(get_schedule_service),
) -> ScheduleRunResponse:
    """Detalhe de uma execução."""
    return _to_run_response(await service.get_run(run_id))


@router.post(
    "/schedule-runs/{run_id}/cancel",
    response_model=ScheduleRunResponse,
    summary="Cancela execução pendente",
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Execução não encontrada"},
        409: {"description": "Execução não está pendente"},
    },
)
async def cancel_schedule_run(
    run_id: UUID,
    service: ScheduleService = Depends(get_schedule_service),
) -> ScheduleRunResponse:
    """Cancela execução ``PENDENTE``; ``EM_ANDAMENTO`` não é interrompida."""
    return _to_run_response(await service.cancel_run(run_id))
