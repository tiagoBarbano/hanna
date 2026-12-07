"""Dependências FastAPI da feature de tarefas."""

from typing import cast

from fastapi import Request

from hanna.features.tasks.service import TaskService


def get_task_service(request: Request) -> TaskService:
    """Retorna o ``TaskService`` da aplicação."""
    return cast(TaskService, request.app.state.task_service)
