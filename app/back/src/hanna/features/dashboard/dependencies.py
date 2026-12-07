"""Dependências FastAPI da feature de dashboard."""

from typing import cast

from fastapi import Request

from hanna.features.dashboard.service import DashboardService


def get_dashboard_service(request: Request) -> DashboardService:
    """Retorna o ``DashboardService`` da aplicação."""
    return cast(DashboardService, request.app.state.dashboard_service)
