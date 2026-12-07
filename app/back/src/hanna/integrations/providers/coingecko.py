"""Provedor CoinGecko (único do registro no escopo — plano §2.2).

Consulta somente-leitura do endpoint público ``/simple/price`` (free tier
sem chave). Parâmetros declarativos aceitos (``external_config``):

- ``coin_ids`` (default ``["bitcoin"]``): ids CoinGecko ``^[a-z0-9-]+$``;
- ``vs_currency`` (default ``"usd"``): código ISO ``^[a-z]{3}$``.

Nenhum valor livre vira URL: os parâmetros são validados e reconvertidos
em query string pelo próprio provedor.
"""

import re

from hanna.integrations.providers import ProviderSpec

#: Base URL padrão (default de configuração ``HANNA_COINGECKO_BASE_URL``).
COINGECKO_BASE_URL_DEFAULT = "https://api.coingecko.com/api/v3"

_COIN_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]*$")
_CURRENCY_PATTERN = re.compile(r"^[a-z]{3}$")


def coingecko_provider(base_url: str = COINGECKO_BASE_URL_DEFAULT) -> ProviderSpec:
    """Constrói o ``ProviderSpec`` do CoinGecko (valida https:// no registro)."""

    def build_url(params: dict[str, object]) -> tuple[str, dict[str, str]]:
        raw_ids = params.get("coin_ids") or ["bitcoin"]
        if not isinstance(raw_ids, list) or not raw_ids:
            msg = "coin_ids deve ser uma lista não vazia"
            raise ValueError(msg)
        for coin_id in raw_ids:
            if not isinstance(coin_id, str) or not _COIN_ID_PATTERN.match(coin_id):
                msg = f"coin_id inválido: {coin_id!r}"
                raise ValueError(msg)
        currency = params.get("vs_currency", "usd")
        if not isinstance(currency, str) or not _CURRENCY_PATTERN.match(currency):
            msg = f"vs_currency inválido: {currency!r}"
            raise ValueError(msg)
        query = {
            "ids": ",".join(raw_ids),
            "vs_currencies": currency,
        }
        return "/simple/price", query

    return ProviderSpec(
        name="coingecko",
        base_url=base_url.rstrip("/"),
        build_url=build_url,
    )
