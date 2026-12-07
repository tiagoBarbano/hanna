"""Dependências FastAPI compartilhadas da feature de autenticação."""

from typing import cast

from fastapi import Request

from hanna.features.auth.middleware import USER_STATE_KEY
from hanna.features.auth.service import AuthenticatedSession, AuthService
from hanna.shared.exceptions import SessionRequiredError


def get_auth_service(request: Request) -> AuthService:
    """Retorna o ``AuthService`` da aplicação (criado na fábrica do app)."""
    return cast(AuthService, request.app.state.auth_service)


async def get_current_session(request: Request) -> AuthenticatedSession:
    """Retorna a sessão autenticada corrente (preenchida pelo middleware).

    Raises:
        SessionRequiredError: quando não há sessão válida no request.
    """
    state: dict[str, object] | None = request.scope.get("state")
    session = (state or {}).get(USER_STATE_KEY)
    if not isinstance(session, AuthenticatedSession):
        raise SessionRequiredError()
    return session
