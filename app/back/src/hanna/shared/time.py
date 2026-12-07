"""Tipos de relógio injetável (testes com relógio controlado — AC-022)."""

from collections.abc import Callable
from datetime import UTC, datetime

#: Relógio injetável: retorna o instante corrente (UTC).
Clock = Callable[[], datetime]


def utc_now() -> datetime:
    """Retorna o instante corrente em UTC (relógio de produção)."""
    return datetime.now(UTC)
