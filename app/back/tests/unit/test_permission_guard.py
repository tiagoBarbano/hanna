"""Testes unitários da guarda de permissões (passo 3 do plano §7).

SDD: AC-009, AC-024, REQ-009, RN-001, RN-008
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from hanna.features.activities.service import ActivityService
from hanna.features.approvals.service import ApprovalService
from hanna.features.permissions.repository import Tool
from hanna.features.permissions.service import (
    CONDITIONAL_ACTIVITY_KIND,
    PermissionGuard,
    ToolAction,
)
from hanna.shared.exceptions import PermissionDeniedError
from tests.fixtures.fakes import (
    ControlledClock,
    FakeActivityRepository,
    FakeApprovalRepository,
    FakeAuditLogRepository,
    FakeToolPermissionRepository,
    FakeToolRepository,
)

FIXED_NOW = datetime(2026, 12, 6, 12, 0, 0, tzinfo=UTC)


@dataclass
class GuardBundle:
    """Agregado de testes: guarda + fakes observáveis."""

    guard: PermissionGuard
    activities: FakeActivityRepository
    audit: FakeAuditLogRepository
    permissions: FakeToolPermissionRepository
    approvals: FakeApprovalRepository


@pytest.fixture
def clock() -> ControlledClock:
    return ControlledClock(FIXED_NOW)


@pytest.fixture
def tool() -> Tool:
    return Tool(
        id=uuid4(),
        name="shell",
        description="Execução de comando local (RN-008)",
        enabled=True,
        created_at=FIXED_NOW,
    )


@pytest.fixture
def disabled_tool() -> Tool:
    return Tool(
        id=uuid4(),
        name="legacy",
        description="Ferramenta desabilitada",
        enabled=False,
        created_at=FIXED_NOW,
    )


@pytest.fixture
def bundle(tool: Tool, disabled_tool: Tool, clock: ControlledClock) -> GuardBundle:
    activity_repository = FakeActivityRepository()
    audit_repository = FakeAuditLogRepository()
    permissions_repository = FakeToolPermissionRepository()
    approvals_repository = FakeApprovalRepository()
    activities = ActivityService(activity_repository)
    approvals = ApprovalService(
        approvals_repository, activities, audit_repository, clock=clock
    )
    guard = PermissionGuard(
        FakeToolRepository([tool, disabled_tool]),
        permissions_repository,
        activities,
        audit_repository,
        approvals,
    )
    return GuardBundle(
        guard=guard,
        activities=activity_repository,
        audit=audit_repository,
        permissions=permissions_repository,
        approvals=approvals_repository,
    )


class TestPermissionGuardBlocksUnrestricted:
    """Ação fora da allowlist/sem permissão → 403 + auditoria (AC-009)."""

    # SDD: AC-009, REQ-009, RN-001
    async def test_permission_guard_blocks_unrestricted_unknown_tool(
        self, bundle: GuardBundle
    ) -> None:
        action = ToolAction(tool_id=uuid4(), operation="run: rm -rf /")
        with pytest.raises(PermissionDeniedError) as exc_info:
            await bundle.guard.authorize(action)
        assert exc_info.value.status_code == 403
        assert exc_info.value.code == "permission_denied"
        assert len(bundle.audit.entries) == 1
        assert bundle.audit.entries[0].action == "tool_action_denied"
        assert bundle.audit.entries[0].payload["reason"] == "tool_not_in_allowlist"

    # SDD: AC-009, REQ-009
    async def test_permission_guard_blocks_disabled_tool(
        self, bundle: GuardBundle, disabled_tool: Tool
    ) -> None:
        bundle.permissions.seed(disabled_tool.id, None, "LIVRE")
        action = ToolAction(tool_id=disabled_tool.id, operation="run: anything")
        with pytest.raises(PermissionDeniedError):
            await bundle.guard.authorize(action)
        assert bundle.audit.entries[0].payload["reason"] == "tool_not_in_allowlist"

    # SDD: AC-009, RN-001, RN-008
    async def test_permission_guard_blocks_missing_grant(
        self, bundle: GuardBundle, tool: Tool
    ) -> None:
        action = ToolAction(tool_id=tool.id, operation="run: ls")
        with pytest.raises(PermissionDeniedError) as exc_info:
            await bundle.guard.authorize(action)
        assert exc_info.value.status_code == 403
        assert bundle.audit.entries[0].payload["reason"] == "permission_not_granted"


class TestPermissionLevels:
    """Classificação livre/condicionada/protegida (RN-001)."""

    # SDD: RN-001, AC-024
    async def test_free_action_is_authorized_without_extra_layer(
        self, bundle: GuardBundle, tool: Tool
    ) -> None:
        bundle.permissions.seed(tool.id, None, "LIVRE")
        decision = await bundle.guard.authorize(
            ToolAction(tool_id=tool.id, operation="read_notes")
        )
        assert decision.action_class == "LIVRE"
        assert bundle.approvals.rows == []

    # SDD: AC-024, RN-001, REQ-014
    async def test_conditional_action_is_logged_in_activities(
        self, bundle: GuardBundle, tool: Tool
    ) -> None:
        bundle.permissions.seed(tool.id, None, "CONDICIONADA")
        decision = await bundle.guard.authorize(
            ToolAction(tool_id=tool.id, operation="add_note")
        )
        assert decision.action_class == "CONDICIONADA"

        activities = [row.activity for row in bundle.activities.rows]
        conditional = [
            row for row in activities if row.kind == CONDITIONAL_ACTIVITY_KIND
        ]
        assert len(conditional) == 1
        assert conditional[0].payload["tool_id"] == str(tool.id)
        assert conditional[0].payload["operation"] == "add_note"
        assert conditional[0].payload["agent_id"] is None
        # RN-001: não exige camada extra de aprovação.
        assert bundle.approvals.rows == []


class TestConditionalAutonomyRevocable:
    """Permissões revogáveis por agente/ferramenta (AC-024, RN-001)."""

    # SDD: AC-024, RN-001
    async def test_conditional_autonomy_logged_and_revocable(
        self, bundle: GuardBundle, tool: Tool
    ) -> None:
        agent_a = uuid4()
        agent_b = uuid4()
        bundle.permissions.seed(tool.id, agent_a, "CONDICIONADA")
        bundle.permissions.seed(tool.id, agent_b, "LIVRE")
        action_a = ToolAction(tool_id=tool.id, operation="op", agent_id=agent_a)
        action_b = ToolAction(tool_id=tool.id, operation="op", agent_id=agent_b)

        # Ação condicionada registrada no log de atividades (RN-001/AC-024).
        await bundle.guard.authorize(action_a)
        assert len(bundle.activities.rows) == 1

        # Revogação por agente: agente A bloqueado, agente B permanece.
        assert await bundle.permissions.revoke(tool.id, agent_a) == 1
        with pytest.raises(PermissionDeniedError):
            await bundle.guard.authorize(action_a)
        decision_b = await bundle.guard.authorize(action_b)
        assert decision_b.action_class == "LIVRE"

        # Revogação por ferramenta (grant global).
        bundle.permissions.seed(tool.id, None, "LIVRE")
        assert await bundle.permissions.revoke(tool.id, None) == 1
        assert await bundle.permissions.find(tool.id, None) is None
