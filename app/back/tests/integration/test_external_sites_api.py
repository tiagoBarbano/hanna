"""Testes de integração da API de sites permitidos (plano §7.2 — passo 5).

Cobre CRUD autenticado (201/200/204/404/422), sessão obrigatória nas quatro
rotas (AC-040), normalização de URL e recusa SSRF na borda da API (codes
estáveis no corpo da resposta) e ausência de ``user_id`` na superfície
pública. URLs usam literais IP globais (resolução determinística e local —
sem DNS externo); nenhum teste toca rede real.

SDD: REQ-022, REQ-023, REQ-024, RN-015, RN-018, AC-035, AC-036, AC-040
"""

from collections.abc import AsyncIterator
from uuid import UUID, uuid4

import httpx
import pytest

from hanna.shared.db import DatabasePool
from tests.conftest import TEST_PASSWORD

# Literal IP global: resolução determinística (glibc resolve literais
# numericamente, sem consulta DNS) — RNF-005 sem rede real.
VALID_URL = "https://93.184.216.34/v1/price"
BASE_PATH = "/api/v1/external-sites"


@pytest.fixture(autouse=True)
async def _clean_external_sites(pool: DatabasePool) -> AsyncIterator[None]:
    """Isolamento entre testes (R-01): limpa a allowlist ao final de cada
    teste — o banco é compartilhado na sessão."""
    yield
    async with pool.connection() as conn:
        await conn.execute("DELETE FROM external_sites")


async def _login(client: httpx.AsyncClient) -> None:
    response = await client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD})
    assert response.status_code == 200


class TestExternalSitesSessionRequired:
    """401 sem sessão nas quatro rotas (AC-040/RN-015)."""

    @pytest.mark.parametrize(
        ("method", "path"),
        [
            ("GET", BASE_PATH),
            ("POST", BASE_PATH),
            ("PATCH", f"{BASE_PATH}/{uuid4()}"),
            ("DELETE", f"{BASE_PATH}/{uuid4()}"),
        ],
    )
    async def test_routes_require_session(
        self, client: httpx.AsyncClient, method: str, path: str
    ) -> None:
        """Gerenciamento não é acessível sem autenticação (RN-015)."""
        request = client.build_request(
            method, path, json={"name": "X", "url": VALID_URL}
        )
        response = await client.send(request)
        assert response.status_code == 401


