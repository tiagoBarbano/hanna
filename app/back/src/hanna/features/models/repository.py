"""Repositório do registry de modelos de inferência (asyncpg; V015).

Tabela ``inference_models`` (REQ-072/073): CRUD, contagem/realocação de
conversas (REQ-073/QA-005, RN-032) e invariantes do modelo padrão
(RN-030/031 — o serviço reforça com ``FOR UPDATE`` na transação).
"""

# SDD: REQ-072, REQ-073, REQ-078, RN-030, RN-032, AC-086, AC-093
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

import asyncpg

from hanna.shared.db import DatabasePool
from hanna.shared.mapping import map_rows

_MODEL_COLUMNS = (
    "id, name, display_name, protocol, provider, base_url,"
    " api_key_encrypted, github_token_encrypted, github_token_expires_at,"
    " is_default, created_at, updated_at"
)


class _Unset:
    """Sentinela de PATCH parcial (distinção "ausente" vs ``None``)."""

    def __repr__(self) -> str:  # pragma: no cover - representação
        return "<unset>"


UNSET = _Unset()


@dataclass(frozen=True)
class ModelRecord:
    """Entidade de domínio ``ModelRecord`` (linha do registry)."""

    id: UUID
    name: str
    display_name: str
    protocol: str
    provider: str
    base_url: str
    api_key_encrypted: str | None
    github_token_encrypted: str | None
    github_token_expires_at: datetime | None
    is_default: bool
    created_at: datetime
    updated_at: datetime | None
    #: Conversas que usam este modelo (preenchido em ``list_all`` — QA-005;
    #: 0 nas demais leituras pontuais).
    conversation_count: int = 0


@dataclass(frozen=True)
class ConversationRef:
    """Referência de conversa afetada por remoção de modelo (REQ-078)."""

    id: UUID
    title: str


