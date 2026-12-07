"""Repositórios de identidade e sessões (asyncpg, SQL parametrizado)."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

import asyncpg

from hanna.shared.db import DatabasePool


@dataclass(frozen=True)
class User:
    """Entidade de domínio ``User`` (RN-006: nasce desde o início)."""

    id: UUID
    username: str
    password_hash: str
    created_at: datetime


@dataclass(frozen=True)
class UserSession:
    """Entidade de domínio ``UserSession`` (RNF-001)."""

    id: UUID
    user_id: UUID
    token_hash: str
    created_at: datetime
    expires_at: datetime
    revoked_at: datetime | None


class UserRepository:
    """Persistência de usuários."""

    def __init__(self, pool: DatabasePool) -> None:
        self._pool = pool

    async def find_by_id(self, user_id: UUID) -> User | None:
        """Busca usuário por id."""
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                "SELECT id, username, password_hash, created_at "
                "FROM users WHERE id = $1",
                user_id,
            )
        return _row_to_user(row)

    async def find_by_username(self, username: str) -> User | None:
        """Busca usuário por nome (índice único)."""
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                "SELECT id, username, password_hash, created_at "
                "FROM users WHERE username = $1",
                username,
            )
        return _row_to_user(row)

    async def find_single_user(self) -> User | None:
        """Retorna o usuário único do MVP (RN-006).

        Returns:
            O usuário quando existir exatamente um; None caso contrário.
        """
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                "SELECT id, username, password_hash, created_at "
                "FROM users ORDER BY created_at LIMIT 1"
            )
        return _row_to_user(row)

    async def create(self, username: str, password_hash: str) -> User:
        """Cria um usuário."""
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                "INSERT INTO users (username, password_hash) "
                "VALUES ($1, $2) "
                "RETURNING id, username, password_hash, created_at",
                username,
                password_hash,
            )
        user = _row_to_user(row)
        if user is None:  # pragma: no cover — INSERT RETURNING sempre retorna linha
            raise RuntimeError("INSERT em users não retornou linha")
        return user


class UserSessionRepository:
    """Persistência de sessões de usuário."""

    def __init__(self, pool: DatabasePool) -> None:
        self._pool = pool

    async def create(
        self, user_id: UUID, token_hash: str, expires_at: datetime
    ) -> UserSession:
        """Cria uma sessão com token hasheado e expiração."""
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                "INSERT INTO user_sessions (user_id, token_hash, expires_at) "
                "VALUES ($1, $2, $3) "
                "RETURNING id, user_id, token_hash, created_at, expires_at, revoked_at",
                user_id,
                token_hash,
                expires_at,
            )
        session = _row_to_session(row)
        if session is None:  # pragma: no cover — INSERT RETURNING sempre retorna linha
            raise RuntimeError("INSERT em user_sessions não retornou linha")
        return session

    async def find_active_by_token_hash(
        self, token_hash: str, now: datetime
    ) -> UserSession | None:
        """Busca sessão não expirada e não revogada pelo hash do token."""
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                "SELECT id, user_id, token_hash, created_at, expires_at, revoked_at "
                "FROM user_sessions "
                "WHERE token_hash = $1 AND revoked_at IS NULL AND expires_at > $2",
                token_hash,
                now,
            )
        return _row_to_session(row)

    async def revoke(self, session_id: UUID, now: datetime) -> bool:
        """Revoga uma sessão (logout). Retorna False se já estava inativa."""
        async with self._pool.connection() as conn:
            result = await conn.execute(
                "UPDATE user_sessions SET revoked_at = $2 "
                "WHERE id = $1 AND revoked_at IS NULL",
                session_id,
                now,
            )
        return int(result.split()[-1]) == 1

    async def delete_expired(self, now: datetime) -> int:
        """Remove sessões expiradas (higiene; usado pelo worker no futuro)."""
        async with self._pool.connection() as conn:
            result = await conn.execute(
                "DELETE FROM user_sessions WHERE expires_at <= $1", now
            )
        return int(result.split()[-1])


def _row_to_user(row: asyncpg.Record | None) -> User | None:
    if row is None:
        return None
    return User(
        id=row["id"],
        username=row["username"],
        password_hash=row["password_hash"],
        created_at=row["created_at"],
    )


def _row_to_session(row: asyncpg.Record | None) -> UserSession | None:
    if row is None:
        return None
    return UserSession(
        id=row["id"],
        user_id=row["user_id"],
        token_hash=row["token_hash"],
        created_at=row["created_at"],
        expires_at=row["expires_at"],
        revoked_at=row["revoked_at"],
    )
