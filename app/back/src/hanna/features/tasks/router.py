"""Rotas de tarefas e projetos (plano §4.2).

``GET/POST /tasks`` • ``GET/PATCH/DELETE /tasks/{id}`` •
``GET /tasks/{id}/history`` • ``GET/POST /projects`` — REQ-011/012,
AC-011/012/013. Router apenas valida contratos e chama o Service.
"""

# SDD: REQ-011, REQ-012, AC-011, AC-012, AC-013
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status

from hanna.features.tasks.dependencies import get_task_service
from hanna.features.tasks.dto import (
    ProjectCreateRequest,
    ProjectListResponse,
    ProjectResponse,
    TaskCreateRequest,
    TaskEventResponse,
    TaskHistoryResponse,
    TaskListResponse,
    TaskResponse,
    TaskUpdateRequest,
)
from hanna.features.tasks.repository import TaskEvent
from hanna.features.tasks.service import TaskService, TaskView

router = APIRouter(tags=["tasks"])


def _to_task_response(view: TaskView) -> TaskResponse:
    task = view.task
    return TaskResponse(
        id=task.id,
        project_id=task.project_id,
        project_name=view.project_name,
        title=task.title,
        description=task.description,
        priority=task.priority,  # type: ignore[arg-type]
        category=task.category,
        status=task.status,  # type: ignore[arg-type]
        due_date=task.due_date,
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


def _to_event_response(event: TaskEvent) -> TaskEventResponse:
    return TaskEventResponse(
        id=event.id,
        task_id=event.task_id,
        event_type=event.event_type,
        payload=event.payload,
        created_at=event.created_at,
    )


# --------------------------------------------------------------------- tarefas


@router.get(
    "/tasks",
    response_model=TaskListResponse,
    status_code=status.HTTP_200_OK,
    summary="Lista tarefas",
    responses={401: {"description": "Sem sessão válida"}},
)
async def list_tasks(
    service: TaskService = Depends(get_task_service),
    status_filter: Annotated[
        str | None,
        Query(alias="status", pattern="^(ABERTA|EM_ANDAMENTO|CONCLUIDA|CANCELADA)$"),
    ] = None,
    project_id: Annotated[UUID | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> TaskListResponse:
    """Retorna tarefas com filtro opcional por status/projeto."""
    views = await service.list_all(status=status_filter, project_id=project_id)
    page = views[offset : offset + limit]
    return TaskListResponse(
        items=[_to_task_response(view) for view in page], total=len(views)
    )


@router.post(
    "/tasks",
    response_model=TaskResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Cria tarefa",
    responses={401: {"description": "Sem sessão válida"}},
)
async def create_task(
    body: TaskCreateRequest,
    service: TaskService = Depends(get_task_service),
) -> TaskResponse:
    """Cria tarefa (status ``ABERTA``) com evento no histórico."""
    task = await service.create(
        title=body.title,
        description=body.description,
        priority=body.priority,
        category=body.category or "",
        due_date=body.due_date,
        project_id=body.project_id,
    )
    return _to_task_response(task)


@router.get(
    "/tasks/{task_id}",
    response_model=TaskResponse,
    status_code=status.HTTP_200_OK,
    summary="Obtém tarefa",
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Tarefa não encontrada"},
    },
)
async def get_task(
    task_id: UUID,
    service: TaskService = Depends(get_task_service),
) -> TaskResponse:
    """Retorna a tarefa pelo id."""
    view = await service.get(task_id)
    return _to_task_response(view)


@router.patch(
    "/tasks/{task_id}",
    response_model=TaskResponse,
    status_code=status.HTTP_200_OK,
    summary="Atualiza tarefa",
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Tarefa não encontrada"},
        409: {"description": "Transição de status inválida"},
    },
)
async def update_task(
    task_id: UUID,
    body: TaskUpdateRequest,
    service: TaskService = Depends(get_task_service),
) -> TaskResponse:
    """Atualização parcial (histórico imutável na mesma transação)."""
    task = await service.update(
        task_id,
        title=body.title,
        description=body.description,
        priority=body.priority,
        category=body.category,
        due_date=body.due_date,
        project_id=body.project_id,
        status=body.status,
    )
    view = await service.get(task.id)
    return _to_task_response(view)


@router.delete(
    "/tasks/{task_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Exclui tarefa",
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Tarefa não encontrada"},
    },
)
async def delete_task(
    task_id: UUID,
    service: TaskService = Depends(get_task_service),
) -> Response:
    """Exclui a tarefa (eventos caem em cascata — V006)."""
    await service.delete(task_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/tasks/{task_id}/history",
    response_model=TaskHistoryResponse,
    status_code=status.HTTP_200_OK,
    summary="Histórico de tarefas",
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Tarefa não encontrada"},
    },
)
async def get_task_history(
    task_id: UUID,
    service: TaskService = Depends(get_task_service),
) -> TaskHistoryResponse:
    """Histórico imutável da tarefa (AC-012)."""
    events = await service.history(task_id)
    return TaskHistoryResponse(
        items=[_to_event_response(event) for event in events],
        total=len(events),
    )


# -------------------------------------------------------------------- projetos


@router.get(
    "/projects",
    response_model=ProjectListResponse,
    status_code=status.HTTP_200_OK,
    summary="Lista projetos",
    responses={401: {"description": "Sem sessão válida"}},
)
async def list_projects(
    service: TaskService = Depends(get_task_service),
) -> ProjectListResponse:
    """Retorna os projetos mínimos cadastrados."""
    projects = await service.list_all_projects()
    return ProjectListResponse(
        items=[
            ProjectResponse(id=p.id, name=p.name, created_at=p.created_at)
            for p in projects
        ],
        total=len(projects),
    )


@router.post(
    "/projects",
    response_model=ProjectResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Cria projeto",
    responses={401: {"description": "Sem sessão válida"}},
)
async def create_project(
    body: ProjectCreateRequest,
    service: TaskService = Depends(get_task_service),
) -> ProjectResponse:
    """Cria projeto mínimo (REQ-011)."""
    project = await service.create_project(name=body.name)
    return ProjectResponse(
        id=project.id, name=project.name, created_at=project.created_at
    )


__all__ = ["router"]
