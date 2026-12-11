"""Rotas admin do servidor MCP (plano §1 — REST sob /api/v1/mcp).

``GET/POST/DELETE /mcp/tokens`` • ``GET/PATCH /mcp/config`` — admin do
dono por sessão cookie (default-deny vigente; ``PROTECTED_PATHS`` do
teste de regressão estendido com ``/api/v1/mcp`` — V-04). Conectores
(passo 4): ``/mcp/servers`` CRUD + ``/test`` + ``/import`` + ``/tools``
(REQ-065/066).

O router apenas valida contratos e chama os Services; toda alteração é
auditada pelo service (``mcp_token_created/revoked``,
``mcp_server_config_updated``, ``mcp_server_*``, ``mcp_tools_imported``
— sem segredos nos payloads).

# SDD: REQ-062, REQ-063, REQ-064, REQ-065, REQ-066, AC-076, AC-077, AC-079
"""

from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status

from hanna.config.settings import Settings
from hanna.features.mcp.dependencies import (
    get_mcp_admin_service,
    get_mcp_connector_service,
    get_mcp_token_service,
)
from hanna.features.mcp.dto import (
    McpConfigResponse,
    McpConfigUpdateRequest,
    McpConnectionTestResponse,
    McpImportedToolResponse,
    McpImportResponse,
    McpServerCreateRequest,
    McpServerListResponse,
    McpServerResponse,
    McpServerToolListResponse,
    McpServerToolResponse,
    McpServerUpdateRequest,
    McpTokenCreatedResponse,
    McpTokenCreateRequest,
    McpTokenListResponse,
    McpTokenResponse,
)
from hanna.features.mcp.dto.models import PermissionLevelLiteral
from hanna.features.mcp.repository import UNSET
from hanna.features.mcp.service import (
    McpConnectorService,
    McpServerAdminService,
    McpServerSummary,
    McpTokenService,
)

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


def _server_response(summary: McpServerSummary) -> McpServerResponse:
    """Projeta o summary do service para o contrato da API (sem credencial)."""
    return McpServerResponse(
        id=summary.id,
        name=summary.name,
        url=summary.url,
        enabled=summary.enabled,
        has_credential=summary.has_credential,
        created_at=summary.created_at,
        updated_at=summary.updated_at,
    )


# SDD: REQ-065, AC-079
@router.get("/mcp/servers", response_model=McpServerListResponse)
async def list_mcp_servers(
    service: Annotated[McpConnectorService, Depends(get_mcp_connector_service)],
) -> McpServerListResponse:
    """Lista servidores MCP externos (sem credencial — RNF-015)."""
    servers = await service.list_servers()
    return McpServerListResponse(items=[_server_response(s) for s in servers])


# SDD: REQ-065, REQ-068, AC-079
@router.post(
    "/mcp/servers",
    response_model=McpServerResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_mcp_server(
    body: McpServerCreateRequest,
    service: Annotated[McpConnectorService, Depends(get_mcp_connector_service)],
) -> McpServerResponse:
    """Cadastra servidor externo (URL validada — V-07; credencial no vault)."""
    summary = await service.create_server(body.name, body.url, body.credential)
    return _server_response(summary)


# SDD: REQ-065, REQ-070
@router.patch("/mcp/servers/{server_id}", response_model=McpServerResponse)
async def update_mcp_server(
    server_id: UUID,
    body: McpServerUpdateRequest,
    service: Annotated[McpConnectorService, Depends(get_mcp_connector_service)],
) -> McpServerResponse:
    """Atualização parcial (url/credencial/enabled); ``credential: null``
    remove a credencial."""
    provided = body.model_fields_set
    url_value: str | None = body.url if "url" in provided else None
    enabled_value: bool | None = body.enabled if "enabled" in provided else None
    credential_value: str | None | object = (
        body.credential if "credential" in provided else UNSET
    )
    summary = await service.update_server(
        server_id,
        url=url_value,
        credential=credential_value,
        enabled=enabled_value,
    )
    return _server_response(summary)


# SDD: REQ-065, RN-029
@router.delete("/mcp/servers/{server_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_mcp_server(
    server_id: UUID,
    service: Annotated[McpConnectorService, Depends(get_mcp_connector_service)],
) -> None:
    """Remove o servidor; ferramentas/grants/execuções cascateiam (V014)."""
    await service.delete_server(server_id)


# SDD: REQ-065, AC-079
@router.post("/mcp/servers/{server_id}/test", response_model=McpConnectionTestResponse)
async def test_mcp_server_connection(
    server_id: UUID,
    service: Annotated[McpConnectorService, Depends(get_mcp_connector_service)],
) -> McpConnectionTestResponse:
    """Testa conexão + descoberta real de ferramentas do servidor."""
    tools = await service.test_connection(server_id)
    return McpConnectionTestResponse(
        server_id=server_id, tool_count=len(tools), tools=tools
    )


# SDD: REQ-066, AC-079, AC-083
@router.post("/mcp/servers/{server_id}/import", response_model=McpImportResponse)
async def import_mcp_server_tools(
    server_id: UUID,
    service: Annotated[McpConnectorService, Depends(get_mcp_connector_service)],
) -> McpImportResponse:
    """Importa ferramentas com classificação por annotation (decisão 8)."""
    imported = await service.import_tools(server_id)
    return McpImportResponse(
        server_id=server_id,
        imported=[
            McpImportedToolResponse(
                tool_id=item.tool_id,
                name=item.name,
                external_name=item.external_name,
                permission=cast(PermissionLevelLiteral, item.permission),
            )
            for item in imported
        ],
    )


# SDD: REQ-066, AC-083
@router.get("/mcp/servers/{server_id}/tools", response_model=McpServerToolListResponse)
async def list_mcp_server_tools(
    server_id: UUID,
    service: Annotated[McpConnectorService, Depends(get_mcp_connector_service)],
) -> McpServerToolListResponse:
    """Ferramentas importadas do servidor com grant global atual
    (``None`` = grant revogado — revogação via PATCH /tools/{id}/permission).
    """
    rows = await service.server_tools(server_id)
    return McpServerToolListResponse(
        items=[
            McpServerToolResponse(
                tool_id=view.tool_id,
                name=view.name,
                external_name=view.external_name,
                enabled=view.enabled,
                permission=(
                    cast(PermissionLevelLiteral, view.permission)
                    if view.permission is not None
                    else None
                ),
            )
            for view in rows
        ]
    )
