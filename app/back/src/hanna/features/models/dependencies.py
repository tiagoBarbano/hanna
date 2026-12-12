"""Dependências FastAPI da feature de modelos (registry)."""

from typing import cast

from fastapi import Request

from hanna.features.models.device_flow import CopilotDeviceFlow
from hanna.features.models.service import ModelsService


def get_models_service(request: Request) -> ModelsService:
    """Retorna o ``ModelsService`` da aplicação."""
    return cast(ModelsService, request.app.state.models_service)


def get_copilot_device_flow(request: Request) -> CopilotDeviceFlow:
    """Retorna o device flow GitHub Copilot da aplicação (REQ-080)."""
    return cast(CopilotDeviceFlow, request.app.state.copilot_device_flow)
