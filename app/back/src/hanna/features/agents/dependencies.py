"""Dependências FastAPI da feature de agentes."""

from typing import cast

from fastapi import Request

from hanna.features.agents.service import AgentService


def get_agent_service(request: Request) -> AgentService:
    """Retorna o ``AgentService`` da aplicação."""
    return cast(AgentService, request.app.state.agent_service)
