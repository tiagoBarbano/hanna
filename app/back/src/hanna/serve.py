"""Inicialização do servidor da API — HTTP local ou HTTPS (RNF-003/AC-019).

``python -m hanna.serve`` sobe a aplicação FastAPI:

- **com TLS direto** quando ``HANNA_TLS_CERTFILE``/``HANNA_TLS_KEYFILE``
  estão configurados (o par é obrigatório — validado nas settings);
- **sem TLS** caso contrário: dev local http (documentado) ou execução
  atrás de um proxy reverso que termina o TLS (ex.: Caddy — ver
  ``deploy/Caddyfile``); nesse caso ``HANNA_SECURE_COOKIES=true`` garante
  o cookie de sessão apenas sobre HTTPS.

Em produção, ``HANNA_ENVIRONMENT=prod`` exige ``HANNA_SECURE_COOKIES=true``
(validador de settings): trânsito criptografado é exigível (RNF-003).
"""

# SDD: RNF-003, AC-019
from typing import Any

import uvicorn

from hanna.config.settings import Settings, get_settings


def build_server_options(settings: Settings) -> dict[str, Any]:
    """Monta as opções do uvicorn a partir das settings (TLS opcional).

    Args:
        settings: Configuração da aplicação.

    Returns:
        Dicionário de opções para ``uvicorn.run`` (factory ``create_app``);
        inclui ``ssl_certfile``/``ssl_keyfile`` apenas quando TLS está
        configurado.
    """
    options: dict[str, Any] = {
        "factory": True,
        "host": settings.server_host,
        "port": settings.server_port,
        "log_level": settings.log_level.lower(),
    }
    if settings.tls_certfile is not None and settings.tls_keyfile is not None:
        options["ssl_certfile"] = settings.tls_certfile
        options["ssl_keyfile"] = settings.tls_keyfile
    return options


def main(settings: Settings | None = None) -> None:
    """Sobe a API (uvicorn); TLS quando configurado (RNF-003/AC-019)."""
    settings = settings or get_settings()
    uvicorn.run("hanna.main:create_app", **build_server_options(settings))


if __name__ == "__main__":
    main()
