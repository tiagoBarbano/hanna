"""Rotas de ferramentas e permissões (plano §4.2).

``GET /tools``, ``PATCH /tools/{id}/permission`` e
``DELETE /tools/{id}/permission`` — RN-001/RN-008, AC-009/024/025.
Router apenas valida contratos e chama o Service.
"""

# SDD: RN-001, RN-008, REQ-009, AC-009, AC-024, AC-025
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from hanna.features.permissions.dependencies import get_tool_service
from hanna.features.permissions.dto import (
    ToolListResponse,
    ToolPermissionResponse,
    ToolPermissionUpdateRequest,
    ToolResponse,
)
from hanna.features.permissions.repository import Tool, ToolPermission
from hanna.features.permissions.service import ToolService

router = APIRouter(prefix="/tools", tags=["tools"])


def _group_permissions(
    tools: list[Tool], grants: list[ToolPermission]
) -> list[ToolResponse]:
    grants_by_tool: dict[UUID, list[ToolPermissionResponse]] = {}
    for grant in grants:
        grants_by_tool.setdefault(grant.tool_id, []).append(
            ToolPermissionResponse(
                id=grant.id,
                tool_id=grant.tool_id,
                agent_id=grant.agent_id,
                permission=grant.permission,  # type: ignore[arg-type]
            )
        )
    responses: list[ToolResponse] = []
    for tool in tools:
        responses.append(
            ToolResponse(
                id=tool.id,
                name=tool.name,
                description=tool.description,
                enabled=tool.enabled,
                permissions=grants_by_tool.get(tool.id, []),
            )
        )
    return responses


@router.get(
    "",
    response_model=ToolListResponse,
    status_code=status.HTTP_200_OK,
    summary="Lista ferramentas com permissões individuais",
    responses={401: {"description": "Sem sessão válida"}},
)
async def list_tools(
    service: ToolService = Depends(get_tool_service),
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ToolListResponse:
    """Retorna a allowlist de ferramentas paginada com seus grants."""
    tools, grants, total = await service.list_tools(limit=limit, offset=offset)
    return ToolListResponse(
        items=_group_permissions(tools, grants), total=total, limit=limit, offset=offset
    )


@router.patch(
    "/{tool_id}/permission",
    response_model=ToolPermissionResponse,
    status_code=status.HTTP_200_OK,
    summary="Define a permissão de uma ferramenta (por agente ou global)",
    description=(
        "Ajusta o nível de autonomia (livre/condicionada/protegida) de uma "
        "ferramenta; suporta revogação por agente/ferramenta (RN-001)."
    ),
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Ferramenta não encontrada"},
    },
)
async def update_permission(
    tool_id: UUID,
    payload: ToolPermissionUpdateRequest,
    service: ToolService = Depends(get_tool_service),
) -> ToolPermissionResponse:
    """Atualiza o grant de permissão da ferramenta."""
    grant = await service.update_permission(
        tool_id, permission=payload.permission, agent_id=payload.agent_id
    )
    return ToolPermissionResponse(
        id=grant.id,
        tool_id=grant.tool_id,
        agent_id=grant.agent_id,
        permission=grant.permission,  # type: ignore[arg-type]
    )


# SDD: RN-001, AC-024, REQ-070, AC-083 (integracoes-mcp — revogação de
# grant único: o PATCH vigente só faz upsert; a remoção do grant era
# código morto em ToolService.revoke_permission até esta rota).
@router.delete(
    "/{tool_id}/permission",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoga a permissão de uma ferramenta (por agente ou global)",
    description=(
        "Remove o grant (revogação — RN-001/AC-024); sem grant a ferramenta "
        "deixa de ser disponibilizada (guard nega por default — RN-001). "
        "Idempotente: remove 0 grants quando não há o que revogar."
    ),
    responses={
        401: {"description": "Sem sessão válida"},
    },
)
async def revoke_permission_route(
    tool_id: UUID,
    service: ToolService = Depends(get_tool_service),
    agent_id: Annotated[UUID | None, Query()] = None,
) -> None:
    """Revoga o grant de permissão (global ou por agente)."""
    await service.revoke_permission(tool_id, agent_id=agent_id)