class TestExternalSitesCrud:
    """CRUD autenticado (AC-035/036; REQ-022/023/024)."""

    # SDD: REQ-022, REQ-023, AC-035
    async def test_create_persists_and_lists(self, client: httpx.AsyncClient) -> None:
        """201 no cadastro; item aparece na listagem sem ``user_id``."""
        await _login(client)
        created = await client.post(
            BASE_PATH, json={"name": "Preços", "url": VALID_URL}
        )
        assert created.status_code == 201
        body = created.json()
        assert body["name"] == "Preços"
        assert body["url"] == VALID_URL
        assert body["enabled"] is True
        assert "user_id" not in body  # RN-018 — superfície pública
        assert UUID(body["id"])

        listing = await client.get(BASE_PATH)
        assert listing.status_code == 200
        page = listing.json()
        assert page["total"] == 1
        assert page["items"][0]["id"] == body["id"]

    # SDD: REQ-024 (Q-T04 — normalização na borda)
    async def test_create_normalizes_url(self, client: httpx.AsyncClient) -> None:
        """Porta 443 removida e path/query preservados na forma persistida.

        A normalização de host (minúsculas) é coberta unitariamente em
        ``test_ssrf_guard.py``; aqui o literal IP mantém a resolução
        determinística (sem DNS).
        """
        await _login(client)
        created = await client.post(
            BASE_PATH,
            json={"name": "X", "url": "https://93.184.216.34:443/Path?x=1"},
        )
        assert created.status_code == 201
        assert created.json()["url"] == "https://93.184.216.34/Path?x=1"

    # SDD: REQ-024, AC-036
    async def test_create_rejects_http_url(self, client: httpx.AsyncClient) -> None:
        """422 com mensagem clara para esquema não-``https``."""
        await _login(client)
        response = await client.post(
            BASE_PATH, json={"name": "X", "url": "http://example.com"}
        )
        assert response.status_code == 422
        body = response.json()
        assert body["error"] == "invalid_url"
        assert body["message"]

    # SDD: REQ-024, AC-036 (RNF-005 — literais IP determinísticos)
    @pytest.mark.parametrize(
        "url",
        [
            "https://127.0.0.1",
            "https://10.0.0.1",
            "https://192.168.1.1",
            "https://169.254.169.254",
            "https://[::1]",
        ],
    )
    async def test_create_rejects_forbidden_hosts(
        self, client: httpx.AsyncClient, url: str
    ) -> None:
        """Host que resolve para IP proibido → 422 ``forbidden_host``."""
        await _login(client)
        response = await client.post(BASE_PATH, json={"name": "X", "url": url})
        assert response.status_code == 422
        assert response.json()["error"] == "forbidden_host"

    # SDD: REQ-023, AC-036 (edição revalida — P4)
    async def test_update_rename_and_url_revalidation(
        self, client: httpx.AsyncClient
    ) -> None:
        """Renomear persiste; URL inválida na edição é rejeitada (422)."""
        await _login(client)
        created = await client.post(BASE_PATH, json={"name": "A", "url": VALID_URL})
        site_id = created.json()["id"]

        renamed = await client.patch(f"{BASE_PATH}/{site_id}", json={"name": "B"})
        assert renamed.status_code == 200
        assert renamed.json()["name"] == "B"

        invalid = await client.patch(
            f"{BASE_PATH}/{site_id}", json={"url": "http://example.com"}
        )
        assert invalid.status_code == 422
        assert invalid.json()["error"] == "invalid_url"

        # URL original preservada após a rejeição.
        listing = await client.get(BASE_PATH)
        assert listing.json()["items"][0]["url"] == VALID_URL

    # SDD: REQ-023 (desativar/reativar)
    async def test_update_disable_and_enable(self, client: httpx.AsyncClient) -> None:
        """``enabled=false`` desativa; ``enabled=true`` reativa."""
        await _login(client)
        created = await client.post(BASE_PATH, json={"name": "A", "url": VALID_URL})
        site_id = created.json()["id"]

        disabled = await client.patch(f"{BASE_PATH}/{site_id}", json={"enabled": False})
        assert disabled.status_code == 200
        assert disabled.json()["enabled"] is False

        enabled = await client.patch(f"{BASE_PATH}/{site_id}", json={"enabled": True})
        assert enabled.status_code == 200
        assert enabled.json()["enabled"] is True

    # SDD: REQ-023, RN-019
    async def test_delete_removes_site(self, client: httpx.AsyncClient) -> None:
        """204 na remoção física; lista fica vazia; novo DELETE → 404."""
        await _login(client)
        created = await client.post(BASE_PATH, json={"name": "A", "url": VALID_URL})
        site_id = created.json()["id"]

        deleted = await client.delete(f"{BASE_PATH}/{site_id}")
        assert deleted.status_code == 204

        listing = await client.get(BASE_PATH)
        assert listing.json()["total"] == 0

        again = await client.delete(f"{BASE_PATH}/{site_id}")
        assert again.status_code == 404

    # SDD: REQ-023
    async def test_mutations_on_missing_site_404(
        self, client: httpx.AsyncClient
    ) -> None:
        """PATCH/DELETE de site inexistente → 404."""
        await _login(client)
        missing = str(uuid4())
        patched = await client.patch(f"{BASE_PATH}/{missing}", json={"name": "X"})
        assert patched.status_code == 404
        deleted = await client.delete(f"{BASE_PATH}/{missing}")
        assert deleted.status_code == 404
