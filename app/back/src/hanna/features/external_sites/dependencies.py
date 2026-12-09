"""Dependências FastAPI da feature de sites permitidos.

SDD: RN-015 (injeção do serviço e do usuário autenticado — RN-014).
"""

from typing import cast
from uuid import UUID

from fastapi import Request

from hanna.features.auth.middleware import USER_STATE_KEY
from hanna.features.auth.service import AuthenticatedSession
from hanna.features.external_sites.service import ExternalSiteService


def get_external_site_service(request: Request) -> ExternalSiteService:
    """Retorna o ``ExternalSiteService`` da aplicação."""
    return cast(ExternalSiteService, request.app.state.external_site_service)


def get_current_user_id(request: Request) -> UUID:
    """Id do usuário autenticado (RN-014; injetado pelo AuthMiddleware)."""
    state = cast(dict[str, object], request.scope["state"])
    session = cast(AuthenticatedSession, state[USER_STATE_KEY])
    return session.user.id
