"""Repositório do digest diário (REQ-049..053).

Leitura dos fatos do dia (só metadados — REQ-053) e persistência do
digest em ``daily_digests`` (upsert por data local do servidor).

O prompt do modelo recebe apenas títulos/kinds/statuses/horários; nunca
corpo de conteúdo externo (RN-017 por analogia) nem payloads completos
de propostas (V-01 da validação do plano).
"""

# SDD: REQ-050, REQ-051, REQ-053, RNF-011
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from hanna.shared.db import DatabasePool

#: Limite de itens por seção no prompt (risco 2 da análise).
SECTION_LIMIT = 10


@dataclass(frozen=True)
class DigestFacts:
    """Metadados do dia para o prompt do digest (todos seções limitadas)."""

    schedule_runs: list[str]
    activities: list[str]
    notifications: list[str]
    tasks: list[str]
    proposals: list[str]

    def is_empty(self) -> bool:
        """True quando não há nenhum fato no dia."""
        return not any(
            (
                self.schedule_runs,
                self.activities,
                self.notifications,
                self.tasks,
                self.proposals,
            )
        )


@dataclass(frozen=True)
class TodayDigest:
    """Registro persistido do dia (REQ-051)."""

    status: str
    content: str | None
    generated_at: datetime


class DigestRepository:
    """Consultas do digest diário (asyncpg)."""

    def __init__(self, pool: DatabasePool) -> None:
        self._pool = pool

    async def today_facts(self, *, day: date) -> DigestFacts:
        """Metadados do dia corrente (janela local [00h, 24h)).

        Limites de :data:`SECTION_LIMIT` por seção; propostas entram só
        com metadados (kind da ação + status), nunca o payload completo
        (V-01).
        """
        start, end = _day_window(day)
        async with self._pool.connection() as conn:
            runs = await conn.fetch(
                "SELECT s.title, r.status FROM schedule_runs r "
                "JOIN schedules s ON s.id = r.schedule_id "
                "WHERE r.status IN ('CONCLUIDA', 'FALHOU') "
                "AND r.finished_at >= $1 AND r.finished_at < $2 "
                "ORDER BY r.finished_at DESC LIMIT $3",
                start,
                end,
                SECTION_LIMIT,
            )
            activities = await conn.fetch(
                "SELECT kind, status, summary FROM activities "
                "WHERE created_at >= $1 AND created_at < $2 "
                "ORDER BY created_at DESC, id DESC LIMIT $3",
                start,
                end,
                SECTION_LIMIT,
            )
            notifications = await conn.fetch(
                "SELECT kind, message FROM notifications "
                "WHERE created_at >= $1 AND created_at < $2 "
                "ORDER BY created_at DESC, id DESC LIMIT $3",
                start,
                end,
                SECTION_LIMIT,
            )
            tasks = await conn.fetch(
                "SELECT title, priority, status, due_date FROM tasks "
                "WHERE status IN ('ABERTA', 'EM_ANDAMENTO') "
                "AND (due_date = $1 OR priority = 'alta') "
                "ORDER BY CASE priority WHEN 'alta' THEN 0 WHEN 'media' "
                "THEN 1 ELSE 2 END, due_date ASC NULLS LAST LIMIT $2",
                day,
                SECTION_LIMIT,
            )
            proposals = await conn.fetch(
                "SELECT payload->>'action_type' AS action_type, status "
                "FROM approval_requests "
                "WHERE operation = 'chat_proposal' "
                "AND created_at >= $1 AND created_at < $2 "
                "ORDER BY created_at DESC LIMIT $3",
                start,
                end,
                SECTION_LIMIT,
            )
        return DigestFacts(
            schedule_runs=[
                f"{row['title']}: {row['status']}" for row in runs
            ],
            activities=[
                f"{row['kind']} ({row['status']}): {row['summary']}"
                for row in activities
            ],
            notifications=[
                f"{row['kind']}: {str(row['message'])[:120]}"
                for row in notifications
            ],
            tasks=[
                f"{row['title']} (prioridade {row['priority']}, "
                f"{row['status']}"
                + (f", prazo {row['due_date']}" if row["due_date"] else "")
                + ")"
                for row in tasks
            ],
            proposals=[
                f"proposta {row['action_type'] or 'ação'} ({row['status']})"
                for row in proposals
            ],
        )

    async def upsert_digest(
        self,
        *,
        day: date,
        status: str,
        content: str | None,
        error: str | None = None,
    ) -> None:
        """Registra/substitui o digest do dia (QO-003)."""
        query = (
            "INSERT INTO daily_digests (day, status, content, error) "
            "VALUES ($1, $2, $3, $4) "
            "ON CONFLICT (day) DO UPDATE SET "
            "status = EXCLUDED.status, content = EXCLUDED.content, "
            "error = EXCLUDED.error, generated_at = now()"
        )
        async with self._pool.connection() as conn:
            await conn.execute(query, day, status, content, error)

    async def today_digest(self, *, day: date) -> TodayDigest | None:
        """Digest do dia, se existir; conteúdo só quando CONCLUIDA."""
        query = (
            "SELECT status, content, generated_at FROM daily_digests "
            "WHERE day = $1"
        )
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(query, day)
        if row is None:
            return None
        content = row["content"] if row["status"] == "CONCLUIDA" else None
        return TodayDigest(
            status=row["status"],
            content=content,
            generated_at=row["generated_at"],
        )


def _day_window(day: date) -> tuple[datetime, datetime]:
    """Janela local ``[00h, 24h)`` do dia (fuso do servidor)."""
    start = datetime(day.year, day.month, day.day)
    start = start.astimezone()
    return start, start + timedelta(days=1)


__all__ = [
    "DigestFacts",
    "DigestRepository",
    "SECTION_LIMIT",
    "TodayDigest",
]
