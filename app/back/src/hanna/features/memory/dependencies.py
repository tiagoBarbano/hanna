"""Dependências FastAPI da feature de memória."""

from typing import cast

from fastapi import Request

from hanna.features.memory.service import MemoryService


def get_memory_service(request: Request) -> MemoryService:
    """Retorna o ``MemoryService`` da aplicação."""
    return cast(MemoryService, request.app.state.memory_service)
