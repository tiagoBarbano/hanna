"""Proatividade limitada a sugestões (plano §4.5 — passo 11).

REQ-015/RN-005: no MVP a HANNA não inicia ações autônomas. O
``ProactivityService`` é o único caminho proativo e sua dependência é
estruturalmente restrita a ``NotificationService`` (+ auditoria): ele
sugere e notifica, **sem qualquer caminho de execução** (nenhum job,
nenhuma execução de agente/comando — AC-016).
"""

# SDD: REQ-015, RN-005, AC-016
from typing import Any

from hanna.features.activities.repository import AuditLogRepository
from hanna.features.notifications.repository import Notification
from hanna.features.notifications.service import NotificationService

#: Ação auditada quando uma sugestão é gerada (plano §4.8).
SUGGESTION_EVENT = "SuggestionCreated"

#: Kind da notificação gerada por sugestão proativa.
SUGGESTION_NOTIFICATION_KIND = "suggestion"


class ProactivityService:
    """Gera **somente** sugestões/notificações (invariante estrutural).

    As únicas dependências deste serviço são a criação de notificação
    in-app e o registro de auditoria. Não há acesso a ``JobService``,
    ``AgentService``, ``CommandService`` ou qualquer executor: a sugestão
    nunca vira ação (AC-016).
    """

    def __init__(
        self,
        notifications: NotificationService,
        audit_repository: AuditLogRepository,
    ) -> None:
        self._notifications = notifications
        self._audit = audit_repository

    async def suggest(
        self,
        *,
        message: str,
        payload: dict[str, Any] | None = None,
    ) -> Notification:
        """Sugere uma ação ao usuário: apenas notifica, nunca executa.

        Returns:
            A notificação in-app criada (kind ``suggestion``).
        """
        notification = await self._notifications.notify(
            kind=SUGGESTION_NOTIFICATION_KIND, message=message
        )
        await self._audit.record(
            actor="hanna",
            action=SUGGESTION_EVENT,
            target=str(notification.id),
            payload=payload or {},
        )
        return notification
