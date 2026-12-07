"""Runner de execuções de agentes (passo 9 — REQ-008).

Handler do job ``agent_run``: transiciona a execução para ``RUNNING``,
monta o prompt com a identidade do agente (nome, especialidade e
instruções), gera a resposta exclusivamente pelo ``InferenceClient`` local
(RN-009), registra o resultado em ``agent_runs.result`` e encerra a
execução como ``SUCCEEDED``; falhas viram ``FAILED`` com o erro no log e a
exceção propaga para retry/DEAD via ``JobService``.
"""

# SDD: REQ-007, REQ-008, AC-008
from typing import Any
from uuid import UUID

from hanna.features.activities.service import ActivityService
from hanna.features.agents.repository import Agent, AgentRepository, AgentRun
from hanna.features.agents.service import (
    AGENT_RUN_ACTIVITY_KIND,
    AgentService,
)
from hanna.inference.client import InferenceClient
from hanna.shared.db import DatabasePool
from hanna.shared.exceptions import NotFoundError
from hanna.shared.logging import get_logger

logger = get_logger(__name__)


class AgentRunRunner:
    """Handler do job ``agent_run`` (registrado no worker — passo 9).

    Fluxo: ``QUEUED → RUNNING`` (log) → prompt com identidade do agente →
    geração local via ``InferenceClient`` → ``result`` + ``SUCCEEDED``
    (log + atividade). Cancelamento concorrente é detectado na borda:
    execução já ``CANCELLED`` não é sobrescrita.
    """

    def __init__(
        self,
        pool: DatabasePool,
        repository: AgentRepository,
        agents: AgentService,
        inference: InferenceClient,
        activity_service: ActivityService,
    ) -> None:
        self._pool = pool
        self._repo = repository
        self._agents = agents
        self._inference = inference
        self._activities = activity_service

    async def run(self, payload: dict[str, Any]) -> None:
        """Executa uma execução de agente; levanta exceção em falha.

        Raises:
            NotFoundError: execução/agente não encontrado (job órfão).
            InferenceError: falha de inferência local (retry/DEAD).
        """
        run_id = UUID(str(payload["agent_run_id"]))
        run = await self._repo.get_run(run_id)
        if run is None:
            msg = f"execução {run_id} não encontrada"
            raise NotFoundError(msg)
        if run.status != "QUEUED":
            # Job duplicado/reexecutado: já iniciada ou finalizada.
            logger.info("agent_run_skip", run_id=str(run_id), status=run.status)
            return

        agent = await self._repo.get(run.agent_id)
        if agent is None:  # pragma: no cover — FK garante existência
            msg = f"agente {run.agent_id} não encontrado"
            raise NotFoundError(msg)

        # QUEUED → RUNNING com log de início (AC-008).
        run = await self._agents.transition_run(run_id, status="RUNNING")
        await self._log(run.id, "info", "execução iniciada")
        activity = await self._activities.start(
            AGENT_RUN_ACTIVITY_KIND,
            summary=f"Execução do agente {agent.name} iniciada",
            payload={"agent_id": str(agent.id), "agent_run_id": str(run.id)},
            event_type="AgentRunStarted",
        )

        try:
            content = await self._generate(agent, run.input)
        except Exception as exc:
            await self._log(run.id, "error", f"falha: {exc}")
            await self._fail(run, activity.activity.id, str(exc))
            raise

        await self._log(run.id, "info", "resposta gerada")
        result = {"content": content}
        run = await self._agents.transition_run(
            run_id, status="SUCCEEDED", result=result
        )
        await self._activities.complete(
            activity.activity.id,
            summary=f"Execução do agente {agent.name} concluída",
        )
        logger.info("agent_run_done", run_id=str(run_id))

    async def _generate(self, agent: Agent, input_data: dict[str, Any]) -> str:
        """Monta o prompt com a identidade do agente e gera localmente."""
        instructions = agent.instructions or "Responda de forma útil e direta."
        specialty = agent.specialty or "assistente geral"
        system = (
            f"Você é {agent.name}, um agente com especialidade em "
            f"{specialty}.\n{instructions}"
        )
        task = input_data.get("input") or input_data.get("prompt") or ""
        messages: list[dict[str, str]] = [
            {"role": "system", "content": system},
            {"role": "user", "content": str(task)},
        ]
        return await self._inference.complete(messages)

    async def _fail(self, run: AgentRun, activity_id: UUID, error: str) -> None:
        """Registra FAILED com o erro e marca a atividade como falha."""
        try:
            await self._agents.transition_run(run.id, status="FAILED", error=error)
        except Exception:  # noqa: BLE001 — falha de transição não mascara a original
            logger.warning("agent_run_fail_transition_error", run_id=str(run.id))
        await self._activities.fail(activity_id, summary=f"Execução falhou: {error}")

    async def _log(self, run_id: UUID, level: str, message: str) -> None:
        """Acrescenta um log na execução (observabilidade — REQ-008)."""
        async with self._pool.transaction() as conn:
            await self._repo.add_log(conn, run_id=run_id, level=level, message=message)


__all__ = ["AgentRunRunner"]
