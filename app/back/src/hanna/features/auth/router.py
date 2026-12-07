"""Rotas de autenticação (RNF-001, RN-006).

Router apenas valida contratos e chama o Service — sem regra de negócio.
"""

from fastapi import APIRouter, Depends, Request, Response, status

from hanna.config.settings import Settings
from hanna.features.auth.dependencies import get_auth_service, get_current_session
from hanna.features.auth.dto import LoginRequest, SessionResponse
from hanna.features.auth.service import AuthenticatedSession, AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


def _app_settings(request: Request) -> Settings:
    """Retorna as settings da aplicação (definidas na fábrica do app)."""
    settings: Settings = request.app.state.settings
    return settings


@router.post(
    "/login",
    response_model=SessionResponse,
    status_code=status.HTTP_200_OK,
    summary="Autentica o usuário single-user e abre uma sessão",
    description=(
        "Valida a senha (hash argon2) e emite um token de sessão opaco em "
        "cookie HttpOnly + Secure + SameSite."
    ),
    responses={401: {"description": "Credenciais inválidas"}},
)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    service: AuthService = Depends(get_auth_service),
) -> SessionResponse:
    """Realiza o login e define o cookie de sessão."""
    settings = _app_settings(request)
    session = await service.login(payload.password)
    response.set_cookie(
        **service.session_cookie_kwargs(
            session.token,
            cookie_name=settings.session_cookie_name,
            secure=settings.secure_cookies,
            samesite=settings.samesite_cookie,
        )
    )
    return SessionResponse(
        user_id=str(session.user.id),
        username=session.user.username,
        expires_at=session.expires_at,
    )


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Encerra a sessão corrente (revogação)",
    description="Revoga a sessão no banco e remove o cookie.",
)
async def logout(
    request: Request,
    service: AuthService = Depends(get_auth_service),
) -> Response:
    """Revoga a sessão do cookie e o limpa."""
    settings = _app_settings(request)
    token = request.cookies.get(settings.session_cookie_name)
    if token:
        await service.logout(token)
    # Response explícito: o objeto ``Response`` injetado pelo FastAPI não
    # possui status_code próprio e não deve ser retornado diretamente.
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(settings.session_cookie_name, path="/")
    return response


@router.get(
    "/session",
    response_model=SessionResponse,
    status_code=status.HTTP_200_OK,
    summary="Retorna a sessão autenticada corrente",
    responses={401: {"description": "Sem sessão válida"}},
)
async def session(
    current: AuthenticatedSession = Depends(get_current_session),
) -> SessionResponse:
    """Retorna os dados da sessão corrente (exige autenticação)."""
    return SessionResponse(
        user_id=str(current.user.id),
        username=current.user.username,
        expires_at=current.expires_at,
    )
