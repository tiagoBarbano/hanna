"""Testes unitários do serviço de sites permitidos (plano §7.2 — passo 4).

Cobre validações de negócio do CRUD (422 com codes distintos, 404),
normalização de URL persistida e transições de ``enabled`` — com repositório
e DNS em memória (fakes); persistência real é coberta na integração
(``test_external_sites_api.py``). Nenhum teste toca rede real.

SDD: REQ-022, REQ-023, REQ-024, RN-019, AC-035, AC-036
"""

import ipaddress
from uuid import uuid4

import pytest

from hanna.features.external_sites.service import (
    ExternalSiteService,
    ExternalSiteValidationError,
)
from hanna.shared.exceptions import NotFoundError
from tests.fixtures.fakes import (
    FakeExternalSiteRepository,
    FakeHostResolver,
    FakeTransactionPool,
)

USER_ID = uuid4()
OTHER_USER_ID = uuid4()
PUBLIC = ipaddress.ip_address("93.184.216.34")


def _service(
    resolver: FakeHostResolver | None = None,
) -> tuple[ExternalSiteService, FakeExternalSiteRepository]:
    sites = FakeExternalSiteRepository()
    service = ExternalSiteService(
        FakeTransactionPool(),  # type: ignore[arg-type]
        sites,  # type: ignore[arg-type]
        host_resolver=resolver or FakeHostResolver(default=[PUBLIC]),
    )
    return service, sites


class TestCreateValidation:
    """Cadastro validado: normalização + SSRF antes de persistir."""

    # SDD: REQ-022, AC-035
    async def test_valid_https_url_is_normalized_and_persisted(self) -> None:
        """URL completa (QO-008) normalizada e persistida (AC-035)."""
        service, sites = _service()
        site = await service.create(
            user_id=USER_ID,
            name="Preços",
            url="https://Exemplo.COM/api/Price?symbol=bitcoin",
        )
        assert site.user_id == USER_ID
        assert site.enabled is True
        assert site.url == "https://exemplo.com/api/Price?symbol=bitcoin"
        stored = await sites.get_by_id(site.id)
        assert stored is not None
        assert stored.url == "https://exemplo.com/api/Price?symbol=bitcoin"

    # SDD: REQ-024, AC-036
    async def test_http_url_rejected(self) -> None:
        service, _ = _service()
        with pytest.raises(ExternalSiteValidationError) as exc_info:
            await service.create(user_id=USER_ID, name="X", url="http://example.com")
        assert exc_info.value.code == "invalid_url"
        assert exc_info.value.status_code == 422

    # SDD: REQ-024, AC-036 (V-01 — porta não default rejeitada)
    async def test_non_default_port_rejected(self) -> None:
        service, _ = _service()
        with pytest.raises(ExternalSiteValidationError) as exc_info:
            await service.create(user_id=USER_ID, name="X", url="https://x.com:8443")
        assert exc_info.value.code == "invalid_url"

    @pytest.mark.parametrize(
        "address",
        ["127.0.0.1", "10.0.0.1", "192.168.1.1", "169.254.169.254", "::1"],
    )
    async def test_forbidden_hosts_rejected(self, address: str) -> None:
        """Host que resolve para IP não ``is_global`` → 422 (AC-036)."""
        resolver = FakeHostResolver(default=[ipaddress.ip_address(address)])
        service, _ = _service(resolver)
        with pytest.raises(ExternalSiteValidationError) as exc_info:
            await service.create(user_id=USER_ID, name="X", url="https://alvo.test")
        assert exc_info.value.code == "forbidden_host"

    async def test_unresolvable_host_rejected(self) -> None:
        service, _ = _service(FakeHostResolver())
        with pytest.raises(ExternalSiteValidationError) as exc_info:
            await service.create(user_id=USER_ID, name="X", url="https://sumiu.test")
        assert exc_info.value.code == "unresolvable_host"

    async def test_credentials_and_fragment_rejected(self) -> None:
        service, _ = _service()
        with pytest.raises(ExternalSiteValidationError):
            await service.create(
                user_id=USER_ID, name="X", url="https://u:p@example.com"
            )
        with pytest.raises(ExternalSiteValidationError):
            await service.create(user_id=USER_ID, name="X", url="https://x.com/#a")


