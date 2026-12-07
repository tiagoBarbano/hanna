"""Dependências FastAPI da feature de agendamentos."""

from typing import cast
from uuid import UUID

from fastapi import Request

from hanna.features.auth.middleware import USER_STATE_KEY
from hanna.features.auth.service import AuthenticatedSession
from hanna.features.schedules.service import ScheduleService


def get_schedule_service(request: Request) -> ScheduleService:
    """Retorna o ``ScheduleService`` da aplicação."""
    return cast(ScheduleService, request.app.state.schedule_service)


def get_current_user_id(request: Request) -> UUID:
    """Id do usuário autenticado (RN-014; injetado pelo AuthMiddleware)."""
    state = cast(dict[str, object], request.scope["state"])
    session = cast(AuthenticatedSession, state[USER_STATE_KEY])
    return session.user.id
