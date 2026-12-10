"""Testes unitários do ciclo de vida de aprovações (passo 4 do plano §7).

Relógio controlado para expiração (padrão AC-022).

SDD: AC-010, AC-011, AC-022, REQ-010, RN-002, RN-003, RN-004
"""

from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest

from hanna.features.activities.service import ActivityService
from hanna.features.approvals.repository import ApprovalRequest
from hanna.features.approvals.service import (
    APPROVAL_ACTIVITY_KIND,
    ApprovalService,
)
from hanna.features.permissions.repository import Tool
from hanna.features.permissions.service import PermissionGuard, ToolAction
from hanna.shared.events import InProcessEventBus
from hanna.shared.exceptions import ApprovalRequiredError, ConflictError
from hanna.worker.scheduler import (
    EXPIRATION_RECONCILE_INTERVAL_SECONDS,
    EXPIRATION_RECONCILE_JOB_ID,
    PROPOSAL_SWEEP_JOB_ID,
    SCHEDULES_SWEEP_JOB_ID,
    build_scheduler,
    reconcile_expirations,
)
from tests.fixtures.fakes import (
    ControlledClock,
    FakeActivityRepository,
    FakeApprovalRepository,
    FakeAuditLogRepository,
    FakeToolPermissionRepository,
    FakeToolRepository,
)

FIXED_NOW = datetime(2026, 12, 6, 12, 0, 0, tzinfo=UTC)
FIFTEEN_MIN = timedelta(minutes=15)


@dataclass
class ApprovalBundle:
    """Agregado de testes: serviço/guarda + fakes observáveis."""

    service: ApprovalService
    activities: FakeActivityRepository
    audit: FakeAuditLogRepository
    approvals: FakeApprovalRepository
    permissions: FakeToolPermissionRepository
    events: list[str]

    def guard_for(self, tool: Tool) -> PermissionGuard:
        """Guarda apontando para um tool específico (allowlist de teste)."""
        return PermissionGuard(
            FakeToolRepository([tool]),
            self.permissions,
            ActivityService(self.activities),
            self.audit,
            self.service,
        )


def make_tool() -> Tool:
    return Tool(
        id=uuid4(), name="shell", description="", enabled=True, created_at=FIXED_NOW
    )


@pytest.fixture
def clock() -> ControlledClock:
    return ControlledClock(FIXED_NOW)


@pytest.fixture
def bundle(clock: ControlledClock) -> ApprovalBundle:
    activity_repository = FakeActivityRepository()
    audit_repository = FakeAuditLogRepository()
    approvals_repository = FakeApprovalRepository()
    permissions_repository = FakeToolPermissionRepository()
    activities = ActivityService(activity_repository)

    event_bus = InProcessEventBus()
    events: list[str] = []

    def make_capture(
        name: str,
    ) -> Callable[[object], Coroutine[Any, Any, None]]:
        async def capture(_event: object) -> None:
            events.append(name)

        return capture

    for name in (
        "ApprovalRequested",
        "ApprovalApproved",
        "ApprovalDenied",
        "ApprovalExpired",
    ):
        event_bus.subscribe(name, make_capture(name))  # type: ignore[arg-type]

    service = ApprovalService(
        approvals_repository,
        activities,
        audit_repository,
        event_bus=event_bus,
        clock=clock,
    )
    return ApprovalBundle(
        service=service,
        activities=activity_repository,
        audit=audit_repository,
        approvals=approvals_repository,
        permissions=permissions_repository,
        events=events,
    )


