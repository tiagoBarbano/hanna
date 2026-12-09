"""Repositório de sites permitidos (asyncpg; tabela V012).

SQL parametrizado (padrão ``python-sql-asyncpg.md``); todas as operações
do CRUD são escopadas por ``user_id`` (RN-018 — allowlist não
compartilhada). ``get_by_id`` é o lookup sem escopo de usuário usado
apenas pelo adaptador do gateway e pela validação de ``site_id`` em
schedules (premissa P2 — single-user; ownership garantida na criação).

``RepositorySiteResolver`` adapta este repositório ao protocolo
``SiteResolver`` do gateway (plano §4.3 — adaptador na composição).
"""

# SDD: REQ-022, REQ-023, RN-014, RN-018, RN-019
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

import asyncpg

from hanna.integrations.external import SiteRecord
from hanna.shared.db import DatabasePool
from hanna.shared.mapping import map_rows

_COLUMNS = "id, user_id, name, url, enabled, created_at, updated_at"


@dataclass(frozen=True)
class ExternalSite:
    """Entidade de domínio ``ExternalSite`` (REQ-022; RN-014/RN-018)."""

    id: UUID
    user_id: UUID
    name: str
    url: str
    enabled: bool
    created_at: datetime
    updated_at: datetime | None


class ExternalSiteRepository:
    """Persistência da allowlist (tabela ``external_sites``, V012)."""

    def __init__(self, pool: DatabasePool) -> None:
        self._pool = pool

    async def create(
        self,
        conn: asyncpg.Connection,
        *,
        user_id: UUID,
        name: str,
        url: str,
    ) -> ExternalSite:
        row = await conn.fetchrow(
            "INSERT INTO external_sites (user_id, name, url, enabled,"
            " created_at, updated_at)"
            f" VALUES ($1, $2, $3, TRUE, now(), now()) RETURNING {_COLUMNS}",
            user_id,
            name,
            url,
        )
        return _row_to_site(row)  # type: ignore[return-value]

    async def get(self, user_id: UUID, site_id: UUID) -> ExternalSite | None:
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                f"SELECT {_COLUMNS} FROM external_sites WHERE id = $1 AND user_id = $2",
                site_id,
                user_id,
            )
        return _row_to_site(row)

    async def get_for_update(
        self, conn: asyncpg.Connection, *, user_id: UUID, site_id: UUID
    ) -> ExternalSite | None:
        """Leitura sob transação para mutações (padrão ``schedules``)."""
        row = await conn.fetchrow(
            f"SELECT {_COLUMNS} FROM external_sites"
            " WHERE id = $1 AND user_id = $2 FOR UPDATE",
            site_id,
            user_id,
        )
        return _row_to_site(row)

    async def get_by_id(self, site_id: UUID) -> ExternalSite | None:
        """Lookup por PK sem escopo de usuário (P2 — ver docstring)."""
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                f"SELECT {_COLUMNS} FROM external_sites WHERE id = $1", site_id
            )
        return _row_to_site(row)

    async def list_page(
        self, *, user_id: UUID, limit: int = 50, offset: int = 0
    ) -> tuple[list[ExternalSite], int]:
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                f"SELECT {_COLUMNS} FROM external_sites WHERE user_id = $1"
                " ORDER BY created_at DESC, id DESC"
                " LIMIT $2 OFFSET $3",
                user_id,
                limit,
                offset,
            )
            total = await conn.fetchval(
                "SELECT COUNT(*) FROM external_sites WHERE user_id = $1", user_id
            )
        return map_rows(rows, _row_to_site), int(total or 0)

    async def update_fields(
        self,
        conn: asyncpg.Connection,
        *,
        site: ExternalSite,
        name: str | None,
        url: str | None,
        enabled: bool | None,
    ) -> ExternalSite:
        """Atualização parcial sob transação (REQ-023)."""
        sets: list[str] = []
        args: list[object] = []

        def add(clause: str, value: object) -> None:
            args.append(value)
            sets.append(f"{clause} = ${len(args)}")

        if name is not None:
            add("name", name)
        if url is not None:
            add("url", url)
        if enabled is not None:
            add("enabled", enabled)

        if not sets:  # nenhuma alteração: mantém updated_at
            return site

        args.append(site.id)
        sets.append("updated_at = now()")
        row = await conn.fetchrow(
            f"UPDATE external_sites SET {', '.join(sets)}"
            f" WHERE id = ${len(args)} RETURNING {_COLUMNS}",
            *args,
        )
        return _row_to_site(row)  # type: ignore[return-value]

    async def delete(self, conn: asyncpg.Connection, *, site: ExternalSite) -> None:
        """Remoção física (Q-T03); sem FK de entrada — RN-019 garante que
        agendamentos/execuções permanecem intactos."""
        await conn.execute("DELETE FROM external_sites WHERE id = $1", site.id)


def _row_to_site(row: asyncpg.Record | None) -> ExternalSite | None:
    if row is None:
        return None
    return ExternalSite(
        id=row["id"],
        user_id=row["user_id"],
        name=row["name"],
        url=row["url"],
        enabled=row["enabled"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


class RepositorySiteResolver:
    """Adapta o repositório ao protocolo ``SiteResolver`` do gateway.

    Superfície mínima ``SiteRecord`` (sem ``user_id`` — RN-017/RN-018);
    construído na composição (``main.py``/``worker/__main__.py`) conforme
    plano §4.3.
    """

    def __init__(self, sites: ExternalSiteRepository) -> None:
        self._sites = sites

    async def get(self, site_id: UUID) -> SiteRecord | None:
        site = await self._sites.get_by_id(site_id)
        if site is None:
            return None
        return SiteRecord(
            id=site.id, name=site.name, url=site.url, enabled=site.enabled
        )
