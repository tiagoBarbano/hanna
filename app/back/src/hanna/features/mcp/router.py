"""Rotas admin do servidor MCP (plano §1 — REST sob /api/v1/mcp).

``GET/POST/DELETE /mcp/tokens`` • ``GET/PATCH /mcp/config`` — admin do
dono por sessão cookie (default-deny vigente; ``PROTECTED_PATHS`` do
teste de regressão estendido com ``/api/v1/mcp`` — V-04). Conectores
(CRUD + descoberta/importação) chegam no passo 4.

O router apenas valida contratos e chama os Services; toda alteração é
auditada pelo service (``mcp_token_created/revoked``,
``mcp_server_config_updated`` — sem segredos nos payloads).

# SDD: REQ-062, REQ-063, REQ-064, AC-076, AC-077
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status

from hanna.config.settings import Settings
from hanna.features.mcp.dependencies import (
    get_mcp_admin_service,
    get_mcp_token_service,
)
from hanna.features.mcp.dto import (
    McpConfigResponse,
    McpConfigUpdateRequest,
    McpTokenCreatedResponse,
    McpTokenCreateRequest,
    McpTokenListResponse,
    McpTokenResponse,
)
from hanna.features.mcp.service import McpServerAdminService, McpTokenService

router = APIRouter(tags=["mcp"])


def _app_settings(request: Request) -> Settings:
    """Retorna as settings da aplicação (definidas na fábrica do app)."""
    settings: Settings = request.app.state.settings
    return settings


# SDD: REQ-062, AC-076
@router.get("/mcp/tokens", response_model=McpTokenListResponse)
async def list_mcp_tokens(
    service: Annotated[McpTokenService, Depends(get_mcp_token_service)],
) -> McpTokenListResponse:
    """Lista os tokens do servidor (sem hash/plaintext — RNF-015)."""
    tokens = await service.list_tokens()
    return McpTokenListResponse(
        items=[
            McpTokenResponse(
                id=token.id,
                label=token.label,
                created_at=token.created_at,
                revoked=token.revoked,
            )
            for token in tokens
        ]
    )


# SDD: REQ-062, REQ-063, AC-077
@router.post(
    "/mcp/tokens",
    response_model=McpTokenCreatedResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_mcp_token(
    body: McpTokenCreateRequest,
    service: Annotated[McpTokenService, Depends(get_mcp_token_service)],
) -> McpTokenCreatedResponse:
    """Cria token bearer; o segredo cru é retornado **uma única vez**."""
    created = await service.create(label=body.label)
    return McpTokenCreatedResponse(
        id=created.token.id,
        label=created.token.label,
        created_at=created.token.created_at,
        token=created.plaintext,
    )


# SDD: REQ-062, AC-076
@router.delete("/mcp/tokens/{token_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_mcp_token(
    token_id: UUID,
    service: Annotated[McpTokenService, Depends(get_mcp_token_service)],
) -> None:
    """Revoga um token pelo dono (idempotente; sem corpo de resposta)."""
    await service.revoke(token_id)


# SDD: REQ-064, AC-077
@router.get("/mcp/config", response_model=McpConfigResponse)
async def get_mcp_config(
    admin_service: Annotated[McpServerAdminService, Depends(get_mcp_admin_service)],
    request: Request,
) -> McpConfigResponse:
    """Estado do servidor: toggle no app + camada de deployment (env)."""
    state = await admin_service.get_state()
    return McpConfigResponse(
        enabled=state.enabled,
        deployment_enabled=_app_settings(request).mcp_server_enabled,
    )


# SDD: REQ-064, AC-077
@router.patch("/mcp/config", response_model=McpConfigResponse)
async def update_mcp_config(
    body: McpConfigUpdateRequest,
    admin_service: Annotated[McpServerAdminService, Depends(get_mcp_admin_service)],
    request: Request,
) -> McpConfigResponse:
    """Liga/desliga o servidor no app (auditado; efeito imediato)."""
    state = await admin_service.set_enabled(body.enabled)
    return McpConfigResponse(
        enabled=state.enabled,
        deployment_enabled=_app_settings(request).mcp_server_enabled,
    )
