"""DTOs Pydantic v2 da feature de tarefas (plano §4.3)."""

from hanna.features.tasks.dto.models import (
    ProjectCreateRequest,
    ProjectListResponse,
    ProjectResponse,
    TaskCreateRequest,
    TaskEventResponse,
    TaskHistoryResponse,
    TaskListResponse,
    TaskResponse,
    TaskUpdateRequest,
)

__all__ = [
    "ProjectCreateRequest",
    "ProjectListResponse",
    "ProjectResponse",
    "TaskCreateRequest",
    "TaskEventResponse",
    "TaskHistoryResponse",
    "TaskListResponse",
    "TaskResponse",
    "TaskUpdateRequest",
]