class TestApprovalExpiration:
    """Expiração de 15 min com falha no histórico (AC-022, RN-003/004)."""

    # SDD: AC-022, RN-003, RN-004
    async def test_approval_expires_after_15min(
        self, bundle: ApprovalBundle, clock: ControlledClock
    ) -> None:
        request = await bundle.service.create_request(operation="cleanup")
        assert request.status == "PENDENTE"
        assert request.expires_at == FIXED_NOW + FIFTEEN_MIN

        # Antes do prazo: nenhuma expiração.
        clock.advance(timedelta(minutes=14, seconds=59))
        assert await reconcile_expirations(bundle.service) == 0

        # No prazo exato: expira (mesma função do agendador de 30 s).
        clock.advance(timedelta(seconds=1))
        expired = await reconcile_expirations(bundle.service)
        assert expired == 1
        stored = await bundle.approvals.find_by_id(request.id)
        assert stored is not None and stored.status == "EXPIRADA"

        # RN-004: falha registrada no histórico de atividades.
        approval_activity = next(
            row.activity
            for row in bundle.activities.rows
            if row.activity.kind == APPROVAL_ACTIVITY_KIND
        )
        assert approval_activity.status == "FALHOU"
        event_types = [
            event_type
            for row in bundle.activities.rows
            for event_type, _payload in row.events
        ]
        assert "ApprovalRequested" in event_types
        assert "ApprovalExpired" in event_types
        assert "approval_expired" in [entry.action for entry in bundle.audit.entries]
        assert "ApprovalExpired" in bundle.events

    # SDD: AC-022, RN-003
    async def test_expired_approved_approval_blocks_execution(
        self, bundle: ApprovalBundle, clock: ControlledClock
    ) -> None:
        """Borda de uso: aprovação aprovada e vencida não executa mais."""
        request = await bundle.service.create_request(operation="cleanup")
        await bundle.service.approve(request.id)
        clock.advance(FIFTEEN_MIN + timedelta(seconds=1))
        with pytest.raises(ConflictError) as exc_info:
            await bundle.service.validate_use(request.id, "cleanup")
        assert exc_info.value.code == "approval_expired"

    # SDD: AC-022, RN-003
    async def test_scheduler_job_is_wired_with_30s_interval(self) -> None:
        """O APScheduler registra ``reconcile_expirations`` a cada 30 s (§2.3)."""
        service = ApprovalService(
            FakeApprovalRepository(),
            ActivityService(FakeActivityRepository()),
            FakeAuditLogRepository(),
        )
        scheduler = build_scheduler(service)
        job = scheduler.get_job(EXPIRATION_RECONCILE_JOB_ID)
        assert job is not None
        assert (
            job.trigger.interval.total_seconds()
            == EXPIRATION_RECONCILE_INTERVAL_SECONDS
        )

    # SDD: REQ-017, REQ-042 — varreduras idempotentes não podem ser
    # descartadas por atraso de gatilho (default de 1 s do APScheduler
    # pula ciclos inteiros em hosts com deriva de relógio).
    async def test_all_scheduled_jobs_tolerate_misfire(self) -> None:
        """Os três jobs usam ``misfire_grace_time=None`` (sempre executam)."""
        service = ApprovalService(
            FakeApprovalRepository(),
            ActivityService(FakeActivityRepository()),
            FakeAuditLogRepository(),
        )
        scheduler = build_scheduler(
            service,
            schedule_service=object(),  # type: ignore[arg-type]
            proposal_executor=object(),  # type: ignore[arg-type]
        )
        job_ids = [
            EXPIRATION_RECONCILE_JOB_ID,
            SCHEDULES_SWEEP_JOB_ID,
            PROPOSAL_SWEEP_JOB_ID,
        ]
        for job_id in job_ids:
            job = scheduler.get_job(job_id)
            assert job is not None, f"job {job_id} não registrado"
            assert job.misfire_grace_time is None


class TestProtectedOperationCreatesApproval:
    """Operação protegida gera solicitação antes de executar (AC-010)."""

    # SDD: AC-010, RN-002, REQ-010
    async def test_protected_operation_creates_approval(
        self, bundle: ApprovalBundle
    ) -> None:
        tool = make_tool()
        bundle.permissions.seed(tool.id, None, "PROTEGIDA")
        guard = bundle.guard_for(tool)
        action = ToolAction(tool_id=tool.id, operation="run: rm -rf /tmp/x")

        with pytest.raises(ApprovalRequiredError) as exc_info:
            await guard.authorize(action)
        assert exc_info.value.status_code == 403
        approval_id = UUID(str(exc_info.value.details["approval_request_id"]))

        stored = await bundle.approvals.find_by_id(approval_id)
        assert stored is not None
        assert stored.status == "PENDENTE"
        assert stored.operation == "run: rm -rf /tmp/x"
        assert "ApprovalRequested" in bundle.events

        # Execução bloqueada até aprovação explícita; após aprovar, a borda
        # de uso revalida e libera.
        with pytest.raises(ApprovalRequiredError):
            await guard.confirm_approval(approval_id, action)
        await bundle.service.approve(approval_id)
        await guard.confirm_approval(approval_id, action)


