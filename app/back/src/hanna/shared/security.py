"""Segurança: hash de senha (argon2), token de sessão opaco e cookies.

RNF-001: autenticação e controle de sessões; RN-006: usuário single-user.
"""

import hashlib
import secrets
from datetime import datetime, timedelta
from typing import Literal, TypedDict

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError

SameSite = Literal["lax", "strict", "none"]

_session_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    """Gera o hash argon2 de uma senha.

    Args:
        password: Senha em texto puro.

    Returns:
        Hash argon2 codificado.
    """
    return _session_hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Verifica uma senha contra o hash argon2 armazenado.

    Args:
        password_hash: Hash armazenado em ``users.password_hash``.
        password: Senha informada.

    Returns:
        True quando a senha corresponde ao hash.
    """
    try:
        return _session_hasher.verify(password_hash, password)
    except VerificationError:
        return False


def generate_session_token() -> str:
    """Gera um token de sessão opaco (não adivinhável)."""
    return secrets.token_urlsafe(48)


def hash_session_token(token: str) -> str:
    """Hash SHA-256 do token de sessão (o banco nunca guarda o token cru)."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class SessionCookieParams(TypedDict):
    """Parâmetros tipados do cookie de sessão."""

    key: str
    value: str
    max_age: int
    httponly: bool
    secure: bool
    samesite: SameSite
    path: str


def build_session_cookie_kwargs(
    token: str,
    *,
    cookie_name: str,
    max_age_seconds: int,
    secure: bool,
    samesite: SameSite,
) -> SessionCookieParams:
    """Parâmetros de cookie HttpOnly + Secure + SameSite para a sessão."""
    return {
        "key": cookie_name,
        "value": token,
        "max_age": max_age_seconds,
        "httponly": True,
        "secure": secure,
        "samesite": samesite,
        "path": "/",
    }


def expiry_datetime(now: datetime, ttl: timedelta) -> datetime:
    """Calcula o instante de expiração de uma sessão a partir de ``now``."""
    return now + ttl
