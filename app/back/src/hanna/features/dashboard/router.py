"""Rota do dashboard (plano §4.2 — passo 12).

``GET /dashboard`` — agregação dos cinco elementos do REQ-013/AC-014.
Router apenas valida contratos e chama o Service.
"""

# SDD: REQ-013, AC-014
from fastapi import APIRouter, Depends, status

from hanna.features.dashboard.dependencies import get_dashboard_service
from hanna.features.dashboard.dto import (
    DashboardActivityResponse,
    DashboardAgentResponse,
    DashboardNotificationResponse,
    DashboardResponse,
    DashboardScheduleRunResponse,
    DashboardTaskResponse,
    DigestResponse,
)
from hanna.features.dashboard.service import DashboardService, DashboardView

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get(
    "",
    response_model=DashboardResponse,
    status_code=status.HTTP_200_OK,
    summary="Dashboard — cinco elementos do REQ-013",
    responses={401: {"description": "Sem sessão válida"}},
)
async def get_dashboard(
    service: DashboardService = Depends(get_dashboard_service),
) -> DashboardResponse:
    """Saudação contextual, atividades, tarefas prioritárias, notificações
    e agentes ativos (AC-014)."""
    view: DashboardView = await service.assemble()
    return DashboardResponse(
        greeting=view.greeting,
        activities_in_progress=[
            DashboardActivityResponse(
                id=item.id,
                kind=item.kind,
                summary=item.summary,
                status=item.status,
                created_at=item.created_at,
            )
            for item in view.activities_in_progress
        ],
        priority_tasks=[
            DashboardTaskResponse(
                id=item.id,
                title=item.title,
                priority=item.priority,
                status=item.status,
                due_date=item.due_date,
                created_at=item.created_at,
            )
            for item in view.priority_tasks
        ],
        notifications=[
            DashboardNotificationResponse(
                id=item.id,
                kind=item.kind,
                message=item.message,
                created_at=item.created_at,
            )
            for item in view.notifications
        ],
        active_agents=[
            DashboardAgentResponse(
                id=item.id,
                name=item.name,
                run_id=item.run_id,
                run_status=item.run_status,
            )
            for item in view.active_agents
        ],
        recent_schedule_runs=[
            DashboardScheduleRunResponse(
                id=item.id,
                schedule_id=item.schedule_id,
                schedule_title=item.schedule_title,
                scheduled_at=item.scheduled_at,
                finished_at=item.finished_at,
                summary=item.summary,
                status=item.status,
                error=item.error,
            )
            for item in view.recent_schedule_runs
        ],
        digest=(
            DigestResponse(
                status=view.digest.status,
                content=view.digest.content,
                generated_at=view.digest.generated_at,
            )
            if view.digest is not None
            else None
        ),
    )
