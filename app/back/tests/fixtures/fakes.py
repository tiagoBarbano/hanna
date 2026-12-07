"""Fakes em memória para testes unitários de serviços.

Os testes de integração usam o banco real via testcontainers; estes fakes
isolam a lógica dos serviços (padrão ``python-pytest.md`` §4).
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from hanna.features.activities.repository import Activity, ActivityEvent
from hanna.features.approvals.repository import ApprovalRequest
from hanna.features.auth.repository import User, UserSession
from hanna.features.permissions.repository import (
    Tool,
    ToolExecution,
    ToolPermission,
)


class ControlledClock:
    """Relógio controlável para testes de expiração (AC-022 pattern)."""

    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now

    def advance(self, delta: timedelta) -> None:
        self.now += delta


@dataclass
class FakeSessionRow:
    """Linha de sessão mutável controlada pelos testes."""

    id: UUID
    user_id: UUID
    token_hash: str
    created_at: datetime
    expires_at: datetime
    revoked_at: datetime | None = None


class FakeUserRepository:
    """Repositório de usuários em memória."""

    def __init__(self, user: User | None = None) -> None:
        self._user = user

    async def find_single_user(self) -> User | None:
        return self._user

    async def find_by_id(self, user_id: UUID) -> User | None:
        if self._user is not None and self._user.id == user_id:
            return self._user
        return None


@dataclass
class FakeSessionRepository:
    """Repositório de sessões em memória com controle de expiração/revogação."""

    rows: list[FakeSessionRow] = field(default_factory=list)

    async def create(
        self, user_id: UUID, token_hash: str, expires_at: datetime
    ) -> UserSession:
        row = FakeSessionRow(
            id=uuid4(),
            user_id=user_id,
            token_hash=token_hash,
            created_at=datetime.now(UTC),
            expires_at=expires_at,
        )
        self.rows.append(row)
        return UserSession(
            id=row.id,
            user_id=row.user_id,
            token_hash=row.token_hash,
            created_at=row.created_at,
            expires_at=row.expires_at,
            revoked_at=row.revoked_at,
        )

    async def find_active_by_token_hash(
        self, token_hash: str, now: datetime
    ) -> UserSession | None:
        for row in self.rows:
            if (
                row.token_hash == token_hash
                and row.revoked_at is None
                and row.expires_at > now
            ):
                return UserSession(
                    id=row.id,
                    user_id=row.user_id,
                    token_hash=row.token_hash,
                    created_at=row.created_at,
                    expires_at=row.expires_at,
                    revoked_at=row.revoked_at,
                )
        return None

    async def revoke(self, session_id: UUID, now: datetime) -> bool:
        for row in self.rows:
            if row.id == session_id and row.revoked_at is None:
                row.revoked_at = now
                return True
        return False


@dataclass
class FakeToolRow:
    """Linha de ferramenta mutável."""

    tool: Tool
    enabled: bool = True


@dataclass
class FakeActivityRow:
    """Linha de atividade mutável com histórico de eventos."""

    activity: Activity
    events: list[tuple[str, dict[str, Any]]] = field(default_factory=list)


@dataclass
class FakeApprovalRow:
    """Linha de aprovação mutável."""

    request: ApprovalRequest


class FakeToolRepository:
    """Repositório de ferramentas em memória."""

    def __init__(self, tools: list[Tool]) -> None:
        self._tools = {tool.id: tool for tool in tools}

    async def find_by_id(self, tool_id: UUID) -> Tool | None:
        return self._tools.get(tool_id)

    async def list_page(
        self, *, limit: int = 50, offset: int = 0
    ) -> tuple[list[Tool], int]:
        items = list(self._tools.values())
        return items[offset : offset + limit], len(items)


class FakeToolPermissionRepository:
    """Repositório de permissões em memória (grant por tool+agent)."""

    def __init__(self) -> None:
        self._grants: dict[tuple[UUID, UUID | None], ToolPermission] = {}

    def seed(self, tool_id: UUID, agent_id: UUID | None, permission: str) -> None:
        self._grants[(tool_id, agent_id)] = ToolPermission(
            id=uuid4(),
            tool_id=tool_id,
            agent_id=agent_id,
            permission=permission,
            created_at=datetime.now(UTC),
        )

    async def find(self, tool_id: UUID, agent_id: UUID | None) -> ToolPermission | None:
        return self._grants.get((tool_id, agent_id))

    async def list_for_tool(self, tool_id: UUID) -> list[ToolPermission]:
        return [
            grant for (tid, _agent), grant in self._grants.items() if tid == tool_id
        ]

    async def upsert(
        self, tool_id: UUID, agent_id: UUID | None, permission: str
    ) -> ToolPermission:
        grant = ToolPermission(
            id=uuid4(),
            tool_id=tool_id,
            agent_id=agent_id,
            permission=permission,
            created_at=datetime.now(UTC),
        )
        self._grants[(tool_id, agent_id)] = grant
        return grant

    async def revoke(self, tool_id: UUID, agent_id: UUID | None) -> int:
        key = (tool_id, agent_id)
        if key in self._grants:
            del self._grants[key]
            return 1
        return 0


class FakeToolExecutionRepository:
    """Repositório de utilização de ferramentas em memória."""

    def __init__(self) -> None:
        self.executions: list[ToolExecution] = []

    async def record(
        self,
        *,
        tool_id: UUID,
        status: str,
        agent_run_id: UUID | None = None,
        output: str | None = None,
        error: str | None = None,
        started_at: datetime | None = None,
        finished_at: datetime | None = None,
        conn: object = None,
    ) -> ToolExecution:
        execution = ToolExecution(
            id=uuid4(),
            tool_id=tool_id,
            agent_run_id=agent_run_id,
            status=status,
            output=output,
            error=error,
            started_at=started_at or datetime.now(UTC),
            finished_at=finished_at,
        )
        self.executions.append(execution)
        return execution


class FakeApprovalRepository:
    """Repositório de aprovações em memória com transições atômicas."""

    def __init__(self) -> None:
        self.rows: list[ApprovalRequest] = []

    async def create(
        self,
        *,
        operation: str,
        payload: dict[str, Any] | None,
        expires_at: datetime,
    ) -> ApprovalRequest:
        request = ApprovalRequest(
            id=uuid4(),
            operation=operation,
            payload=payload or {},
            status="PENDENTE",
            created_at=datetime.now(UTC),
            expires_at=expires_at,
            decided_at=None,
        )
        self.rows.append(request)
        return request

    async def find_by_id(self, request_id: UUID) -> ApprovalRequest | None:
        for request in self.rows:
            if request.id == request_id:
                return request
        return None

    async def list_page(
        self,
        *,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[ApprovalRequest], int]:
        items = [r for r in self.rows if status is None or r.status == status]
        return items[offset : offset + limit], len(items)

    async def decide(
        self, request_id: UUID, new_status: str, *, now: datetime
    ) -> ApprovalRequest | None:
        for index, request in enumerate(self.rows):
            if (
                request.id == request_id
                and request.status == "PENDENTE"
                and request.expires_at > now
            ):
                updated = ApprovalRequest(
                    id=request.id,
                    operation=request.operation,
                    payload=request.payload,
                    status=new_status,
                    created_at=request.created_at,
                    expires_at=request.expires_at,
                    decided_at=now,
                )
                self.rows[index] = updated
                return updated
        return None

    async def expire_pending(self, *, now: datetime) -> list[ApprovalRequest]:
        expired: list[ApprovalRequest] = []
        for index, request in enumerate(self.rows):
            if request.status == "PENDENTE" and request.expires_at <= now:
                updated = ApprovalRequest(
                    id=request.id,
                    operation=request.operation,
                    payload=request.payload,
                    status="EXPIRADA",
                    created_at=request.created_at,
                    expires_at=request.expires_at,
                    decided_at=None,
                )
                self.rows[index] = updated
                expired.append(updated)
        return expired


@dataclass
class FakeAuditEntry:
    """Entrada de auditoria capturada pelos testes."""

    actor: str
    action: str
    target: str | None
    payload: dict[str, Any]


class FakeAuditLogRepository:
    """Repositório de auditoria em memória."""

    def __init__(self) -> None:
        self.entries: list[FakeAuditEntry] = []

    async def record(
        self,
        *,
        actor: str = "system",
        action: str,
        target: str | None = None,
        payload: dict[str, Any] | None = None,
        conn: object = None,
    ) -> None:
        self.entries.append(
            FakeAuditEntry(
                actor=actor, action=action, target=target, payload=payload or {}
            )
        )


class FakeActivityRepository:
    """Repositório de atividades em memória com histórico de eventos."""

    def __init__(self) -> None:
        self.rows: list[FakeActivityRow] = []

    async def create(
        self,
        kind: str,
        *,
        summary: str = "",
        payload: dict[str, Any] | None = None,
        status: str = "EM_ANDAMENTO",
    ) -> Activity:
        row = FakeActivityRow(
            activity=Activity(
                id=uuid4(),
                kind=kind,
                status=status,
                summary=summary,
                payload=payload or {},
                created_at=datetime.now(UTC),
                updated_at=None,
            )
        )
        self.rows.append(row)
        return row.activity

    async def add_event(
        self,
        activity_id: UUID,
        event_type: str,
        *,
        payload: dict[str, Any] | None = None,
        conn: object = None,
    ) -> ActivityEvent:
        for row in self.rows:
            if row.activity.id == activity_id:
                event_payload = payload or {}
                row.events.append((event_type, event_payload))
                return ActivityEvent(
                    id=uuid4(),
                    activity_id=activity_id,
                    event_type=event_type,
                    payload=event_payload,
                    created_at=datetime.now(UTC),
                )
        raise KeyError(activity_id)

    async def set_status(
        self,
        activity_id: UUID,
        status: str,
        *,
        summary: str | None = None,
        now: datetime | None = None,
        conn: object = None,
    ) -> bool:
        for row in self.rows:
            if row.activity.id == activity_id:
                object.__setattr__(row.activity, "status", status)
                if summary is not None:
                    object.__setattr__(row.activity, "summary", summary)
                object.__setattr__(row.activity, "updated_at", now or datetime.now(UTC))
                return True
        return False

    async def find_by_payload_key(
        self, kind: str, key: str, value: str
    ) -> Activity | None:
        for row in reversed(self.rows):
            if row.activity.kind == kind and row.activity.payload.get(key) == value:
                return row.activity
        return None

    async def list_page(
        self, *, limit: int = 50, offset: int = 0
    ) -> tuple[list[Activity], int]:
        items = [row.activity for row in self.rows]
        return items[offset : offset + limit], len(items)
