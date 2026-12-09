"""Guarda SSRF compartilhada (REQ-024, RNF-005 — plano §4.2).

Proteção de destino para o acesso externo a sites permitidos:

- **normalização estrita de URL** (Q-T04): ``https://`` obrigatório; host em
  minúsculas; rejeição de credenciais (``user:pass@``) e de fragmentos;
  porta default (``443``) removida na forma normalizada; porta não default
  na forma normalizada é REJEITADA (V-01, §4.2); path/query preservados
  como informados (QO-008: URL completa);
- **resolução DNS atrás de seam injetável** (``HostResolver``): o default
  usa ``socket.getaddrinfo`` em thread (``asyncio.to_thread``), permitindo
  testes com IPs determinísticos sem rede real;
- **verificação de IP**: qualquer endereço não ``is_global`` é recusado
  (cobre loopback, privados, link-local, metadado de nuvem
  ``169.254.169.254``, unic-local IPv6, multicast e reservados), além de
  resolução vazia ser recusada.

Consumo duplo (plano §4.2): cadastro/edição no service ``external_sites``
(422 com mensagem clara — REQ-024) e gateway imediatamente antes do GET
(revalidação RNF-005 — Q-T01 opção (a)).
"""

# SDD: REQ-024, RNF-005
import asyncio
import ipaddress
import socket
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import urlparse

#: Porta default da URL normalizada (removida na forma canônica — Q-T04).
DEFAULT_HTTPS_PORT = 443

#: Endereço IP aceito pelo guarda (IPv4 ou IPv6).
IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address


class SsrfValidationError(Exception):
    """URL/host violam a política SSRF (código estável para mapeamento).

    Attributes:
        message: Mensagem segura para o cliente.
        code: ``invalid_url`` (normalização), ``forbidden_host`` (IP
            proibido) ou ``unresolvable_host`` (resolução vazia/falhou).
    """

    def __init__(self, message: str, code: str) -> None:
        super().__init__(message)
        self.message = message
        self.code = code


@dataclass(frozen=True)
class NormalizedUrl:
    """URL normalizada (Q-T04): esquema, host, porta e forma canônica."""

    url: str
    host: str
    port: int


def _invalid(message: str) -> SsrfValidationError:
    return SsrfValidationError(message, "invalid_url")


def normalize_url(raw: str) -> NormalizedUrl:
    """Normaliza estritamente uma URL de site permitido (Q-T04/V-01).

    Exige ``https://`` literal; rejeita credenciais, fragmento e porta
    não default na forma normalizada. O host é canonizado em minúsculas;
    path/query são preservados como informados (URL completa — QO-008).

    Raises:
        SsrfValidationError: violação de normalização (``invalid_url``).
    """
    if not raw.startswith("https://"):
        raise _invalid("URL de site permitido deve começar com https:// (REQ-024)")
    if "#" in raw:
        raise _invalid("fragmento não é aceito em URL de site permitido")
    try:
        parsed = urlparse(raw)
    except ValueError as exc:
        raise _invalid(f"URL malformada: {exc}") from exc
    if not parsed.netloc:
        raise _invalid("host ausente na URL")
    if "@" in parsed.netloc:
        raise _invalid("credenciais (user:pass@) não são aceitas em URLs")
    try:
        port = parsed.port
    except ValueError as exc:
        raise _invalid(f"porta inválida na URL: {exc}") from exc
    if port is not None and port != DEFAULT_HTTPS_PORT:
        raise _invalid(
            f"porta {port} não é aceita; use a porta default 443 ou omita (V-01)"
        )
    host = parsed.hostname
    if not host:
        raise _invalid("host ausente na URL")
    host = host.lower()
    if any(char.isspace() for char in host):
        raise _invalid("host com espaços não é aceito")

    normalized_host = f"[{host}]" if ":" in host else host
    query = f"?{parsed.query}" if "?" in raw else ""
    url = f"https://{normalized_host}{parsed.path}{query}"
    return NormalizedUrl(url=url, host=host, port=DEFAULT_HTTPS_PORT)


class HostResolver(Protocol):
    """Seam de resolução DNS (plano §4.2 — injetável para testes)."""

    async def resolve(self, host: str) -> list[IPAddress]:
        """Endereços IP do host (lista vazia quando não resolvível)."""
        ...


def _system_resolve(host: str) -> list[IPAddress]:
    """Resolve via ``getaddrinfo`` (bloqueante; roda em thread)."""
    try:
        infos = socket.getaddrinfo(host, None)
    except (socket.gaierror, UnicodeError, OSError):
        return []
    addresses: list[IPAddress] = []
    for info in infos:
        try:
            addresses.append(ipaddress.ip_address(info[4][0]))
        except ValueError:  # linha malformada: ignora (outros candidatos podem valer)
            continue
    return addresses


class SystemHostResolver:
    """``HostResolver`` default: DNS do sistema em thread (sem bloquear)."""

    async def resolve(self, host: str) -> list[IPAddress]:
        return await asyncio.to_thread(_system_resolve, host)


#: Resolução default usada quando nenhum seam é injetado (composição).
system_host_resolver: HostResolver = SystemHostResolver()


async def assert_public_addresses(resolver: HostResolver, host: str) -> list[IPAddress]:
    """Resolve ``host`` e recusa qualquer endereço não ``is_global``.

    Cobertura (REQ-024/RNF-005): ``is_private``, ``is_loopback``,
    ``is_link_local`` (inclui metadado de nuvem ``169.254.169.254``),
    ``is_reserved``, unic-local IPv6 (``fc00::/7``) — todos não-``is_global``
    — além de ``is_multicast`` (recusa explícita: ``is_global`` NÃO cobre
    todo o espaço 224.0.0.0/4 no ``ipaddress`` do Python) e resolução vazia.

    Raises:
        SsrfValidationError: ``unresolvable_host`` (resolução vazia) ou
            ``forbidden_host`` (algum endereço é proibido).
    """
    addresses = await resolver.resolve(host)
    if not addresses:
        msg = f"host não resolvível: {host!r}"
        raise SsrfValidationError(msg, "unresolvable_host")
    for address in addresses:
        if not address.is_global or address.is_multicast:
            msg = (
                f"host {host!r} resolve para endereço proibido: "
                f"{address} (SSRF bloqueado — RNF-005)"
            )
            raise SsrfValidationError(msg, "forbidden_host")
    return addresses
