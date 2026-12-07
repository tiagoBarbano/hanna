"""Serviço de agentes e execuções (REQ-007/008, plano §4.5).

Regras do domínio:
- CRUD de agentes (REQ-007/AC-007): cadastro, edição e revogação;
- disparo de execuções com o ciclo de vida
  ``QUEUED → RUNNING → SUCCEEDED | FAILED | CANCELLED`` (REQ-008/plano §4.4):
  a criação registra a execução como ``QUEUED`` e enfileira o job
  ``agent_run`` (outbox transacional — mesmo efeito + job na mesma
  transação);
- cancelamento de execução ativa (AC-015) com evento no log;
- logs de execução (observabilidade — REQ-008).
"""

# SDD: REQ-007, REQ-008, AC-007, AC-008, AC-015
from typing import Any
from uuid import UUID

import asyncpg

from hanna.features.agents.repository import (
    FINAL_RUN_STATUSES,
    Agent,
    AgentRepository,
    AgentRun,
    AgentRunLog,
    allowed_run_transitions,
)
from hanna.features.jobs.service import JobService
from hanna.shared.db import DatabasePool
from hanna.shared.exceptions import ConflictError, NotFoundError
from hanna.shared.logging import get_logger

logger = get_logger(__name__)

#: Kind do job de execução de agente (handler no worker — passo 9).
AGENT_RUN_JOB = "agent_run"

#: Kind da atividade registrada por execução de agente (REQ-008).
AGENT_RUN_ACTIVITY_KIND = "execucao_agente"


def _validate_transition(current: str, target: str) -> None:
    if target not in allowed_run_transitions(current):
        msg = f"transição de execução inválida: {current} → {target}"
        raise ConflictError(msg)


