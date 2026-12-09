"""Rotas de sites permitidos (plano §4.1 — REST kebab-case sob /api/v1).

``GET/POST /external-sites`` • ``PATCH/DELETE /external-sites/{id}`` —
REQ-022/023/024, AC-035/036/040. Router apenas valida contratos e chama o
Service; todas as rotas exigem sessão (AC-040 — RN-015).
"""

# SDD: REQ-022, REQ-023, REQ-024, RN-015, AC-035, AC-036, AC-040
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from hanna.features.external_sites.dependencies import (
    get_current_user_id,
    get_external_site_service,
)
from hanna.features.external_sites.dto import (
    ExternalSiteCreateRequest,
    ExternalSiteListResponse,
    ExternalSiteResponse,
    ExternalSiteUpdateRequest,
)
from hanna.features.external_sites.repository import ExternalSite
from hanna.features.external_sites.service import ExternalSiteService

router = APIRouter(tags=["external-sites"])


def _to_response(site: ExternalSite) -> ExternalSiteResponse:
    return ExternalSiteResponse(
        id=site.id,
        name=site.name,
        url=site.url,
        enabled=site.enabled,
        created_at=site.created_at,
        updated_at=site.updated_at,
    )


# SDD: REQ-023, AC-035
@router.get("/external-sites", response_model=ExternalSiteListResponse)
async def list_external_sites(
    service: Annotated[ExternalSiteService, Depends(get_external_site_service)],
    user_id: Annotated[UUID, Depends(get_current_user_id)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ExternalSiteListResponse:
    """Lista paginada da allowlist do usuário autenticado."""
    items, total = await service.list_page(user_id=user_id, limit=limit, offset=offset)
    return ExternalSiteListResponse(
        items=[_to_response(site) for site in items], total=total
    )


# SDD: REQ-022, REQ-024, AC-035, AC-036
@router.post(
    "/external-sites",
    response_model=ExternalSiteResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_external_site(
    request: ExternalSiteCreateRequest,
    service: Annotated[ExternalSiteService, Depends(get_external_site_service)],
    user_id: Annotated[UUID, Depends(get_current_user_id)],
) -> ExternalSiteResponse:
    """Cadastra site permitido; 422 para URL não-``https``/host proibido."""
    site = await service.create(user_id=user_id, name=request.name, url=request.url)
    return _to_response(site)


# SDD: REQ-023, REQ-024, AC-036
@router.patch("/external-sites/{site_id}", response_model=ExternalSiteResponse)
async def update_external_site(
    site_id: UUID,
    request: ExternalSiteUpdateRequest,
    service: Annotated[ExternalSiteService, Depends(get_external_site_service)],
    user_id: Annotated[UUID, Depends(get_current_user_id)],
) -> ExternalSiteResponse:
    """Renomear, editar URL (revalida) e desativar/reativar."""
    if request.name is None and request.url is None and request.enabled is not None:
        site = await service.set_enabled(user_id, site_id, enabled=request.enabled)
    else:
        site = await service.update(
            user_id,
            site_id,
            name=request.name,
            url=request.url,
            enabled=request.enabled,
        )
    return _to_response(site)


# SDD: REQ-023, RN-019, Q-T03
@router.delete("/external-sites/{site_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_external_site(
    site_id: UUID,
    service: Annotated[ExternalSiteService, Depends(get_external_site_service)],
    user_id: Annotated[UUID, Depends(get_current_user_id)],
) -> None:
    """Remoção física; 404 se ausente. Histórico de agendamentos intacto."""
    await service.delete(user_id, site_id)
