"""Logs estruturados JSON (structlog) com ``request_id``.

Nenhum log deve conter segredos ou dados sensíveis
(``python-coding-standards.md`` §7).
"""

import logging
import sys
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar, Token
from typing import cast

import structlog

_request_id: ContextVar[str | None] = ContextVar("request_id", default=None)


def new_request_id() -> str:
    """Gera um novo identificador de requisição."""
    return uuid.uuid4().hex


@contextmanager
def request_context(request_id: str | None = None) -> Iterator[str]:
    """Contexto de log com ``request_id`` (cria um se não fornecido)."""
    rid = request_id or new_request_id()
    token: Token[str | None] = _request_id.set(rid)
    try:
        yield rid
    finally:
        _request_id.reset(token)


def configure_logging(level: str = "INFO") -> None:
    """Configura structlog com saída JSON e renderer legível em dev."""
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=getattr(logging, level.upper(), logging.INFO),
    )
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(
            getattr(logging, level.upper(), logging.INFO)
        ),
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str | None = None) -> structlog.stdlib.BoundLogger:
    """Retorna um logger estruturado."""
    # structlog.get_logger é genericamente dinâmico; BoundLogger é o contrato
    # estável usado no projeto (cast documentado).
    return cast(structlog.stdlib.BoundLogger, structlog.get_logger(name))


def current_request_id() -> str | None:
    """Retorna o ``request_id`` do contexto atual, se houver."""
    return _request_id.get()
