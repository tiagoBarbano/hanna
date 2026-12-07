"""Dependências FastAPI da feature de comandos locais."""

from typing import cast

from fastapi import Request

from hanna.features.commands.service import CommandService


def get_command_service(request: Request) -> CommandService:
    """Retorna o ``CommandService`` da aplicação."""
    return cast(CommandService, request.app.state.command_service)
