"""Serviços de permissões: ``PermissionGuard`` e ``ToolService``.

``PermissionGuard`` é o ponto único de classificação/autorização de ações
(plano §4.1/§4.5): livre, condicionada ou protegida (RN-001), com allowlist
de ferramentas e revogação por agente/ferramenta. Nenhuma outra camada
autoriza ações.
"""

# SDD: RN-001, RN-008, REQ-009, AC-009, AC-010, AC-024, AC-025
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from hanna.features.activities.repository import AuditLogRepository
from hanna.features.activities.service import ActivityService
from hanna.features.approvals.service import ApprovalService
from hanna.features.permissions.repository import (
    Tool,
    ToolPermission,
    ToolPermissionRepository,
    ToolRepository,
)
from hanna.shared.events import InProcessEventBus
from hanna.shared.exceptions import (
    ApprovalRequiredError,
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
)
from hanna.shared.logging import get_logger

logger = get_logger(__name__)

#: Classificações de autonomia (RN-001; CHECK no banco V007).
PERMISSION_LEVELS = frozenset({"LIVRE", "CONDICIONADA", "PROTEGIDA"})

#: Kind da atividade registrada para autonomia condicionada (RN-001/AC-024).
CONDITIONAL_ACTIVITY_KIND = "autonomia_condicionada"


@dataclass(frozen=True)
class ToolAction:
    """Ação submetida à guarda de permissões.

    Attributes:
        tool_id: Ferramenta alvo (deve estar na allowlist — tabela ``tools``).
        operation: Operação específica (ex.: comando local); uma aprovação
            válida vale apenas para esta operação (RN-003).
        agent_id: Agente solicitante, quando a ação origina de um agente.
        payload: Detalhes da operação (registrados em auditoria/aprovação).
    """

    tool_id: UUID
    operation: str
    agent_id: UUID | None = None
    payload: dict[str, Any] | None = None


@dataclass(frozen=True)
class AuthorizationDecision:
    """Resultado de uma autorização de ação livre/condicionada."""

    tool: Tool
    permission: ToolPermission
    action_class: str  # "LIVRE" | "CONDICIONADA"


class PermissionGuard:
    """Ponto único de classificação e autorização de ações (RN-001).

    Regras:
    - Ferramenta fora da allowlist (inexistente/desabilitada) → negada + auditada.
    - Sem grant de permissão (allowlist de grants) → negada + auditada.
    - ``LIVRE`` → autorizada.
    - ``CONDICIONADA`` → autorizada e registrada no log de atividades (RN-001).
    - ``PROTEGIDA`` (inclui todo comando local, RN-008) → exige aprovação por
      operação válida; a guarda cria a solicitação (AC-010) e a execução fica
      bloqueada até aprovação explícita (RN-002).
    """

    def __init__(
        self,
        tools: ToolRepository,
        permissions: ToolPermissionRepository,
        activities: ActivityService,
        audit_repository: AuditLogRepository,
        approvals: ApprovalService,
        *,
        event_bus: InProcessEventBus | None = None,
    ) -> None:
        self._tools = tools
        self._permissions = permissions
        self._activities = activities
        self._audit = audit_repository
        self._approvals = approvals
        self._events = event_bus

    async def authorize(self, action: ToolAction) -> AuthorizationDecision:
        """Classifica e autoriza a ação; levanta erro quando bloqueada.

        Returns:
            Decisão para ações ``LIVRE``/``CONDICIONADA``.

        Raises:
            PermissionDeniedError (403): fora da allowlist/sem permissão.
            ApprovalRequiredError (403): ação protegida; a solicitação de
                aprovação foi criada e a execução fica bloqueada até decisão.
        """
        tool = await self._tools.find_by_id(action.tool_id)
        if tool is None or not tool.enabled:
            await self._deny(action, "tool_not_in_allowlist")
            raise PermissionDeniedError(
                "Tool is not in the allowlist", tool_id=str(action.tool_id)
            )

        permission = await self._permissions.find(action.tool_id, action.agent_id)
        if permission is None:
            await self._deny(action, "permission_not_granted")
            raise PermissionDeniedError(
                "No permission granted for this action",
                tool_id=str(action.tool_id),
                agent_id=str(action.agent_id) if action.agent_id else None,
            )

        if permission.permission == "PROTEGIDA":
            # RN-002/AC-010: criação da solicitação antes de qualquer execução.
            request = await self._approvals.create_request(
                operation=action.operation, payload=action.payload
            )
            raise ApprovalRequiredError(
                "Protected operation requires approval",
                approval_request_id=str(request.id),
                tool_id=str(action.tool_id),
            )

        if permission.permission == "CONDICIONADA":
            await self._log_conditional(action, tool)

        return AuthorizationDecision(
            tool=tool, permission=permission, action_class=permission.permission
        )

    async def confirm_approval(
        self, approval_request_id: UUID, action: ToolAction
    ) -> None:
        """Revalida aprovação na borda de uso antes de executar ação protegida.

        Raises:
            ApprovalRequiredError (403): aprovação ausente, expirada ou válida
                apenas para outra operação (RN-003/AC-011). A operação não
                executa sem aprovação válida revalidada neste instante.
        """
        try:
            await self._approvals.validate_use(approval_request_id, action.operation)
        except ConflictError as exc:
            raise ApprovalRequiredError(
                exc.message,
                approval_request_id=str(approval_request_id),
                reason=exc.code,
            ) from exc

    async def _log_conditional(self, action: ToolAction, tool: Tool) -> None:
        """RN-001/AC-024: autonomia condicionada registrada no histórico."""
        await self._activities.start(
            CONDITIONAL_ACTIVITY_KIND,
            summary=f"Ação condicionada: {tool.name} — {action.operation}",
            payload={
                "tool_id": str(action.tool_id),
                "agent_id": str(action.agent_id) if action.agent_id else None,
                "operation": action.operation,
            },
            event_type="ConditionalActionAuthorized",
        )
        if self._events is not None:
            await self._events.publish(
                "ConditionalActionAuthorized",
                {"tool_id": str(action.tool_id), "operation": action.operation},
            )

    async def _deny(self, action: ToolAction, reason: str) -> None:
        """Audita toda negação de permissão (AC-009)."""
        await self._audit.record(
            actor="system",
            action="tool_action_denied",
            target=str(action.tool_id),
            payload={
                "reason": reason,
                "operation": action.operation,
                "agent_id": str(action.agent_id) if action.agent_id else None,
            },
        )
        logger.warning(
            "tool_action_denied",
            reason=reason,
            tool_id=str(action.tool_id),
            operation=action.operation,
        )


