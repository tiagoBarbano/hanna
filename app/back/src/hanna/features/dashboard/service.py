"""Serviço do dashboard (plano §4.5 — passo 12).

Agrega os CINCO elementos do REQ-013/AC-014: saudação contextual,
atividades em andamento, tarefas prioritárias, notificações e agentes
ativos. Nenhuma regra de escrita: apenas leitura/agregação.
"""

# SDD: REQ-013, AC-014, RN-007
# SDD: REQ-028, RNF-007 (dashboard-ultima-execucao)
from dataclasses import dataclass, field
from datetime import datetime

from hanna.features.dashboard.digest_repository import (
    DigestRepository,
    TodayDigest,
)
from hanna.features.dashboard.repository import (
    ActiveAgent,
    DashboardActivity,
    DashboardNotification,
    DashboardRepository,
    DashboardScheduleRun,
    DashboardTask,
)
from hanna.shared.logging import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True)
class DashboardView:
    """Projeção de leitura do dashboard (cinco elementos do REQ-013)."""

    greeting: str
    activities_in_progress: list[DashboardActivity] = field(default_factory=list)
    priority_tasks: list[DashboardTask] = field(default_factory=list)
    notifications: list[DashboardNotification] = field(default_factory=list)
    active_agents: list[ActiveAgent] = field(default_factory=list)
    recent_schedule_runs: list[DashboardScheduleRun] = field(default_factory=list)
    # Digest do dia (digest-diario-mural — AC-065); None quando ausente.
    digest: TodayDigest | None = None


class DashboardService:
    """Montagem da visão geral da assistente (REQ-013)."""

    def __init__(
        self,
        repository: DashboardRepository,
        *,
        username: str = "owner",
        digests: DigestRepository | None = None,
    ) -> None:
        self._repository = repository
        self._username = username
        self._digests = digests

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
            recent_schedule_runs=await self._recent_schedule_runs(),
            digest=await self._today_digest(),
        )

    async def _today_digest(self) -> TodayDigest | None:
        """Digest do dia (REQ-051) com degradação graciosa.

        Ausente, ``FALHOU`` ou erro de leitura viram ``None`` — o mural
        segue renderizando sem o post-it (RNF-011; padrão RNF-007).
        """
        if self._digests is None:
            return None
        try:
            return await self._digests.today_digest(
                day=datetime.now().astimezone().date()
            )
        except Exception:  # noqa: BLE001 — degradação graciosa
            logger.exception("falha ao carregar digest do dia")
            return None

    async def _recent_schedule_runs(self) -> list[DashboardScheduleRun]:
        """Últimas execuções concluídas (REQ-028) com degradação graciosa.

        RNF-007: falha nesta consulta não impede as demais seções — o
        card recebe lista vazia e o erro fica apenas no log.
        """
        try:
            return await self._repository.recent_schedule_runs()
        except Exception:  # noqa: BLE001 — degradação graciosa (RNF-007)
            logger.exception("falha ao carregar últimas execuções de agendamentos")
            return []


def _period_greeting(now: datetime) -> str:
    """Saudação contextual pelo período do dia."""
    if now.hour < 12:
        return "Bom dia"
    if now.hour < 18:
        return "Boa tarde"
    return "Boa noite"
