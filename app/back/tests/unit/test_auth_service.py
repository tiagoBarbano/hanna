"""Testes unitários do AuthService (relógio controlado para expiração).

SDD: AC-017, RNF-001, RN-006
"""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from hanna.features.auth.repository import User
from hanna.features.auth.service import AuthService
from hanna.shared.exceptions import InvalidCredentialsError
from hanna.shared.security import hash_password, hash_session_token
from tests.fixtures.fakes import FakeSessionRepository, FakeUserRepository

FIXED_NOW = datetime(2026, 12, 6, 12, 0, 0, tzinfo=UTC)


class ControlledClock:
    """Relógio controlável para testes de expiração (AC-022 pattern)."""

    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now

    def advance(self, delta: timedelta) -> None:
        self.now += delta


@pytest.fixture
def clock() -> ControlledClock:
    return ControlledClock(FIXED_NOW)


@pytest.fixture
def user() -> User:
    return User(
        id=uuid4(),
        username="owner",
        password_hash=hash_password("senha-correta"),
        created_at=FIXED_NOW,
    )


@pytest.fixture
def users_repo(user: User) -> FakeUserRepository:
    return FakeUserRepository(user=user)


@pytest.fixture
def sessions_repo() -> FakeSessionRepository:
    return FakeSessionRepository()


@pytest.fixture
def service(
    users_repo: FakeUserRepository,
    sessions_repo: FakeSessionRepository,
    clock: ControlledClock,
) -> AuthService:
    return AuthService(
        users_repo,
        sessions_repo,
        token_ttl=timedelta(hours=12),
        clock=clock,
    )


class TestLogin:
    """Login single-user com hash argon2."""

    async def test_login_with_valid_password_creates_session(
        self,
        service: AuthService,
        user: User,
        sessions_repo: FakeSessionRepository,
    ) -> None:
        session = await service.login("senha-correta")
        assert session.user.id == user.id
        assert session.token
        assert session.expires_at == FIXED_NOW + timedelta(hours=12)
        assert len(sessions_repo.rows) == 1

    async def test_login_with_invalid_password_raises(
        self, service: AuthService
    ) -> None:
        with pytest.raises(InvalidCredentialsError):
            await service.login("senha-errada")

    async def test_login_without_user_raises(self) -> None:
        service = AuthService(FakeUserRepository(user=None), FakeSessionRepository())
        with pytest.raises(InvalidCredentialsError):
            await service.login("qualquer")

    async def test_login_stores_hashed_token(
        self, service: AuthService, sessions_repo: FakeSessionRepository
    ) -> None:
        session = await service.login("senha-correta")
        stored = sessions_repo.rows[0]
        assert stored.token_hash == hash_session_token(session.token)
        assert stored.token_hash != session.token


class TestResolveSession:
    """Resolução de sessão com expiração e revogação (AC-017)."""

    async def test_resolve_valid_session(
        self, service: AuthService, sessions_repo: FakeSessionRepository
    ) -> None:
        session = await service.login("senha-correta")
        resolved = await service.resolve_session(session.token)
        assert resolved is not None
        assert resolved.session_id == session.session_id

    async def test_resolve_expired_session_returns_none(
        self, service: AuthService, clock: ControlledClock
    ) -> None:
        session = await service.login("senha-correta")
        clock.advance(timedelta(hours=13))
        assert await service.resolve_session(session.token) is None

    async def test_resolve_revoked_session_returns_none(
        self, service: AuthService
    ) -> None:
        session = await service.login("senha-correta")
        assert await service.logout(session.token) is True
        assert await service.resolve_session(session.token) is None

    async def test_resolve_unknown_token_returns_none(
        self, service: AuthService
    ) -> None:
        assert await service.resolve_session("token-inexistente") is None


class TestLogout:
    """Revogação imediata de sessão (RNF-001)."""

    async def test_logout_revokes_active_session(
        self, service: AuthService, sessions_repo: FakeSessionRepository
    ) -> None:
        session = await service.login("senha-correta")
        assert await service.logout(session.token) is True
        assert sessions_repo.rows[0].revoked_at is not None

    async def test_logout_unknown_token_returns_false(
        self, service: AuthService
    ) -> None:
        assert await service.logout("token-inexistente") is False
