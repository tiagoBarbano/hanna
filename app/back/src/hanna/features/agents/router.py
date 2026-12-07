"""Rotas de agentes e execuções (plano §4.2).

``GET/POST /agents`` • ``GET/PATCH/DELETE /agents/{id}`` •
``POST /agents/{id}/runs`` • ``GET /agent-runs/{id}`` •
``POST /agent-runs/{id}/cancel`` • ``GET /agent-runs/{id}/logs`` —
REQ-007/008, AC-007/008/015. Router apenas valida contratos e chama o
Service.
"""

# SDD: REQ-007, REQ-008, AC-007, AC-008, AC-015
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status

from hanna.features.agents.dependencies import get_agent_service
from hanna.features.agents.dto import (
    AgentCreateRequest,
    AgentListResponse,
    AgentResponse,
    AgentRunCreateRequest,
    AgentRunLogResponse,
    AgentRunLogsResponse,
    AgentRunResponse,
    AgentUpdateRequest,
)
from hanna.features.agents.repository import Agent, AgentRun, AgentRunLog
from hanna.features.agents.service import AgentService

router = APIRouter(tags=["agents"])


def _to_agent_response(agent: Agent) -> AgentResponse:
    return AgentResponse(
        id=agent.id,
        name=agent.name,
        specialty=agent.specialty,
        instructions=agent.instructions,
        settings=agent.settings,
        created_at=agent.created_at,
        updated_at=agent.updated_at,
    )


def _to_run_response(run: AgentRun) -> AgentRunResponse:
    return AgentRunResponse(
        id=run.id,
        agent_id=run.agent_id,
        status=run.status,  # type: ignore[arg-type]
        input=run.input,
        result=run.result,
        error=run.error,
        created_at=run.created_at,
        started_at=run.started_at,
        finished_at=run.finished_at,
    )


def _to_log_response(log: AgentRunLog) -> AgentRunLogResponse:
    return AgentRunLogResponse(
        id=log.id,
        agent_run_id=log.agent_run_id,
        level=log.level,  # type: ignore[arg-type]
        message=log.message,
        created_at=log.created_at,
    )


# --------------------------------------------------------------------- agentes


@router.get(
    "/agents",
    response_model=AgentListResponse,
    status_code=status.HTTP_200_OK,
    summary="Lista agentes",
    responses={401: {"description": "Sem sessão válida"}},
)
async def list_agents(
    service: AgentService = Depends(get_agent_service),
) -> AgentListResponse:
    """Retorna os agentes cadastrados (REQ-007)."""
    agents = await service.list_all()
    return AgentListResponse(
        items=[_to_agent_response(agent) for agent in agents],
        total=len(agents),
    )


@router.post(
    "/agents",
    response_model=AgentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Cria agente",
    responses={401: {"description": "Sem sessão válida"}},
)
async def create_agent(
    body: AgentCreateRequest,
    service: AgentService = Depends(get_agent_service),
) -> AgentResponse:
    """Cadastra um agente (AC-007)."""
    agent = await service.create(
        name=body.name,
        specialty=body.specialty,
        instructions=body.instructions,
        settings=body.settings,
    )
    return _to_agent_response(agent)


@router.get(
    "/agents/{agent_id}",
    response_model=AgentResponse,
    status_code=status.HTTP_200_OK,
    summary="Obtém agente",
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Agente não encontrado"},
    },
)
async def get_agent(
    agent_id: UUID,
    service: AgentService = Depends(get_agent_service),
) -> AgentResponse:
    """Retorna o agente pelo id."""
    agent = await service.get(agent_id)
    return _to_agent_response(agent)


@router.patch(
    "/agents/{agent_id}",
    response_model=AgentResponse,
    status_code=status.HTTP_200_OK,
    summary="Atualiza agente",
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Agente não encontrado"},
    },
)
async def update_agent(
    agent_id: UUID,
    body: AgentUpdateRequest,
    service: AgentService = Depends(get_agent_service),
) -> AgentResponse:
    """Edita um agente (REQ-007)."""
    agent = await service.update(
        agent_id,
        name=body.name,
        specialty=body.specialty,
        instructions=body.instructions,
        settings=body.settings,
    )
    return _to_agent_response(agent)


@router.delete(
    "/agents/{agent_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoga agente",
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Agente não encontrado"},
    },
)
async def delete_agent(
    agent_id: UUID,
    service: AgentService = Depends(get_agent_service),
) -> Response:
    """Revoga o agente (execuções caem em cascata — V005)."""
    await service.delete(agent_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------- runs


@router.post(
    "/agents/{agent_id}/runs",
    response_model=AgentRunResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Dispara execução de agente",
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Agente não encontrado"},
    },
)
async def start_agent_run(
    agent_id: UUID,
    body: AgentRunCreateRequest,
    service: AgentService = Depends(get_agent_service),
) -> AgentRunResponse:
    """Cria execução ``QUEUED`` + job na mesma transação (AC-008)."""
    run = await service.start_run(agent_id=agent_id, input_data=body.input)
    return _to_run_response(run)


@router.get(
    "/agent-runs/{run_id}",
    response_model=AgentRunResponse,
    status_code=status.HTTP_200_OK,
    summary="Obtém execução de agente",
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Execução não encontrada"},
    },
)
async def get_agent_run(
    run_id: UUID,
    service: AgentService = Depends(get_agent_service),
) -> AgentRunResponse:
    """Retorna a execução pelo id (estado + resultado)."""
    run = await service.get_run(run_id)
    return _to_run_response(run)


@router.get(
    "/agent-runs/{run_id}/logs",
    response_model=AgentRunLogsResponse,
    status_code=status.HTTP_200_OK,
    summary="Logs de execução",
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Execução não encontrada"},
    },
)
async def get_agent_run_logs(
    run_id: UUID,
    service: AgentService = Depends(get_agent_service),
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AgentRunLogsResponse:
    """Retorna os logs da execução (observabilidade — REQ-008)."""
    logs = await service.logs(run_id)
    page = logs[offset : offset + limit]
    return AgentRunLogsResponse(
        items=[_to_log_response(log) for log in page], total=len(logs)
    )


@router.post(
    "/agent-runs/{run_id}/cancel",
    response_model=AgentRunResponse,
    status_code=status.HTTP_200_OK,
    summary="Cancela execução de agente",
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Execução não encontrada"},
        409: {"description": "Execução já está terminal"},
    },
)
async def cancel_agent_run(
    run_id: UUID,
    service: AgentService = Depends(get_agent_service),
) -> AgentRunResponse:
    """Cancela uma execução ativa (AC-015)."""
    run = await service.cancel_run(run_id)
    return _to_run_response(run)


__all__ = ["router"]
