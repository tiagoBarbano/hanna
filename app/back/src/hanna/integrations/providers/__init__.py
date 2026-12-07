"""Registro fechado de provedores externos (plano §2.2/V-03).

Somente provedores registrados aqui podem ser consultados pelo gateway
(``fetch_json``); novas fontes exigem migration + decisão. Cada spec
valida no registro que a base URL é ``https://`` (V-03) — URL arbitrária
nunca é aceita.
"""

from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urlparse

#: Construtor de requisição: retorna (caminho, query) a partir dos
#: parâmetros declarativos do agendamento (JSONB ``external_config``).
UrlBuilder = Callable[[dict[str, object]], tuple[str, dict[str, str]]]


@dataclass(frozen=True)
class ProviderSpec:
    """Provedor externo registrado (registro fechado)."""

    name: str
    base_url: str
    build_url: UrlBuilder

    def __post_init__(self) -> None:
        parsed = urlparse(self.base_url)
        if parsed.scheme != "https" or not parsed.netloc:
            msg = f"base URL do provedor {self.name!r} deve ser https:// (V-03)"
            raise ValueError(msg)


_registry: dict[str, ProviderSpec] = {}


def register_provider(spec: ProviderSpec) -> ProviderSpec:
    """Registra um provedor no registro fechado (valida https://)."""
    if spec.name in _registry:
        msg = f"provedor {spec.name!r} já registrado"
        raise ValueError(msg)
    _registry[spec.name] = spec
    return spec


def get_provider(name: str) -> ProviderSpec | None:
    """Retorna o spec do provedor pelo nome (``None`` se não registrado)."""
    return _registry.get(name)


def registered_providers() -> dict[str, ProviderSpec]:
    """Cópia do registro atual (para composição em ``main.py``)."""
    return dict(_registry)


def reset_registry() -> None:
    """Limpa o registro (uso exclusivo em testes)."""
    _registry.clear()
