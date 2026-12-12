"""Dependências FastAPI da feature de modelos (registry)."""

from typing import cast

from fastapi import Request

from hanna.features.models.service import ModelsService


def get_models_service(request: Request) -> ModelsService:
    """Retorna o ``ModelsService`` da aplicação."""
    return cast(ModelsService, request.app.state.models_service)
