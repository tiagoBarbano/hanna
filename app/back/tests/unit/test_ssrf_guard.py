"""Testes da guarda SSRF compartilhada (plano §7.2 — passo 3).

Cobre normalização estrita de URL (Q-T04/V-01), recusa de ranges não
``is_global`` com resolução mockada via seam ``HostResolver`` (loopback,
privados, link-local/metadado de nuvem, multicast, unic-local IPv6) e
resolução vazia. Nenhum teste toca rede real.

**V-01 (registro explícido):** a validação do plano (``plan-validation.md``)
recomendava ACEITAR porta não default na normalização; a decisão registrada
é seguir o plano §4.2 — porta não default é REJEITADA na forma normalizada
(443 default é removida). Coberto por
``test_non_default_port_rejected``.

SDD: REQ-024, RNF-005, AC-036
"""

import ipaddress

import pytest

from hanna.integrations.ssrf import (
    DEFAULT_HTTPS_PORT,
    NormalizedUrl,
    SsrfValidationError,
    assert_public_addresses,
    normalize_url,
    system_host_resolver,
)
from tests.fixtures.fakes import FakeHostResolver

PUBLIC = ipaddress.ip_address("93.184.216.34")


def _resolver(
    *addresses: ipaddress.IPv4Address | ipaddress.IPv6Address,
) -> FakeHostResolver:
    return FakeHostResolver(default=list(addresses))


class TestNormalizeUrl:
    """Normalização estrita (Q-T04) — entrada inválida vira ``invalid_url``."""

    def test_valid_url_is_normalized(self) -> None:
        """Host minúsculo, path/query preservados, porta default removida."""
        result = normalize_url("https://Exemplo.COM/Price?symbol=bitcoin")
        assert result == NormalizedUrl(
            url="https://exemplo.com/Price?symbol=bitcoin",
            host="exemplo.com",
            port=DEFAULT_HTTPS_PORT,
        )

    def test_explicit_default_port_is_stripped(self) -> None:
        result = normalize_url("https://example.com:443/data")
        assert result.url == "https://example.com/data"
        assert result.port == DEFAULT_HTTPS_PORT

    def test_non_default_port_rejected(self) -> None:
        """V-01: porta não default é recusada (decisão do plano §4.2)."""
        with pytest.raises(SsrfValidationError) as exc_info:
            normalize_url("https://example.com:8443/data")
        assert exc_info.value.code == "invalid_url"

    def test_http_scheme_rejected(self) -> None:
        with pytest.raises(SsrfValidationError) as exc_info:
            normalize_url("http://example.com")
        assert exc_info.value.code == "invalid_url"

    def test_credentials_rejected(self) -> None:
        with pytest.raises(SsrfValidationError):
            normalize_url("https://user:pass@example.com/path")

    def test_fragment_rejected(self) -> None:
        with pytest.raises(SsrfValidationError):
            normalize_url("https://example.com/page#section")

    def test_missing_host_rejected(self) -> None:
        with pytest.raises(SsrfValidationError):
            normalize_url("https:///somente-path")

    def test_malformed_port_rejected(self) -> None:
        with pytest.raises(SsrfValidationError):
            normalize_url("https://example.com:notaport/path")

    def test_ipv6_host_is_normalized(self) -> None:
        result = normalize_url("https://[2001:db8::1]/x")
        assert result.host == "2001:db8::1"
        assert result.url == "https://[2001:db8::1]/x"


class TestAssertPublicAddresses:
    """Ranges proibidos recusados com resolução mockada (AC-036)."""

    @pytest.mark.parametrize(
        "address",
        [
            "127.0.0.1",  # loopback IPv4
            "10.0.0.1",  # privado classe A
            "192.168.1.1",  # privado classe C
            "172.16.0.1",  # privado classe B
            "169.254.169.254",  # metadado de nuvem (link-local)
            "224.0.0.1",  # multicast
            "::1",  # loopback IPv6
            "fc00::1",  # unic-local IPv6 (fc00::/7)
        ],
    )
    async def test_non_global_addresses_rejected(self, address: str) -> None:
        """Qualquer endereço não ``is_global`` bloqueia (RNF-005)."""
        resolver = _resolver(ipaddress.ip_address(address))
        with pytest.raises(SsrfValidationError) as exc_info:
            await assert_public_addresses(resolver, "alvo.test")
        assert exc_info.value.code == "forbidden_host"

    async def test_unresolvable_host_rejected(self) -> None:
        """Resolução vazia não vira egress (``unresolvable_host``)."""
        resolver = FakeHostResolver()
        with pytest.raises(SsrfValidationError) as exc_info:
            await assert_public_addresses(resolver, "inexistente.test")
        assert exc_info.value.code == "unresolvable_host"

    async def test_public_addresses_accepted(self) -> None:
        resolver = _resolver(PUBLIC, ipaddress.ip_address("8.8.8.8"))
        addresses = await assert_public_addresses(resolver, "api.test")
        assert len(addresses) == 2

    async def test_one_non_global_address_blocks_mixed_resolution(self) -> None:
        """Um único endereço proibido já bloqueia a resolução mista."""
        resolver = _resolver(PUBLIC, ipaddress.ip_address("10.0.0.1"))
        with pytest.raises(SsrfValidationError) as exc_info:
            await assert_public_addresses(resolver, "rebind.test")
        assert exc_info.value.code == "forbidden_host"


class TestSystemResolverSeam:
    """O seam default existe e é injetável (contrato de composição)."""

    def test_system_host_resolver_is_available(self) -> None:
        assert system_host_resolver is not None

    async def test_resolver_seam_is_injectable(self) -> None:
        """Consumidores recebem ``HostResolver`` — fake satisfaz o protocolo."""
        resolver = _resolver(PUBLIC)
        addresses = await resolver.resolve("api.test")
        assert addresses == [PUBLIC]
        assert resolver.calls == ["api.test"]
