"""Dependências FastAPI da feature MCP (admin do dono).

# SDD: REQ-062, REQ-064, REQ-065
"""

from typing import cast

from fastapi import Request

from hanna.features.mcp.service import (
    McpConnectorService,
    McpServerAdminService,
    McpTokenService,
)


def get_mcp_token_service(request: Request) -> McpTokenService:
    """Retorna o ``McpTokenService`` da aplicação."""
    return cast(McpTokenService, request.app.state.mcp_token_service)


def get_mcp_admin_service(request: Request) -> McpServerAdminService:
    """Retorna o ``McpServerAdminService`` da aplicação."""
    return cast(McpServerAdminService, request.app.state.mcp_admin_service)


def get_mcp_connector_service(request: Request) -> McpConnectorService:
    """Retorna o ``McpConnectorService`` da aplicação."""
    return cast(McpConnectorService, request.app.state.mcp_connector_service)