class TestUpdate:
    """Edição: renomear, revalidar URL e alternar ``enabled``."""

    async def test_rename_persists(self) -> None:
        service, _ = _service()
        site = await service.create(user_id=USER_ID, name="A", url="https://a.test")
        updated = await service.update(USER_ID, site.id, name="B")
        assert updated.name == "B"
        assert updated.url == "https://a.test"

    # SDD: REQ-024 (edição revalida — P4)
    async def test_url_change_revalidates(self) -> None:
        service, sites = _service()
        site = await service.create(user_id=USER_ID, name="A", url="https://a.test")
        with pytest.raises(ExternalSiteValidationError) as exc_info:
            await service.update(USER_ID, site.id, url="http://a.test")
        assert exc_info.value.code == "invalid_url"
        # URL original preservada após a rejeição.
        stored = await sites.get_by_id(site.id)
        assert stored is not None
        assert stored.url == "https://a.test"

    async def test_url_change_to_forbidden_host_rejected(self) -> None:
        resolver = FakeHostResolver(
            addresses={
                "a.test": [PUBLIC],
                "rebind.test": [ipaddress.ip_address("10.0.0.1")],
            }
        )
        service, _ = _service(resolver)
        site = await service.create(user_id=USER_ID, name="A", url="https://a.test")
        with pytest.raises(ExternalSiteValidationError) as exc_info:
            await service.update(USER_ID, site.id, url="https://rebind.test")
        assert exc_info.value.code == "forbidden_host"

    # SDD: REQ-023 (desativar/reativar)
    async def test_set_enabled_transitions(self) -> None:
        service, _ = _service()
        site = await service.create(user_id=USER_ID, name="A", url="https://a.test")
        disabled = await service.set_enabled(USER_ID, site.id, enabled=False)
        assert disabled.enabled is False
        enabled = await service.set_enabled(USER_ID, site.id, enabled=True)
        assert enabled.enabled is True

    # SDD: RN-018
    async def test_update_scoped_by_user(self) -> None:
        """Outro usuário não alcança o site (allowlist não compartilhada)."""
        service, _ = _service()
        site = await service.create(user_id=USER_ID, name="A", url="https://a.test")
        with pytest.raises(NotFoundError):
            await service.update(OTHER_USER_ID, site.id, name="X")

    async def test_update_missing_site_404(self) -> None:
        service, _ = _service()
        with pytest.raises(NotFoundError):
            await service.update(USER_ID, uuid4(), name="X")


class TestDelete:
    """Remoção física (Q-T03); RN-019 — histórico é tema de integração."""

    async def test_delete_removes_site(self) -> None:
        service, sites = _service()
        site = await service.create(user_id=USER_ID, name="A", url="https://a.test")
        await service.delete(USER_ID, site.id)
        assert await sites.get_by_id(site.id) is None

    async def test_delete_missing_site_404(self) -> None:
        service, _ = _service()
        with pytest.raises(NotFoundError):
            await service.delete(USER_ID, uuid4())

    async def test_delete_scoped_by_user(self) -> None:
        service, _ = _service()
        site = await service.create(user_id=USER_ID, name="A", url="https://a.test")
        with pytest.raises(NotFoundError):
            await service.delete(OTHER_USER_ID, site.id)


class TestListPage:
    """Listagem paginada escopada por usuário (RN-018/AC-035)."""

    async def test_list_returns_user_sites_with_total(self) -> None:
        service, _ = _service()
        await service.create(user_id=USER_ID, name="A", url="https://a.test")
        await service.create(user_id=USER_ID, name="B", url="https://b.test")
        await service.create(user_id=OTHER_USER_ID, name="C", url="https://c.test")
        items, total = await service.list_page(user_id=USER_ID)
        assert total == 2
        assert {item.name for item in items} == {"A", "B"}