class ToolService:
    """Operações de catálogo de ferramentas e permissões (RN-001/008)."""

    def __init__(
        self,
        tools: ToolRepository,
        permissions: ToolPermissionRepository,
        audit_repository: AuditLogRepository,
    ) -> None:
        self._tools = tools
        self._permissions = permissions
        self._audit = audit_repository

    async def list_tools(
        self, *, limit: int = 50, offset: int = 0
    ) -> tuple[list[Tool], list[ToolPermission], int]:
        """Lista ferramentas paginada + grants da página (composição na API)."""
        tools, total = await self._tools.list_page(limit=limit, offset=offset)
        grants: list[ToolPermission] = []
        for tool in tools:
            grants.extend(await self._permissions.list_for_tool(tool.id))
        return tools, grants, total

    async def update_permission(
        self,
        tool_id: UUID,
        *,
        permission: str,
        agent_id: UUID | None = None,
    ) -> ToolPermission:
        """Define (ou revoga com remoção do grant) a permissão de ferramenta.

        Raises:
            NotFoundError: ferramenta inexistente (404).
        """
        if permission not in PERMISSION_LEVELS:
            raise NotFoundError(  # pragma: no cover — validado pelo DTO
                f"Unknown permission level: {permission}", code="unknown_permission"
            )
        tool = await self._tools.find_by_id(tool_id)
        if tool is None:
            raise NotFoundError("Tool not found", code="tool_not_found")
        grant = await self._permissions.upsert(tool_id, agent_id, permission)
        await self._audit.record(
            actor="user",
            action="tool_permission_updated",
            target=str(tool_id),
            payload={
                "permission": permission,
                "agent_id": str(agent_id) if agent_id else None,
            },
        )
        return grant

    async def revoke_permission(
        self, tool_id: UUID, *, agent_id: UUID | None = None
    ) -> int:
        """Revoga permissão por agente/ferramenta (RN-001/AC-024).

        Returns:
            Quantidade de grants removidos.
        """
        removed = await self._permissions.revoke(tool_id, agent_id)
        await self._audit.record(
            actor="user",
            action="tool_permission_revoked",
            target=str(tool_id),
            payload={
                "agent_id": str(agent_id) if agent_id else None,
                "removed": removed,
            },
        )
        return removed
