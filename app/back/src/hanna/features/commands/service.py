"""Serviço de comandos locais em sandbox (RNF-002, RN-008, AC-018/025).

Fluxo obrigatório do plano §2.8 — todo comando local passa por:

1. **permissão individual da ferramenta** (``PermissionGuard.authorize``);
2. **aprovação por operação válida** revalidada na borda de uso
   (``PermissionGuard.confirm_approval`` — RN-003/RN-008/AC-025);
3. **execução em sandbox Docker** com timeout e captura de saída
   (``SandboxRunner`` — AC-018);
4. **registro em ``tool_executions`` e em atividades** (plano §2.8).

O serviço é usado pelo endpoint ``POST /commands`` (API) e pelo runner de
agentes (worker) — a mesma política vale para as duas entradas.
"""

# SDD: RNF-002, RN-008, REQ-010, AC-018, AC-025
from dataclasses import dataclass
from uuid import UUID

from hanna.features.activities.repository import AuditLogRepository
from hanna.features.activities.service import ActivityService
from hanna.features.approvals.service import ApprovalService
from hanna.features.permissions.repository import (
    ToolExecutionRepository,
    ToolRepository,
)
from hanna.features.permissions.service import (
    PermissionGuard,
    ToolAction,
)
from hanna.shared.db import DatabasePool
from hanna.shared.exceptions import (
    ApprovalRequiredError,
    PermissionDeniedError,
)
from hanna.shared.logging import get_logger
from hanna.worker.sandbox import SandboxExecutionError, SandboxRunner

logger = get_logger(__name__)

#: Nome da ferramenta de comando local na allowlist (``tools``).
LOCAL_COMMAND_TOOL = "comando_local"

#: Operação registrada na solicitação de aprovação por comando local.
LOCAL_COMMAND_OPERATION = "executar_comando_local"

#: Kind da atividade registrada por execução de comando local (plano §2.8).
COMMAND_ACTIVITY_KIND = "comando_local"


@dataclass(frozen=True)
class CommandResult:
    """Resultado de uma execução de comando local (entrega da API)."""

    execution_id: UUID
    status: str  # "SUCCEEDED" | "FAILED"
    output: str | None
    error: str | None
    exit_code: int | None
    timed_out: bool


class CommandService:
    """Executa comandos locais sob permissão + aprovação + sandbox.

    Attributes:
        pool: Pool de banco (registro transacional quando necessário).
        tools: Repositório da allowlist de ferramentas.
        executions: Registro de utilização (``tool_executions``).
        guard: Guarda de permissões (ponto único de autorização — RN-001).
        approvals: Serviço de aprovações (criação da solicitação quando
            ainda não existe — RN-008).
        activities: Registro de atividades/histórico (plano §2.8).
        audit: Auditoria de eventos (RNF-005).
        sandbox: Executor Docker isolado por execução (AC-018).
    """

    def __init__(
        self,
        pool: DatabasePool,
        tools: ToolRepository,
        executions: ToolExecutionRepository,
        guard: PermissionGuard,
        approvals: ApprovalService,
        activities: ActivityService,
        audit: AuditLogRepository,
        sandbox: SandboxRunner,
    ) -> None:
        self._pool = pool
        self._tools = tools
        self._executions = executions
        self._guard = guard
        self._approvals = approvals
        self._activities = activities
        self._audit = audit
        self._sandbox = sandbox

    async def execute(
        self,
        *,
        command: str,
        tool_id: UUID | None = None,
        agent_id: UUID | None = None,
        approval_request_id: UUID | None = None,
    ) -> CommandResult:
        """Executa um comando local seguindo o fluxo do plano §2.8.

        Args:
            command: Comando shell a executar no sandbox.
            tool_id: Ferramenta alvo (default: ``LOCAL_COMMAND_TOOL``).
            agent_id: Agente solicitante, quando a origem é um agente.
            approval_request_id: Solicitação de aprovação a revalidar na
                borda de uso (RN-003). Ausente → a guarda classifica a ação
                e, se protegida, cria a solicitação (403 + id).

        Raises:
            PermissionDeniedError (403): fora da allowlist/sem permissão.
            ApprovalRequiredError (403): ação protegida sem aprovação
                válida (a solicitação foi criada ou precisa de revalidação).
            SandboxExecutionError: falha de infraestrutura do sandbox.
        """
        tool_uuid = tool_id or await self._resolve_command_tool()
        action = ToolAction(
            tool_id=tool_uuid,
            operation=LOCAL_COMMAND_OPERATION,
            agent_id=agent_id,
            payload={"command": command},
        )

        # 1) Permissão individual + classificação (RN-001/RN-008).
        await self._guard.authorize(action)
        # 2) Aprovação por operação válida (RN-008/plano §2.8): todo comando
        # local exige aprovação; sem uma solicitação, criamos uma agora e a
        # execução fica bloqueada até decisão (403 + id da solicitação).
        if approval_request_id is None:
            request = await self._approvals.create_request(
                operation=LOCAL_COMMAND_OPERATION,
                payload={"command": command, "tool_id": str(tool_uuid)},
            )
            msg = "protected operation requires approval"
            raise ApprovalRequiredError(
                msg,
                approval_request_id=str(request.id),
                tool_id=str(tool_uuid),
            )
        # Revalidação da aprovação na borda de uso (RN-003/AC-025).
        await self._guard.confirm_approval(approval_request_id, action)

        # 3) Execução em sandbox com timeout e captura (AC-018).
        activity = await self._activities.start(
            COMMAND_ACTIVITY_KIND,
            summary=f"Comando local: {command}",
            payload={"command": command, "tool_id": str(tool_uuid)},
            event_type="CommandStarted",
        )
        try:
            result = await self._sandbox.run(command)
        except SandboxExecutionError as exc:
            await self._activities.fail(
                activity.activity.id, summary=f"Falha de sandbox: {exc}"
            )
            raise

        # 4) Registro em tool_executions + atividade (plano §2.8 regra 4).
        execution = await self._executions.record(
            tool_id=tool_uuid,
            status="SUCCEEDED" if result.exit_code == 0 else "FAILED",
            output=result.stdout or None,
            error=result.stderr or None,
        )
        if result.exit_code == 0:
            await self._activities.complete(
                activity.activity.id,
                summary=f"Comando concluído (exit {result.exit_code})",
            )
        else:
            await self._activities.fail(
                activity.activity.id,
                summary=f"Comando falhou (exit {result.exit_code})",
            )
        await self._audit.record(
            actor="system",
            action="local_command_executed",
            target=str(execution.id),
            payload={
                "command": command,
                "exit_code": result.exit_code,
                "timed_out": result.timed_out,
                "agent_id": str(agent_id) if agent_id else None,
            },
        )
        logger.info(
            "local_command_executed",
            execution_id=str(execution.id),
            exit_code=result.exit_code,
            timed_out=result.timed_out,
        )
        return CommandResult(
            execution_id=execution.id,
            status=execution.status,
            output=execution.output,
            error=execution.error,
            exit_code=result.exit_code,
            timed_out=result.timed_out,
        )

    async def _resolve_command_tool(self) -> UUID:
        """Retorna o id da ferramenta ``comando_local`` na allowlist."""
        tools, _ = await self._tools.list_page(limit=200, offset=0)
        for tool in tools:
            if tool.name == LOCAL_COMMAND_TOOL:
                return tool.id
        msg = f"tool '{LOCAL_COMMAND_TOOL}' not in allowlist"
        raise PermissionDeniedError(msg, code="tool_not_in_allowlist")