class TestApprovalNotReusable:
    """Aprovação vale apenas para a operação original (AC-011, RN-003)."""

    # SDD: AC-011, RN-003, RN-002
    async def test_approval_not_reusable(self, bundle: ApprovalBundle) -> None:
        request = await bundle.service.create_request(operation="delete_files")
        await bundle.service.approve(request.id)

        # Tentar aplicar a mesma autorização a outra operação → nova autorização.
        with pytest.raises(ConflictError) as exc_info:
            await bundle.service.validate_use(request.id, "send_email")
        assert exc_info.value.code == "approval_operation_mismatch"

        # Não é reutilizável para decidir novamente.
        with pytest.raises(ConflictError) as exc_info:
            await bundle.service.deny(request.id)
        assert exc_info.value.code == "approval_not_pending"

    # SDD: AC-011, RN-003
    async def test_guard_blocks_reuse_for_other_operation(
        self, bundle: ApprovalBundle
    ) -> None:
        tool = make_tool()
        bundle.permissions.seed(tool.id, None, "PROTEGIDA")
        guard = bundle.guard_for(tool)
        action = ToolAction(tool_id=tool.id, operation="op-A")
        with pytest.raises(ApprovalRequiredError) as exc_info:
            await guard.authorize(action)
        approval_id = UUID(str(exc_info.value.details["approval_request_id"]))
        await bundle.service.approve(approval_id)

        other = ToolAction(tool_id=tool.id, operation="op-B")
        with pytest.raises(ApprovalRequiredError):
            await guard.confirm_approval(approval_id, other)


class TestApprovalDecisions:
    """Aprovação e negação registram decisão no histórico (RN-002, §4.4)."""

    # SDD: RN-002, AC-010
    async def test_approve_transitions_to_aprovada_with_history(
        self, bundle: ApprovalBundle
    ) -> None:
        request = await bundle.service.create_request(operation="op")
        decided = await bundle.service.approve(request.id)
        assert decided.status == "APROVADA"
        assert decided.decided_at is not None
        assert "ApprovalApproved" in bundle.events
        activity = next(
            row.activity
            for row in bundle.activities.rows
            if row.activity.kind == APPROVAL_ACTIVITY_KIND
        )
        assert activity.status == "CONCLUIDA"

    # SDD: RN-002 (INC-02: negação como decisão do plano §4.4)
    async def test_deny_transitions_to_rejeitada(self, bundle: ApprovalBundle) -> None:
        request = await bundle.service.create_request(operation="op")
        decided: ApprovalRequest = await bundle.service.deny(
            request.id, reason="não agora"
        )
        assert decided.status == "REJEITADA"
        assert "ApprovalDenied" in bundle.events
        activity = next(
            row.activity
            for row in bundle.activities.rows
            if row.activity.kind == APPROVAL_ACTIVITY_KIND
        )
        assert activity.status == "CANCELADA"


class TestRememberDecisionOption:
    """D-3 — "lembrar este domínio" (consulta-web-agente).

    O merge é atômico (V-01): a opção entra no ``payload`` no mesmo
    UPDATE da decisão; só surte efeito em ``chat_proposal``.
    """

    async def test_approve_remember_merges_into_payload(
        self, bundle: ApprovalBundle
    ) -> None:
        request = await bundle.service.create_request(operation="chat_proposal")
        decided = await bundle.service.approve(request.id, remember=True)
        assert decided.status == "APROVADA"
        assert decided.payload["decision_options"] == {"remember": True}

    async def test_approve_without_remember_leaves_payload_untouched(
        self, bundle: ApprovalBundle
    ) -> None:
        request = await bundle.service.create_request(operation="chat_proposal")
        decided = await bundle.service.approve(request.id)
        assert "decision_options" not in decided.payload

    async def test_remember_ignored_for_other_operations(
        self, bundle: ApprovalBundle
    ) -> None:
        request = await bundle.service.create_request(operation="cleanup /tmp")
        decided = await bundle.service.approve(request.id, remember=True)
        assert "decision_options" not in decided.payload

    async def test_deny_ignores_remember(self, bundle: ApprovalBundle) -> None:
        request = await bundle.service.create_request(operation="chat_proposal")
        decided = await bundle.service.deny(request.id)
        assert "decision_options" not in decided.payload
