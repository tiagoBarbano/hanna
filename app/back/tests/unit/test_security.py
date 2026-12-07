"""Testes unitários de segurança (hash argon2, token opaco, cookie).

SDD: RNF-001, RN-006
"""

from datetime import UTC, datetime, timedelta

from hanna.shared.security import (
    build_session_cookie_kwargs,
    expiry_datetime,
    generate_session_token,
    hash_password,
    hash_session_token,
    verify_password,
)


class TestPasswordHashing:
    """Hash e verificação de senha com argon2."""

    def test_hash_and_verify_password(self) -> None:
        password_hash = hash_password("segredo-forte")
        assert password_hash != "segredo-forte"
        assert verify_password(password_hash, "segredo-forte") is True

    def test_verify_wrong_password_returns_false(self) -> None:
        password_hash = hash_password("segredo-forte")
        assert verify_password(password_hash, "senha-errada") is False

    def test_hash_is_salted(self) -> None:
        assert hash_password("mesma") != hash_password("mesma")


class TestSessionToken:
    """Token de sessão opaco e seu hash."""

    def test_generate_session_token_is_unique(self) -> None:
        tokens = {generate_session_token() for _ in range(50)}
        assert len(tokens) == 50

    def test_hash_session_token_is_deterministic(self) -> None:
        token = generate_session_token()
        assert hash_session_token(token) == hash_session_token(token)

    def test_hash_session_token_differs_for_different_tokens(self) -> None:
        assert hash_session_token("a") != hash_session_token("b")

    def test_stored_hash_is_not_the_raw_token(self) -> None:
        token = generate_session_token()
        assert hash_session_token(token) != token


class TestSessionCookie:
    """Parâmetros do cookie HttpOnly + Secure + SameSite."""

    def test_cookie_flags(self) -> None:
        kwargs = build_session_cookie_kwargs(
            "token-x",
            cookie_name="hanna_session",
            max_age_seconds=3600,
            secure=True,
            samesite="lax",
        )
        assert kwargs["httponly"] is True
        assert kwargs["secure"] is True
        assert kwargs["samesite"] == "lax"
        assert kwargs["max_age"] == 3600
        assert kwargs["path"] == "/"

    def test_expiry_datetime_uses_ttl(self) -> None:
        now = datetime(2026, 12, 6, 12, 0, 0, tzinfo=UTC)
        expires = expiry_datetime(now, timedelta(hours=12))
        assert expires == datetime(2026, 12, 7, 0, 0, 0, tzinfo=UTC)
