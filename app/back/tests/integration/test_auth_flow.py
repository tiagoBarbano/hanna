"""Testes de integração do fluxo de login/logout (API).

SDD: AC-017, RNF-001, RN-006
"""

import httpx

from tests.conftest import TEST_PASSWORD


async def _login(client: httpx.AsyncClient) -> httpx.Response:
    return await client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD})


class TestHealthEndpoint:
    """Health check público (RNF-005)."""

    async def test_health_is_public(self, client: httpx.AsyncClient) -> None:
        response = await client.get("/api/v1/health")
        assert response.status_code == 200
        assert response.json()["status"] == "ok"


class TestLoginLogoutFlow:
    """Fluxo login → sessão → logout (AC-017)."""

    async def test_login_with_valid_password_returns_session(
        self, client: httpx.AsyncClient
    ) -> None:
        response = await _login(client)
        assert response.status_code == 200
        body = response.json()
        assert body["username"] == "owner"
        assert body["user_id"]
        assert body["expires_at"]

    async def test_login_sets_httponly_cookie(self, client: httpx.AsyncClient) -> None:
        response = await _login(client)
        cookie = response.cookies.get("hanna_session")
        assert cookie is not None
        set_cookie = response.headers.get("set-cookie", "").lower()
        assert "httponly" in set_cookie
        assert "samesite" in set_cookie

    async def test_login_with_invalid_password_returns_401(
        self, client: httpx.AsyncClient
    ) -> None:
        response = await client.post(
            "/api/v1/auth/login", json={"password": "senha-errada"}
        )
        assert response.status_code == 401
        assert response.json()["error"] == "invalid_credentials"

    async def test_login_with_empty_body_returns_422(
        self, client: httpx.AsyncClient
    ) -> None:
        response = await client.post("/api/v1/auth/login", json={})
        assert response.status_code == 422

    async def test_session_endpoint_returns_current_user(
        self, client: httpx.AsyncClient
    ) -> None:
        await _login(client)
        response = await client.get("/api/v1/auth/session")
        assert response.status_code == 200
        assert response.json()["username"] == "owner"

    async def test_logout_revokes_session_and_clears_cookie(
        self, client: httpx.AsyncClient
    ) -> None:
        await _login(client)
        logout = await client.post("/api/v1/auth/logout")
        assert logout.status_code == 204
        session = await client.get("/api/v1/auth/session")
        assert session.status_code == 401

    async def test_logout_without_session_returns_401(
        self, client: httpx.AsyncClient
    ) -> None:
        # Logout exige sessão como qualquer rota protegida (AC-017).
        response = await client.post("/api/v1/auth/logout")
        assert response.status_code == 401