class ModelRepository:
    """Persistência do registry de modelos (REQ-072/073)."""

    def __init__(self, pool: DatabasePool) -> None:
        self._pool = pool

    # ------------------------------------------------------------------ CRUD

    async def create(
        self,
        conn: asyncpg.Connection,
        *,
        name: str,
        display_name: str,
        protocol: str,
        provider: str,
        base_url: str,
        api_key_encrypted: str | None,
    ) -> ModelRecord:
        row = await conn.fetchrow(
            "INSERT INTO inference_models"
            " (name, display_name, protocol, provider, base_url,"
            "  api_key_encrypted, is_default)"
            f" VALUES ($1, $2, $3, $4, $5, $6, FALSE) RETURNING {_MODEL_COLUMNS}",
            name,
            display_name,
            protocol,
            provider,
            base_url,
            api_key_encrypted,
        )
        return _row_to_model(row)  # type: ignore[return-value]

    async def get(self, model_id: UUID) -> ModelRecord | None:
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                f"SELECT {_MODEL_COLUMNS} FROM inference_models WHERE id = $1",
                model_id,
            )
        return _row_to_model(row)

    async def get_by_name(self, name: str) -> ModelRecord | None:
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                f"SELECT {_MODEL_COLUMNS} FROM inference_models WHERE name = $1",
                name,
            )
        return _row_to_model(row)

    async def list_all(self) -> list[ModelRecord]:
        """Lista modelos com contagem de conversas por modelo (QA-005).

        Conversas **sem seleção** contam para o modelo padrão (REQ-075:
        sem seleção = modelo padrão).
        """
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                "SELECT m.id, m.name, m.display_name, m.protocol, m.provider,"
                " m.base_url, m.api_key_encrypted, m.github_token_encrypted,"
                " m.github_token_expires_at, m.is_default, m.created_at,"
                " m.updated_at,"
                " COUNT(c.id) AS conversation_count"
                " FROM inference_models m"
                " LEFT JOIN conversations c"
                " ON c.model_id = m.id OR (m.is_default AND c.model_id IS NULL)"
                " GROUP BY m.id ORDER BY m.created_at, m.name"
            )
        return map_rows(rows, _row_to_model)

    async def update(
        self,
        conn: asyncpg.Connection,
        *,
        model: ModelRecord,
        display_name: str | None,
        base_url: str | None,
        api_key_encrypted: str | None | _Unset = UNSET,
    ) -> ModelRecord:
        sets: list[str] = []
        args: list[Any] = []

        def add(clause: str, value: object) -> None:
            args.append(value)
            sets.append(f"{clause} = ${len(args)}")

        if display_name is not None:
            add("display_name", display_name)
        if base_url is not None:
            add("base_url", base_url)
        if api_key_encrypted is not UNSET:
            add("api_key_encrypted", api_key_encrypted)

        args.append(model.id)
        if not sets:
            row = await conn.fetchrow(
                f"SELECT {_MODEL_COLUMNS} FROM inference_models WHERE id = $1",
                model.id,
            )
            return _row_to_model(row)  # type: ignore[return-value]
        sets.append("updated_at = now()")
        row = await conn.fetchrow(
            f"UPDATE inference_models SET {', '.join(sets)}"
            f" WHERE id = ${len(args)} RETURNING {_MODEL_COLUMNS}",
            *args,
        )
        return _row_to_model(row)  # type: ignore[return-value]

    async def delete(self, conn: asyncpg.Connection, model_id: UUID) -> None:
        await conn.execute(
            "DELETE FROM inference_models WHERE id = $1", model_id
        )

    # -------------------------------------------------------------- padrão

    async def lock_for_update(self, conn: asyncpg.Connection, model_id: UUID) -> None:
        """Serializa operações sobre o modelo (RN-030 — precedents
        ``agents/service.py`` e ``mcp/service.py``)."""
        await conn.fetchrow(
            "SELECT id FROM inference_models WHERE id = $1 FOR UPDATE", model_id
        )

    async def set_github_token(
        self,
        conn: asyncpg.Connection,
        *,
        model_id: UUID,
        github_token_encrypted: str,
        github_token_expires_at: datetime | None,
    ) -> None:
        """Vincula o token GitHub criptografado à linha do modelo (QA-003).

        Nunca recebe nem retorna texto claro (RNF-019); chamado apenas
        pelo device flow após criptografar no vault dedicado.
        """
        await conn.execute(
            "UPDATE inference_models"
            " SET github_token_encrypted = $2, github_token_expires_at = $3,"
            " updated_at = now()"
            " WHERE id = $1",
            model_id,
            github_token_encrypted,
            github_token_expires_at,
        )

    async def clear_default(self, conn: asyncpg.Connection) -> None:
        """Remove a marcação de padrão de qualquer modelo (RN-030)."""
        await conn.execute(
            "UPDATE inference_models SET is_default = FALSE WHERE is_default"
        )

    async def set_default(self, conn: asyncpg.Connection, model_id: UUID) -> None:
        """Marca ``model_id`` como padrão (chamar após ``clear_default``)."""
        await conn.execute(
            "UPDATE inference_models SET is_default = TRUE, updated_at = now()"
            " WHERE id = $1",
            model_id,
        )

    async def count_all(self) -> int:
        async with self._pool.connection() as conn:
            return int(await conn.fetchval("SELECT COUNT(*) FROM inference_models"))

    async def get_default(self) -> ModelRecord | None:
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                f"SELECT {_MODEL_COLUMNS} FROM inference_models"
                " WHERE is_default LIMIT 1"
            )
        return _row_to_model(row)

    # ------------------------------------------------------------ conversas

    async def count_conversations(self, model_id: UUID) -> int:
        async with self._pool.connection() as conn:
            return int(
                await conn.fetchval(
                    "SELECT COUNT(*) FROM conversations WHERE model_id = $1",
                    model_id,
                )
            )

    async def list_conversations(
        self, model_id: UUID, *, limit: int = 200
    ) -> list[ConversationRef]:
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                "SELECT id, title FROM conversations WHERE model_id = $1"
                " ORDER BY updated_at DESC NULLS LAST, created_at DESC"
                f" LIMIT {int(limit)}",
                model_id,
            )
        return [ConversationRef(id=row["id"], title=row["title"]) for row in rows]

    async def reassess_conversations(
        self, conn: asyncpg.Connection, *, model_id: UUID, default_id: UUID | None
    ) -> int:
        """Realoca conversas do modelo removido para o padrão (RN-032).

        Returns:
            Quantidade de conversas realocadas (mesma transação da remoção
            — AC-093).
        """
        result = await conn.execute(
            "UPDATE conversations SET model_id = $2 WHERE model_id = $1",
            model_id,
            default_id,
        )
        return int(result.split()[-1])


# ------------------------------------------------------------------ mapeadores


def _row_to_model(row: asyncpg.Record | None) -> ModelRecord | None:
    if row is None:
        return None
    keys = row.keys()
    count = row["conversation_count"] if "conversation_count" in keys else 0
    return ModelRecord(
        id=row["id"],
        name=row["name"],
        display_name=row["display_name"],
        protocol=row["protocol"],
        provider=row["provider"],
        base_url=row["base_url"],
        api_key_encrypted=row["api_key_encrypted"],
        github_token_encrypted=row["github_token_encrypted"],
        github_token_expires_at=row["github_token_expires_at"],
        is_default=row["is_default"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        conversation_count=int(count or 0),
    )
