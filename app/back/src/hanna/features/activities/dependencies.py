"""Dependências FastAPI da feature de atividades."""

from typing import cast

from fastapi import Request

from hanna.features.activities.service import ActivityService


def get_activity_service(request: Request) -> ActivityService:
    """Retorna o ``ActivityService`` da aplicação."""
    return cast(ActivityService, request.app.state.activity_service)
