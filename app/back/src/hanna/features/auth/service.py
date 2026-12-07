"""Serviço de autenticação e sessões (RNF-001, RN-006).

Regras de negócio ficam aqui — nunca em router (``python-api-guidelines.md``).
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from hanna.features.auth.repository import User, UserRepository, UserSessionRepository
from hanna.shared.exceptions import InvalidCredentialsError
from hanna.shared.security import (
    SameSite,
    SessionCookieParams,
    build_session_cookie_kwargs,
    expiry_datetime,
    generate_session_token,
    hash_session_token,
    verify_password,
)


@dataclass(frozen=True)
class AuthenticatedSession:
    """Resultado de uma sessão válida (token cru só vive em memória/cookie)."""

    user: User
    session_id: UUID
    expires_at: datetime
    token: str


class AuthService:
    """Login/logout/sessão com hash argon2 e token opaco em cookie."""

    def __init__(
        self,
        users: UserRepository,
        sessions: UserSessionRepository,
        *,
        token_ttl: timedelta = timedelta(hours=12),
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._users = users
        self._sessions = sessions
        self._token_ttl = token_ttl
        self._clock: Callable[[], datetime] = clock or (lambda: datetime.now(UTC))

    async def login(self, password: str) -> AuthenticatedSession:
        """Valida a senha do usuário single-user e abre uma sessão.

        Args:
            password: Senha informada no login.

        Returns:
            Sessão autenticada com token opaco e expiração.

        Raises:
            InvalidCredentialsError: usuário inexistente ou senha incorreta.
        """
        user = await self._users.find_single_user()
        if user is None or not verify_password(user.password_hash, password):
            raise InvalidCredentialsError()
        return await self._open_session(user)

    async def resolve_session(self, token: str) -> AuthenticatedSession | None:
        """Resolve um token de sessão; None se ausente, expirado ou revogado."""
        session = await self._sessions.find_active_by_token_hash(
            hash_session_token(token), self._clock()
        )
        if session is None:
            return None
        user = await self._users.find_by_id(session.user_id)
        if user is None:
            return None
        return AuthenticatedSession(
            user=user,
            session_id=session.id,
            expires_at=session.expires_at,
            token=token,
        )

    async def logout(self, token: str) -> bool:
        """Revoga a sessão do token. Retorna False se não havia sessão ativa."""
        session = await self._sessions.find_active_by_token_hash(
            hash_session_token(token), self._clock()
        )
        if session is None:
            return False
        return await self._sessions.revoke(session.id, self._clock())

    def session_cookie_kwargs(
        self, token: str, *, cookie_name: str, secure: bool, samesite: SameSite
    ) -> SessionCookieParams:
        """Monta os parâmetros do cookie de sessão (HttpOnly+Secure+SameSite)."""
        return build_session_cookie_kwargs(
            token,
            cookie_name=cookie_name,
            max_age_seconds=int(self._token_ttl.total_seconds()),
            secure=secure,
            samesite=samesite,
        )

    async def _open_session(self, user: User) -> AuthenticatedSession:
        token = generate_session_token()
        now = self._clock()
        session = await self._sessions.create(
            user_id=user.id,
            token_hash=hash_session_token(token),
            expires_at=expiry_datetime(now, self._token_ttl),
        )
        return AuthenticatedSession(
            user=user,
            session_id=session.id,
            expires_at=session.expires_at,
            token=token,
        )
