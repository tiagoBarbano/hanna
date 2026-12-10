"""Repositório de solicitações de aprovação (asyncpg, SQL parametrizado).

Estados (plano §4.4, INC-02): ``PENDENTE → APROVADA | REJEITADA | EXPIRADA``.
"""

# SDD: RN-002..004, REQ-010
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

import asyncpg

from hanna.shared.db import DatabasePool
from hanna.shared.mapping import map_rows

ApprovalStatus = str  # "PENDENTE" | "APROVADA" | "REJEITADA" | "EXPIRADA"

_COLUMNS = "id, operation, payload, status, created_at, expires_at, decided_at"


@dataclass(frozen=True)
class ApprovalRequest:
    """Entidade de domínio ``ApprovalRequest`` (aprovação por operação)."""

    id: UUID
    operation: str
    payload: dict[str, Any]
    status: ApprovalStatus
    created_at: datetime
    expires_at: datetime
    decided_at: datetime | None


class ApprovalRequestRepository:
    """Persistência de ``approval_requests`` com transições atômicas."""

    def __init__(self, pool: DatabasePool) -> None:
        self._pool = pool

    async def create(
        self,
        *,
        operation: str,
        payload: dict[str, Any] | None,
        expires_at: datetime,
    ) -> ApprovalRequest:
        """Cria uma solicitação em estado ``PENDENTE``."""
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                "INSERT INTO approval_requests (operation, payload, expires_at) "
                "VALUES ($1, $2, $3) "
                f"RETURNING {_COLUMNS}",
                operation,
                payload if payload is not None else {},
                expires_at,
            )
        request = _row_to_request(row)
        if request is None:  # pragma: no cover — INSERT RETURNING sempre retorna
            raise RuntimeError("INSERT em approval_requests não retornou linha")
        return request

    async def find_by_id(self, request_id: UUID) -> ApprovalRequest | None:
        """Busca solicitação por id."""
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                f"SELECT {_COLUMNS} FROM approval_requests WHERE id = $1",
                request_id,
            )
        return _row_to_request(row)

    async def list_page(
        self, *, status: ApprovalStatus | None = None, limit: int = 50, offset: int = 0
    ) -> tuple[list[ApprovalRequest], int]:
        """Lista solicitações paginadas (filtro opcional por estado)."""
        async with self._pool.connection() as conn:
            if status is None:
                rows = await conn.fetch(
                    f"SELECT {_COLUMNS} FROM approval_requests "
                    "ORDER BY created_at DESC LIMIT $1 OFFSET $2",
                    limit,
                    offset,
                )
                total = await conn.fetchval("SELECT COUNT(*) FROM approval_requests")
            else:
                rows = await conn.fetch(
                    f"SELECT {_COLUMNS} FROM approval_requests WHERE status = $3 "
                    "ORDER BY created_at DESC LIMIT $1 OFFSET $2",
                    limit,
                    offset,
                    status,
                )
                total = await conn.fetchval(
                    "SELECT COUNT(*) FROM approval_requests WHERE status = $1", status
                )
        requests = map_rows(rows, _row_to_request)
        return requests, int(total or 0)

    async def decide(
        self,
        request_id: UUID,
        new_status: ApprovalStatus,
        *,
        now: datetime,
        decision_options: dict[str, Any] | None = None,
    ) -> ApprovalRequest | None:
        """Transição atômica ``PENDENTE → APROVADA|REJEITADA``.

        Só decide se ainda ``PENDENTE`` e não expirada (defesa em profundidade
        contra aprovação de solicitação vencida, RN-003).

        ``decision_options`` são mesclados no ``payload`` no **mesmo**
        UPDATE (V-01 da validação do plano ``consulta-web-agente`` — D-3):
        sem janela em que a decisão exista sem a opção de "lembrar".
        ``payload`` nunca é NULL (default ``{}`` na criação), então o merge
        com ``COALESCE`` é seguro.

        Returns:
            A solicitação atualizada; ``None`` se não estava pendente/válida.
        """
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                f"UPDATE approval_requests SET status = $2, decided_at = $3, "
                "payload = payload || COALESCE($4::jsonb, '{}'::jsonb) "
                "WHERE id = $1 AND status = 'PENDENTE' AND expires_at > $3 "
                f"RETURNING {_COLUMNS}",
                request_id,
                new_status,
                now,
                decision_options,
            )
        return _row_to_request(row)

    async def expire_pending(self, *, now: datetime) -> list[ApprovalRequest]:
        """Transiciona ``PENDENTE → EXPIRADA`` quando ``expires_at`` venceu.

        Equivale a ``created_at + 15min < now`` do plano §2.3 (``expires_at``
        é criado como ``created_at + ttl``); o limite é inclusivo
        (``expires_at <= now``).
        """
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                f"UPDATE approval_requests SET status = 'EXPIRADA' "
                "WHERE status = 'PENDENTE' AND expires_at <= $1 "
                f"RETURNING {_COLUMNS}",
                now,
            )
        return map_rows(rows, _row_to_request)

    async def list_by_operation_status(
        self,
        *,
        operation: str,
        status: ApprovalStatus,
        limit: int = 100,
        exclude_marked_by: tuple[str, str] | None = None,
    ) -> list[ApprovalRequest]:
        """Solicitações de uma operação em um estado (varredura de execução).

        Usada pela varredura de propostas do chat (``chat-que-age`` —
        ``operation="chat_proposal"``, ``status="APROVADA"``).

        Args:
            exclude_marked_by: par ``(kind, payload_key)``; solicitações que
                já possuem atividade ``kind`` com
                ``payload->>payload_key = id`` são excluídas na consulta.
                Evita que o batch da varredura fique ocupado por
                propostas já processadas (R-01 da revisão independente —
                starvation de propostas novas além do limite).
        """
        exclude_clause = ""
        params: list[Any] = [operation, status]
        if exclude_marked_by is not None:
            kind, key = exclude_marked_by
            exclude_clause = (
                " AND NOT EXISTS (SELECT 1 FROM activities a"
                " WHERE a.kind = $3"
                f" AND a.payload->>'{key}' = ar.id::text)"
            )
            params.append(kind)
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                f"SELECT {_COLUMNS} FROM approval_requests ar "
                f"WHERE ar.operation = $1 AND ar.status = $2"
                f"{exclude_clause} "
                "ORDER BY ar.created_at, ar.id LIMIT $4",
                *params,
                limit,
            )
        return map_rows(rows, _row_to_request)

    async def list_by_conversation(
        self,
        *,
        operation: str,
        conversation_id: UUID,
        limit: int = 100,
    ) -> list[ApprovalRequest]:
        """Solicitações cujo ``payload->>'conversation_id'`` é a conversa.

        Endpoint de leitura de propostas do chat
        (``GET /conversations/{id}/proposals``).
        """
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                f"SELECT {_COLUMNS} FROM approval_requests "
                "WHERE operation = $1 "
                "AND payload->>'conversation_id' = $2 "
                "ORDER BY created_at, id LIMIT $3",
                operation,
                # payload->>'conversation_id' é texto: asyncpg exige str.
                str(conversation_id),
                limit,
            )
        return map_rows(rows, _row_to_request)


def _row_to_request(row: asyncpg.Record | None) -> ApprovalRequest | None:
    if row is None:
        return None
    return ApprovalRequest(
        id=row["id"],
        operation=row["operation"],
        payload=row["payload"],
        status=row["status"],
        created_at=row["created_at"],
        expires_at=row["expires_at"],
        decided_at=row["decided_at"],
    )
