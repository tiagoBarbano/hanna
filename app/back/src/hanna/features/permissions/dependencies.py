"""Dependências FastAPI da feature de permissões."""

from typing import cast

from fastapi import Request

from hanna.features.permissions.service import PermissionGuard, ToolService


def get_tool_service(request: Request) -> ToolService:
    """Retorna o ``ToolService`` da aplicação."""
    return cast(ToolService, request.app.state.tool_service)


def get_permission_guard(request: Request) -> PermissionGuard:
    """Retorna o ``PermissionGuard`` da aplicação."""
    return cast(PermissionGuard, request.app.state.permission_guard)
