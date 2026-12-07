"""Serviço do dashboard (plano §4.5 — passo 12).

Agrega os CINCO elementos do REQ-013/AC-014: saudação contextual,
atividades em andamento, tarefas prioritárias, notificações e agentes
ativos. Nenhuma regra de escrita: apenas leitura/agregação.
"""

# SDD: REQ-013, AC-014, RN-007
from dataclasses import dataclass, field
from datetime import datetime

from hanna.features.dashboard.repository import (
    ActiveAgent,
    DashboardActivity,
    DashboardNotification,
    DashboardRepository,
    DashboardTask,
)


@dataclass(frozen=True)
class DashboardView:
    """Projeção de leitura do dashboard (cinco elementos do REQ-013)."""

    greeting: str
    activities_in_progress: list[DashboardActivity] = field(default_factory=list)
    priority_tasks: list[DashboardTask] = field(default_factory=list)
    notifications: list[DashboardNotification] = field(default_factory=list)
    active_agents: list[ActiveAgent] = field(default_factory=list)


class DashboardService:
    """Montagem da visão geral da assistente (REQ-013)."""

    def __init__(
        self, repository: DashboardRepository, *, username: str = "owner"
    ) -> None:
        self._repository = repository
        self._username = username

    async def assemble(self, *, now: datetime | None = None) -> DashboardView:
        """Agrupa os cinco elementos do dashboard (AC-014).

        A saudação é contextual pelo período do dia (manhã/tarde/noite) e
        pelo nome do usuário single-user (RN-006).
        """
        current = now or datetime.now()
        greeting = f"{_period_greeting(current)}, {self._username}!"
        return DashboardView(
            greeting=greeting,
            activities_in_progress=await self._repository.activities_in_progress(),
            priority_tasks=await self._repository.priority_tasks(),
            notifications=await self._repository.notifications(),
            active_agents=await self._repository.active_agents(),
        )


def _period_greeting(now: datetime) -> str:
    """Saudação contextual pelo período do dia."""
    if now.hour < 12:
        return "Bom dia"
    if now.hour < 18:
        return "Boa tarde"
    return "Boa noite"
