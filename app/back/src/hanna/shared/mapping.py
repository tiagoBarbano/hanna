"""Helpers de mapeamento de linhas asyncpg → entidades de domínio."""

from collections.abc import Callable, Iterable


def map_rows[TItem, TRow](
    rows: Iterable[TRow], mapper: Callable[[TRow], TItem | None]
) -> list[TItem]:
    """Mapeia linhas descartando as que produzem ``None``.

    ``asyncpg.Record`` é dinâmico (sem stubs); o filtro é necessário porque
    mypy não estreita o tipo de retorno do ``mapper`` a partir da linha.
    """
    items: list[TItem] = []
    for row in rows:
        item = mapper(row)
        if item is not None:
            items.append(item)
    return items