class AgentService:
    """Operações de agentes e execuções (REQ-007/008)."""

    def __init__(
        self, pool: DatabasePool, repository: AgentRepository, jobs: JobService
    ) -> None:
        self._pool = pool
        self._repo = repository
        self._jobs = jobs

    # ---------------------------------------------------------------- agentes

    async def list_all(self) -> list[Agent]:
        return await self._repo.list_all()

    async def get(self, agent_id: UUID) -> Agent:
        agent = await self._repo.get(agent_id)
        if agent is None:
            msg = f"agente {agent_id} não encontrado"
            raise NotFoundError(msg)
        return agent

    async def create(
        self,
        *,
        name: str,
        specialty: str = "",
        instructions: str = "",
        settings: dict[str, Any] | None = None,
    ) -> Agent:
        """Cadastra um agente (REQ-007/AC-007)."""
        async with self._pool.transaction() as conn:
            agent = await self._repo.create(
                conn=conn,
                name=name,
                specialty=specialty,
                instructions=instructions,
                settings=settings or {},
            )
        logger.info("agent_created", agent_id=str(agent.id))
        return agent

    async def update(
        self,
        agent_id: UUID,
        *,
        name: str | None = None,
        specialty: str | None = None,
        instructions: str | None = None,
        settings: dict[str, Any] | None = None,
    ) -> Agent:
        """Edita um agente (REQ-007)."""
        async with self._pool.transaction() as conn:
            agent = await self._get_agent_for_update(conn, agent_id)
            agent = await self._repo.update(
                conn,
                agent=agent,
                name=name,
                specialty=specialty,
                instructions=instructions,
                settings=settings,
            )
        logger.info("agent_updated", agent_id=str(agent.id))
        return agent

    async def delete(self, agent_id: UUID) -> None:
        """Revoga um agente (execuções caem em cascata — V005)."""
        if await self._repo.get(agent_id) is None:
            msg = f"agente {agent_id} não encontrado"
            raise NotFoundError(msg)
        await self._repo.delete(agent_id)

    # ------------------------------------------------------------------ runs

    async def list_runs(self, *, agent_id: UUID | None = None) -> list[AgentRun]:
        return await self._repo.list_runs(agent_id=agent_id)

    async def get_run(self, run_id: UUID) -> AgentRun:
        run = await self._repo.get_run(run_id)
        if run is None:
            msg = f"execução {run_id} não encontrada"
            raise NotFoundError(msg)
        return run

    async def start_run(
        self,
        *,
        agent_id: UUID,
        input_data: dict[str, Any] | None = None,
    ) -> AgentRun:
        """Dispara uma execução: cria ``QUEUED`` + job na MESMA transação.

        Raises:
            NotFoundError (404): agente inexistente.
        """
        async with self._pool.transaction() as conn:
            agent = await self._get_agent_for_update(conn, agent_id)
            run = await self._repo.create_run(
                conn, agent_id=agent.id, input_data=input_data or {}
            )
            await self._jobs.enqueue_in(
                conn,
                kind=AGENT_RUN_JOB,
                payload={"agent_run_id": str(run.id)},
            )
        logger.info("agent_run_queued", run_id=str(run.id), agent_id=str(agent.id))
        return run

    async def transition_run(
        self,
        run_id: UUID,
        *,
        status: str,
        result: dict[str, Any] | None = None,
        error: str | None = None,
    ) -> AgentRun:
        """Transiciona o estado de uma execução (uso do runner/worker).

        Raises:
            ConflictError (409): transição inválida na máquina da REQ-008.
        """
        async with self._pool.transaction() as conn:
            run = await self._get_run_for_update(conn, run_id)
            _validate_transition(run.status, status)
            mark_started = status == "RUNNING" and run.started_at is None
            mark_finished = status in FINAL_RUN_STATUSES
            run = await self._repo.transition_run(
                conn,
                run=run,
                status=status,
                result=result,
                error=error,
                mark_started=mark_started,
                mark_finished=mark_finished,
            )
            await self._repo.add_log(
                conn,
                run_id=run.id,
                level="info",
                message=f"estado: {run.status}",
            )
        return run

    async def cancel_run(self, run_id: UUID) -> AgentRun:
        """Cancela uma execução ativa (AC-015).

        Raises:
            ConflictError (409): execução já terminal.
        """
        async with self._pool.transaction() as conn:
            run = await self._get_run_for_update(conn, run_id)
            if run.status in FINAL_RUN_STATUSES:
                msg = f"execução {run_id} já está terminal ({run.status})"
                raise ConflictError(msg)
            run = await self._repo.transition_run(
                conn, run=run, status="CANCELLED", mark_finished=True
            )
            await self._repo.add_log(
                conn,
                run_id=run.id,
                level="info",
                message="execução cancelada pelo usuário",
            )
        logger.info("agent_run_cancelled", run_id=str(run.id))
        return run

    async def logs(self, run_id: UUID) -> list[AgentRunLog]:
        """Logs de uma execução (observabilidade — REQ-008)."""
        if await self._repo.get_run(run_id) is None:
            msg = f"execução {run_id} não encontrada"
            raise NotFoundError(msg)
        return await self._repo.logs(run_id)

    # -------------------------------------------------------------- privados

    async def _get_agent_for_update(
        self, conn: asyncpg.Connection, agent_id: UUID
    ) -> Agent:
        row = await conn.fetchrow(
            "SELECT id FROM agents WHERE id = $1 FOR UPDATE", agent_id
        )
        if row is None:
            msg = f"agente {agent_id} não encontrado"
            raise NotFoundError(msg)
        agent = await self._repo.get(agent_id)
        if agent is None:  # pragma: no cover — corrida teórica
            msg = f"agente {agent_id} não encontrado"
            raise NotFoundError(msg)
        return agent

    async def _get_run_for_update(
        self, conn: asyncpg.Connection, run_id: UUID
    ) -> AgentRun:
        row = await conn.fetchrow(
            "SELECT id FROM agent_runs WHERE id = $1 FOR UPDATE", run_id
        )
        if row is None:
            msg = f"execução {run_id} não encontrada"
            raise NotFoundError(msg)
        run = await self._repo.get_run(run_id)
        if run is None:  # pragma: no cover — corrida teórica
            msg = f"execução {run_id} não encontrada"
            raise NotFoundError(msg)
        return run


__all__ = [
    "AGENT_RUN_ACTIVITY_KIND",
    "AGENT_RUN_JOB",
    "AgentService",
]
