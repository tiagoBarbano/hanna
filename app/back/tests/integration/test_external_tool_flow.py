"""Fluxo de ferramentas externas no chat (plano §7 passo 5).

End-to-end da proposta ``ferramenta_externa`` contra um **servidor MCP
externo real** (SDK oficial, in-process via ``httpx2.ASGITransport``):

- detecção classifica via ``PermissionGuard`` (RN-027): LIVRE/CONDICIONADA
  enfileiram o job ``external_tool_call`` (``max_attempts=1`` — V-02);
  PROTEGIDA gera cartão de aprovação; negado é descartado com auditoria;
- proposta aprovada → varredura do executor enfileira o job → o runner
  revalida allowlist/grant/habilitação no instante da execução (V-06) e
  chama o conector; o resultado vira mensagem do assistente + atividade +
  auditoria ``mcp_tool_called`` (REQ-067/AC-080);
- revogação ou desabilitação entre aprovação e execução bloqueiam a
  chamada (REQ-070/AC-083);
- falha de conector (inatingível/timeout) é registrada e o job morre sem
  retry — o chat segue funcionando (AC-082/REQ-069);
- credencial nunca vaza em mensagens/auditoria (RNF-015/AC-081);
- erro remoto da ferramenta é resultado de negócio: registra e conclui o
  job (sem propagação).

O session manager do servidor mock vive numa tarefa dedicada (mesma
afinidade de cancel scope exigida pelo ``lifespan_app`` — V-03).

# SDD: REQ-067, REQ-069, REQ-070, RN-027, AC-080, AC-081, AC-082, AC-083
"""

import asyncio
import contextlib
import ipaddress
import json
from collections.abc import AsyncIterator, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import httpx
import httpx2
import pytest
import pytest_asyncio
from cryptography.fernet import Fernet
from fastapi import FastAPI
from mcp.server.mcpserver import MCPServer
from mcp_types import ToolAnnotations

from hanna.config.settings import Settings
from hanna.features.activities.repository import ActivityRepository, AuditLogRepository
from hanna.features.activities.service import ActivityService
from hanna.features.approvals.repository import ApprovalRequestRepository
from hanna.features.approvals.service import ApprovalService
from hanna.features.chat.proposal_executor import (
    PROPOSAL_EXEC_ACTIVITY_KIND,
    ProposalExecutor,
)
from hanna.features.chat.proposals import (
    CHAT_PROPOSAL_OPERATION,
    CHAT_PROPOSAL_TTL,
    PROPOSAL_ACTIVITY_KIND,
    ProposalDetector,
)
from hanna.features.conversations.repository import (
    ConversationRepository,
    MessageRepository,
)
from hanna.features.conversations.service import ConversationService
from hanna.features.external_sites.repository import ExternalSiteRepository
from hanna.features.external_sites.service import ExternalSiteService
from hanna.features.jobs.repository import JobRepository
from hanna.features.jobs.service import JobService
from hanna.features.mcp.connector import McpConnectorError
from hanna.features.mcp.repository import McpServerRepository
from hanna.features.mcp.runner import (
    EXTERNAL_TOOL_ACTIVITY_KIND,
    EXTERNAL_TOOL_CALL_JOB,
    ExternalToolRunner,
)
from hanna.features.mcp.service import McpConnectorService
from hanna.features.mcp.vault import McpVault
from hanna.features.permissions.repository import (
    ToolPermissionRepository,
    ToolRepository,
)
from hanna.features.permissions.service import PermissionGuard
from hanna.features.schedules.repository import (
    ScheduleRepository,
    ScheduleRunRepository,
)
from hanna.features.schedules.service import ScheduleService
from hanna.features.tasks.repository import TaskRepository
from hanna.features.tasks.service import TaskService
from hanna.inference.client import InferenceError, StreamChunk
from hanna.main import create_app
from hanna.shared.db import DatabasePool
from hanna.shared.security import hash_password
from tests.conftest import TEST_PASSWORD, lifespan_app
from tests.fixtures.fakes import FakeHostResolver

pytestmark = pytest.mark.integration

#: URL do servidor mock (in-process via ASGITransport); o ``Host``
#: resultante casa com a proteção DNS-rebinding padrão do SDK.
MOCK_URL = "http://localhost:9999/mcp"

#: Endpoint inatingível (conexão recusada) para o teste de indisponibilidade.
UNREACHABLE_URL = "http://localhost:1/mcp"

#: Credencial usada nos testes (jamais deve aparecer em mensagens/auditoria).
CREDENTIAL = "flow-secret-42"

#: Chave de vault fixa por módulo (detector/runner compostos nos testes
#: precisam descriptografar a credencial criada pela API).
VAULT_KEY = Fernet.generate_key().decode("utf-8")

PUBLIC_IP = ipaddress.ip_address("93.184.216.34")


class _FakeInference:
    """InferenceClient fake: respostas determinísticas por chamada."""

    def __init__(self, response: str | Sequence[str]) -> None:
        self._responses = (
            [response] if isinstance(response, str) else list(response)
        )
        self.prompts: list[list[dict[str, str]]] = []
        self.kwargs: list[dict[str, Any]] = []

    async def stream(
        self, messages: list[dict[str, str]], **kwargs: Any  # noqa: ANN401
    ) -> AsyncIterator[Any]:
        self.prompts.append(messages)
        self.kwargs.append(kwargs)
        # Última resposta repetida quando o fake é chamado mais vezes
        # (ex.: reparo com escolha restrita após nome fora do catálogo).
        index = min(len(self.prompts) - 1, len(self._responses) - 1)
        yield StreamChunk(text=self._responses[index])


class _StructuredRejectInference:
    """Rejeita ``response_format`` json_schema (servidor antigo simulado).

    Usado para validar o fallback da detecção estruturada: a primeira
    chamada com schema levanta ``InferenceError`` e o detector repete o
    turno sem schema.
    """

    def __init__(self, response: str) -> None:
        self._response = response
        self.prompts: list[list[dict[str, str]]] = []
        self.structured_calls = 0

    async def stream(
        self, messages: list[dict[str, str]], **kwargs: Any  # noqa: ANN401
    ) -> AsyncIterator[Any]:
        self.prompts.append(messages)
        if kwargs.get("response_format"):
            self.structured_calls += 1
            raise InferenceError("HTTP 400: response_format não suportado")
        yield StreamChunk(text=self._response)


class _TimeoutTransport(httpx2.AsyncBaseTransport):
    """Transporte que simula timeout de leitura (servidor lento)."""

    async def handle_async_request(
        self, request: httpx2.Request
    ) -> httpx2.Response:
        raise httpx2.ReadTimeout("tempo esgotado (simulado)", request=request)


@pytest_asyncio.fixture
async def external_mcp_app() -> AsyncIterator[FastAPI]:
    """Servidor MCP externo real (SDK oficial) rodando in-process."""
    server = MCPServer("Mock Fluxo Externo")

    @server.tool(
        name="get_weather",
        description="Consulta o clima de uma cidade",
        annotations=ToolAnnotations(read_only_hint=True),
    )
    async def get_weather(city: str) -> str:
        return f"Clima em {city}: ensolarado"

    @server.tool(
        name="create_issue",
        description="Abre uma issue no repositório",
        annotations=ToolAnnotations(destructive_hint=True),
    )
    async def create_issue(title: str) -> str:
        return f"Issue criada: {title}"

    @server.tool(name="fail_tool", description="Ferramenta que falha de propósito")
    async def fail_tool() -> str:
        raise RuntimeError("falha simulada na ferramenta")

    app = server.streamable_http_app()

    async def _run_session_manager() -> None:
        async with server.session_manager.run():
            await asyncio.Event().wait()

    task = asyncio.create_task(_run_session_manager())
    try:
        yield app
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


@pytest_asyncio.fixture
async def connector_app(
    settings: Settings, external_mcp_app: FastAPI
) -> AsyncIterator[FastAPI]:
    """App HANNA com chave de vault e conectores apontando ao mock."""
    app_settings = settings.model_copy(update={"mcp_credential_key": VAULT_KEY})
    transport = httpx2.ASGITransport(app=external_mcp_app)
    async with lifespan_app(create_app(app_settings)) as app:
        app.state.mcp_connector_service._transport = transport
        yield app


@pytest_asyncio.fixture
async def authed_client(connector_app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    """Cliente HTTP com sessão do dono (caminhos protegidos — default-deny)."""
    transport = httpx.ASGITransport(app=connector_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        login = await client.post(
            "/api/v1/auth/login", json={"password": TEST_PASSWORD}
        )
        assert login.status_code == 200
        yield client


async def _user_id(pool: DatabasePool) -> UUID:
    async with pool.connection() as conn:
        user_id = await conn.fetchval("SELECT id FROM users LIMIT 1")
        if user_id is None:
            user_id = await conn.fetchval(
                "INSERT INTO users (username, password_hash)"
                " VALUES ('seed-ext-tool-flow', $1) RETURNING id",
                hash_password(TEST_PASSWORD),
            )
    return UUID(str(user_id))


async def _create_conversation_with_turn(
    pool: DatabasePool,
) -> tuple[UUID, UUID]:
    """Cria conversa + turno (mensagem do usuário + resposta da assistente)."""
    conversations = ConversationRepository(pool)
    user_id = await _user_id(pool)
    conversation = await conversations.create(
        user_id=user_id, title="Teste ferramentas externas"
    )
    messages = MessageRepository(pool)
    async with pool.transaction() as conn:
        await messages.create(
            conn,
            conversation_id=conversation.id,
            role="user",
            content="Pode usar a ferramenta externa para isso?",
        )
        assistant_message = await messages.create(
            conn,
            conversation_id=conversation.id,
            role="assistant",
            content="Claro — posso chamar a ferramenta externa.",
        )
    return conversation.id, assistant_message.id


def _proposal_response(tool_name: str, tool_params: dict[str, Any]) -> str:
    """Saída fake do modelo com uma proposta ``ferramenta_externa``."""
    return json.dumps(
        {
            "proposals": [
                {
                    "action_type": "ferramenta_externa",
                    "params": {"name": tool_name, "params": tool_params},
                    "justification": "Usuário pediu para usar a ferramenta.",
                }
            ]
        }
    )


async def _seed_imported(
    client: httpx.AsyncClient, name: str, *, credential: str | None = None
) -> dict[str, dict[str, Any]]:
    """Cadastra + importa o servidor mock; retorna ``{external_name: item}``."""
    response = await client.post(
        "/api/v1/mcp/servers",
        json={"name": name, "url": MOCK_URL, "credential": credential},
    )
    assert response.status_code == 201, response.text
    server_id = response.json()["id"]
    imported = await client.post(f"/api/v1/mcp/servers/{server_id}/import")
    assert imported.status_code == 200, imported.text
    return {
        item["external_name"]: item for item in imported.json()["imported"]
    }


async def _set_permission(
    client: httpx.AsyncClient, tool_id: str, permission: str
) -> None:
    """Ajusta o grant pelo endpoint vigente (V-09)."""
    response = await client.patch(
        f"/api/v1/tools/{tool_id}/permission", json={"permission": permission}
    )
    assert response.status_code == 200, response.text


def _detector(
    pool: DatabasePool, response: str | Sequence[str] | _StructuredRejectInference
) -> tuple[ProposalDetector, Any]:
    """Detector com guarda de permissões e jobs (composição do worker).

    ``response`` aceita str/sequência (``_FakeInference`` determinístico)
    ou uma instância de inference já construída (ex.: servidor antigo que
    rejeita ``response_format`` json_schema).
    """
    activity_service = ActivityService(ActivityRepository(pool))
    audit = AuditLogRepository(pool)
    approvals = ApprovalService(
        ApprovalRequestRepository(pool),
        activity_service,
        audit,
        ttl=CHAT_PROPOSAL_TTL,
    )
    tools = ToolRepository(pool)
    permissions = ToolPermissionRepository(pool)
    guard = PermissionGuard(
        tools, permissions, activity_service, audit, approvals
    )
    inference = (
        response
        if not isinstance(response, (str, list, tuple))
        else _FakeInference(response)
    )
    detector = ProposalDetector(
        messages=MessageRepository(pool),
        conversations=ConversationService(
            pool,
            ConversationRepository(pool),
            MessageRepository(pool),
            None,  # type: ignore[arg-type] — job_service não usado na detecção
            None,  # type: ignore[arg-type] — memória não usada na detecção
        ),
        inference=inference,  # type: ignore[arg-type]
        proposal_approvals=approvals,
        activities=activity_service,
        audit=audit,
        jobs=JobService(pool, JobRepository(pool), audit, retry_base_seconds=0.0),
        tools=tools,
        permission_guard=guard,
    )
    return detector, inference


def _runner(
    pool: DatabasePool, *, transport: httpx2.AsyncBaseTransport | None
) -> ExternalToolRunner:
    """Runner ``external_tool_call`` (composição do worker, seam de transporte)."""
    activity_service = ActivityService(ActivityRepository(pool))
    audit = AuditLogRepository(pool)
    tools = ToolRepository(pool)
    permissions = ToolPermissionRepository(pool)
    servers = McpServerRepository(pool)
    connectors = McpConnectorService(
        pool,
        servers,
        tools,
        permissions,
        McpVault(VAULT_KEY),
        audit,
        transport=transport,
    )
    return ExternalToolRunner(
        conversations=ConversationService(
            pool,
            ConversationRepository(pool),
            MessageRepository(pool),
            None,  # type: ignore[arg-type] — job_service não usado pelo runner
            None,  # type: ignore[arg-type] — memória não usada pelo runner
        ),
        activities=activity_service,
        audit=audit,
        tools=tools,
        permissions=permissions,
        servers=servers,
        connectors=connectors,
    )


def _executor(pool: DatabasePool) -> ProposalExecutor:
    """Executor de propostas (mesma composição dos testes de propostas)."""
    activity_service = ActivityService(ActivityRepository(pool))
    audit = AuditLogRepository(pool)
    jobs = JobService(pool, JobRepository(pool), audit, retry_base_seconds=0.0)
    return ProposalExecutor(
        pool=pool,
        approvals=ApprovalRequestRepository(pool),
        approval_service=ApprovalService(
            ApprovalRequestRepository(pool), activity_service, audit
        ),
        activities=activity_service,
        audit=audit,
        conversations=ConversationService(
            pool,
            ConversationRepository(pool),
            MessageRepository(pool),
            jobs,
            None,  # type: ignore[arg-type] — memória não usada na execução
        ),
        schedules=ScheduleService(
            pool, ScheduleRepository(pool), ScheduleRunRepository(pool), jobs, audit
        ),
        tasks=TaskService(pool, TaskRepository(pool), jobs),
        sites=ExternalSiteService(
            pool,
            ExternalSiteRepository(pool),
            host_resolver=FakeHostResolver(default=[PUBLIC_IP]),
        ),
        jobs=jobs,
    )


async def _external_job(
    pool: DatabasePool, conversation_id: UUID
) -> dict[str, Any] | None:
    """Job ``external_tool_call`` da conversa (``None`` se não enfileirado)."""
    async with pool.connection() as conn:
        row = await conn.fetchrow(
            "SELECT payload, max_attempts, status FROM jobs "
            "WHERE kind = $1 AND payload->>'conversation_id' = $2",
            EXTERNAL_TOOL_CALL_JOB,
            str(conversation_id),
        )
    if row is None:
        return None
    return {"payload": row["payload"], "max_attempts": row["max_attempts"]}


async def _pending_request_id(
    pool: DatabasePool, conversation_id: UUID
) -> UUID:
    """Solicitação ``chat_proposal`` PENDENTE da conversa."""
    async with pool.connection() as conn:
        row = await conn.fetchrow(
            "SELECT id FROM approval_requests WHERE operation = $1 "
            "AND payload->>'conversation_id' = $2 AND status = 'PENDENTE'",
            CHAT_PROPOSAL_OPERATION,
            str(conversation_id),
        )
    assert row is not None
    return UUID(str(row["id"]))


async def _approve_request(pool: DatabasePool, request_id: UUID) -> None:
    """Aprova a solicitação diretamente no banco (decisão humana simulada)."""
    async with pool.connection() as conn:
        await conn.execute(
            "UPDATE approval_requests SET status = 'APROVADA' WHERE id = $1",
            request_id,
        )


async def _assistant_messages(
    pool: DatabasePool, conversation_id: UUID, like: str
) -> list[str]:
    async with pool.connection() as conn:
        rows = await conn.fetch(
            "SELECT content FROM messages WHERE conversation_id = $1 "
            "AND role = 'assistant' AND content ILIKE $2",
            conversation_id,
            like,
        )
    return [str(row["content"]) for row in rows]


async def _activity(
    pool: DatabasePool, kind: str, conversation_id: UUID
) -> dict[str, Any] | None:
    async with pool.connection() as conn:
        row = await conn.fetchrow(
            "SELECT status, payload FROM activities WHERE kind = $1 "
            "AND payload->>'conversation_id' = $2",
            kind,
            str(conversation_id),
        )
    if row is None:
        return None
    return {"status": row["status"], "payload": row["payload"]}


async def _audit_rows(
    pool: DatabasePool, action: str
) -> list[dict[str, Any]]:
    async with pool.connection() as conn:
        rows = await conn.fetch(
            "SELECT payload FROM audit_logs WHERE action = $1", action
        )
    return [dict(row) for row in rows]


async def _cleanup(pool: DatabasePool) -> None:
    async with pool.connection() as conn:
        await conn.execute("DELETE FROM jobs WHERE kind = $1", EXTERNAL_TOOL_CALL_JOB)
        await conn.execute(
            "DELETE FROM activities WHERE kind IN ($1, $2)",
            EXTERNAL_TOOL_ACTIVITY_KIND,
            PROPOSAL_ACTIVITY_KIND,
        )
        await conn.execute(
            "DELETE FROM activities WHERE kind = 'autonomia_condicionada' "
            "AND payload->>'operation' = $1",
            CHAT_PROPOSAL_OPERATION,
        )
        await conn.execute(
            "DELETE FROM activities WHERE kind = 'aprovacao' "
            "AND payload->>'approval_request_id' IN ("
            "SELECT id::text FROM approval_requests WHERE operation = $1)",
            CHAT_PROPOSAL_OPERATION,
        )
        await conn.execute(
            "DELETE FROM approval_requests WHERE operation = $1",
            CHAT_PROPOSAL_OPERATION,
        )
        await conn.execute("DELETE FROM audit_logs WHERE action = 'mcp_tool_called'")
        await conn.execute(
            "DELETE FROM audit_logs WHERE action = 'tool_action_denied' "
            "AND payload->>'operation' = $1",
            CHAT_PROPOSAL_OPERATION,
        )
        await conn.execute(
            "DELETE FROM conversations WHERE title LIKE 'Teste ferramentas externas%'"
        )
        await conn.execute("DELETE FROM mcp_servers WHERE name LIKE 'Flow %'")


@pytest.fixture(autouse=True)
async def _clean_flow(pool: DatabasePool) -> AsyncIterator[None]:
    """Isolamento entre suítes: limpa artefatos do fluxo ao final."""
    yield
    await _cleanup(pool)


class TestExternalToolDetection:
    """Detecção classifica a proposta via ``PermissionGuard`` (decisão 6)."""

    # SDD: AC-080 — LIVRE executa imediato (job) sem cartão de aprovação
    async def test_free_tool_enqueues_job_without_card(
        self, pool: DatabasePool, authed_client: httpx.AsyncClient
    ) -> None:
        conversation_id, assistant_message_id = await _create_conversation_with_turn(
            pool
        )
        items = await _seed_imported(authed_client, "Flow Livre")
        await _set_permission(authed_client, items["get_weather"]["tool_id"], "LIVRE")
        detector, inference = _detector(
            pool,
            _proposal_response(
                "flow-livre__get_weather", {"city": "Recife"}
            ),
        )
        await detector.run(
            {
                "conversation_id": str(conversation_id),
                "assistant_message_id": str(assistant_message_id),
            }
        )

        # O prompt lista as ferramentas externas disponíveis (plano §5.2).
        assert len(inference.prompts) == 1
        assert "flow-livre__get_weather" in inference.prompts[0][0]["content"]

        async with pool.connection() as conn:
            cards = await conn.fetchval(
                "SELECT count(*) FROM approval_requests WHERE operation = $1",
                CHAT_PROPOSAL_OPERATION,
            )
        assert cards == 0  # nenhum cartão para ação livre
        job = await _external_job(pool, conversation_id)
        assert job is not None
        assert job["payload"]["tool_name"] == "flow-livre__get_weather"
        assert job["payload"]["tool_params"] == {"city": "Recife"}
        # V-02: sem reexecução automática.
        assert job["max_attempts"] == 1

    # SDD: RN-027/AC-080 — CONDICIONADA executa com registro de atividade
    async def test_conditional_tool_enqueues_job_and_records_activity(
        self, pool: DatabasePool, authed_client: httpx.AsyncClient
    ) -> None:
        conversation_id, assistant_message_id = await _create_conversation_with_turn(
            pool
        )
        await _seed_imported(authed_client, "Flow Cond")
        detector, _ = _detector(
            pool,
            _proposal_response(
                "flow-cond__get_weather", {"city": "Recife"}
            ),
        )
        await detector.run(
            {
                "conversation_id": str(conversation_id),
                "assistant_message_id": str(assistant_message_id),
            }
        )

        job = await _external_job(pool, conversation_id)
        assert job is not None
        async with pool.connection() as conn:
            conditional = await conn.fetchval(
                "SELECT count(*) FROM activities "
                "WHERE kind = 'autonomia_condicionada' "
                "AND payload->>'operation' = $1",
                CHAT_PROPOSAL_OPERATION,
            )
        assert conditional >= 1  # registro RN-001/AC-024 dentro da guarda

    # SDD: AC-080 — PROTEGIDA gera cartão de aprovação (sem job ainda)
    async def test_protected_tool_creates_approval_card(
        self, pool: DatabasePool, authed_client: httpx.AsyncClient
    ) -> None:
        conversation_id, assistant_message_id = await _create_conversation_with_turn(
            pool
        )
        await _seed_imported(authed_client, "Flow Prot")
        detector, _ = _detector(
            pool,
            _proposal_response("flow-prot__create_issue", {"title": "Bug de teste"}),
        )
        await detector.run(
            {
                "conversation_id": str(conversation_id),
                "assistant_message_id": str(assistant_message_id),
            }
        )

        async with pool.connection() as conn:
            row = await conn.fetchrow(
                "SELECT status, payload FROM approval_requests "
                "WHERE operation = $1 AND payload->>'conversation_id' = $2",
                CHAT_PROPOSAL_OPERATION,
                str(conversation_id),
            )
        assert row is not None
        assert row["status"] == "PENDENTE"
        assert row["payload"]["action_type"] == "ferramenta_externa"
        # Cartão na conversa (entregue pelo tailer SSE) com o id da aprovação.
        activity = await _activity(pool, PROPOSAL_ACTIVITY_KIND, conversation_id)
        assert activity is not None
        assert activity["payload"]["approval_request_id"]
        assert await _external_job(pool, conversation_id) is None

    # SDD: AC-080 — negado → descarta com auditoria (sem cartão/job)
    async def test_denied_tool_discards_with_audit(
        self, pool: DatabasePool, authed_client: httpx.AsyncClient
    ) -> None:
        conversation_id, assistant_message_id = await _create_conversation_with_turn(
            pool
        )
        items = await _seed_imported(authed_client, "Flow Deny")
        # Revoga o grant: sem permissão, a guarda nega (RN-001).
        async with pool.connection() as conn:
            await conn.execute(
                "DELETE FROM tool_permissions WHERE tool_id = $1",
                items["get_weather"]["tool_id"],
            )
        detector, _ = _detector(
            pool,
            _proposal_response(
                "flow-deny__get_weather", {"city": "Recife"}
            ),
        )
        await detector.run(
            {
                "conversation_id": str(conversation_id),
                "assistant_message_id": str(assistant_message_id),
            }
        )

        async with pool.connection() as conn:
            cards = await conn.fetchval(
                "SELECT count(*) FROM approval_requests WHERE operation = $1",
                CHAT_PROPOSAL_OPERATION,
            )
        assert cards == 0
        assert await _external_job(pool, conversation_id) is None
        denied = [
            row
            for row in await _audit_rows(pool, "tool_action_denied")
            if row["payload"].get("operation") == CHAT_PROPOSAL_OPERATION
        ]
        assert denied  # negação auditada pela guarda (AC-009)

    # Parse defensivo: nome fora da lista disponível → descarte (REQ-041)
    async def test_unknown_tool_name_is_discarded(
        self, pool: DatabasePool, authed_client: httpx.AsyncClient
    ) -> None:
        conversation_id, assistant_message_id = await _create_conversation_with_turn(
            pool
        )
        await _seed_imported(authed_client, "Flow Unk")
        detector, _ = _detector(
            pool,
            _proposal_response("nao-existe__qualquer", {}),
        )
        await detector.run(
            {
                "conversation_id": str(conversation_id),
                "assistant_message_id": str(assistant_message_id),
            }
        )

        async with pool.connection() as conn:
            discarded = await conn.fetchval(
                "SELECT count(*) FROM audit_logs "
                "WHERE action = 'chat_proposal_discarded'"
            )
        assert discarded >= 1
        assert await _external_job(pool, conversation_id) is None

    # Reparo com escolha restrita (validação ao vivo com GitHub MCP: o
    # modelo emite nome plausível mas inexistente — ex.
    # ``github__list_repositories``; a segunda inferência, com o catálogo
    # real e o contexto do turno, escolhe o nome exato).
    async def test_unknown_tool_name_is_repaired_from_catalog(
        self, pool: DatabasePool, authed_client: httpx.AsyncClient
    ) -> None:
        conversation_id, assistant_message_id = await _create_conversation_with_turn(
            pool
        )
        await _seed_imported(authed_client, "Flow Repair")
        first = json.dumps(
            {
                "proposals": [
                    {
                        # Nome inexistente no catálogo (alucinação do
                        # modelo local pequeno — caso observado ao vivo).
                        "action_type": "flow-repair__list_weather",
                        "params": {},
                        "justification": "Usuário pediu o clima",
                    }
                ]
            }
        )
        second = _proposal_response("flow-repair__get_weather", {"city": "Recife"})
        detector, inference = _detector(pool, [first, second])
        await detector.run(
            {
                "conversation_id": str(conversation_id),
                "assistant_message_id": str(assistant_message_id),
            }
        )

        # Duas inferências: detecção + reparo com escolha restrita.
        assert len(inference.prompts) == 2
        # A primeira chamada usa decoding estruturado (enum com o
        # catálogo real — REQ-067).
        first_kwargs = inference.kwargs[0]
        assert first_kwargs.get("response_format", {}).get("type") == "json_schema"
        enum = (
            first_kwargs["response_format"]["json_schema"]["schema"]
            ["properties"]["proposals"]["items"]["properties"]["action_type"]["enum"]
        )
        assert "flow-repair__get_weather" in enum
        # O reparo substitui o descarte: job com o nome REAL do catálogo.
        job = await _external_job(pool, conversation_id)
        assert job is not None
        assert job["payload"]["tool_name"] == "flow-repair__get_weather"
        assert job["payload"]["tool_params"] == {"city": "Recife"}
        # Sem descarte órfão do nome inexistente (o reparo ficou registrado
        # no log estruturado ``chat_proposal_external_name_repaired``).
        async with pool.connection() as conn:
            orphan = await conn.fetchval(
                "SELECT count(*) FROM audit_logs "
                "WHERE action = 'chat_proposal_discarded' "
                "AND payload->>'conversation_id' = $1",
                str(conversation_id),
            )
        assert orphan == 0

    # Fallback: servidor de inferência sem suporte a json_schema (llama-
    # server antigo) rejeita ``response_format``; a detecção repete o
    # turno sem schema em vez de falhar (REQ-067).
    async def test_structured_detection_falls_back_without_schema(
        self, pool: DatabasePool, authed_client: httpx.AsyncClient
    ) -> None:
        conversation_id, assistant_message_id = await _create_conversation_with_turn(
            pool
        )
        await _seed_imported(authed_client, "Flow FB")
        inference = _StructuredRejectInference(
            _proposal_response("flow-fb__get_weather", {"city": "Recife"})
        )
        detector, _ = _detector(pool, inference)
        await detector.run(
            {
                "conversation_id": str(conversation_id),
                "assistant_message_id": str(assistant_message_id),
            }
        )

        assert inference.structured_calls == 1  # tentou o schema uma vez
        assert len(inference.prompts) == 2  # schema rejeitado + fallback
        job = await _external_job(pool, conversation_id)
        assert job is not None
        assert job["payload"]["tool_name"] == "flow-fb__get_weather"


class TestExternalToolExecution:
    """Aprovação → job → runner: revalidação (V-06) e resultado no chat."""

    # SDD: AC-080 — fluxo completo: aprovação → job → runner → resultado
    async def test_approved_protected_call_executes_end_to_end(
        self,
        pool: DatabasePool,
        authed_client: httpx.AsyncClient,
        external_mcp_app: FastAPI,
    ) -> None:
        conversation_id, assistant_message_id = await _create_conversation_with_turn(
            pool
        )
        await _seed_imported(authed_client, "Flow Exec")
        detector, _ = _detector(
            pool,
            _proposal_response("flow-exec__create_issue", {"title": "Bug de teste"}),
        )
        await detector.run(
            {
                "conversation_id": str(conversation_id),
                "assistant_message_id": str(assistant_message_id),
            }
        )
        request_id = await _pending_request_id(pool, conversation_id)
        await _approve_request(pool, request_id)

        executor = _executor(pool)
        processed = await executor.sweep()
        assert processed == 1
        job = await _external_job(pool, conversation_id)
        assert job is not None
        assert job["payload"]["tool_name"] == "flow-exec__create_issue"
        assert job["payload"]["proposal_id"] == str(request_id)
        assert job["max_attempts"] == 1

        runner = _runner(
            pool, transport=httpx2.ASGITransport(app=external_mcp_app)
        )
        await runner.run(job["payload"])

        messages = await _assistant_messages(
            pool, conversation_id, "%Issue criada: Bug de teste%"
        )
        assert messages  # resultado visível no chat (SSE)
        activity = await _activity(pool, EXTERNAL_TOOL_ACTIVITY_KIND, conversation_id)
        assert activity is not None
        assert activity["status"] == "CONCLUIDA"
        audits = [
            row
            for row in await _audit_rows(pool, "mcp_tool_called")
            if row["payload"].get("conversation_id") == str(conversation_id)
        ]
        assert audits
        assert audits[0]["payload"]["ok"] is True
        assert audits[0]["payload"]["proposal_id"] == str(request_id)

    # SDD: AC-083/V-06 — revogação entre aprovação e execução bloqueia a chamada
    async def test_revoked_grant_blocks_execution(
        self,
        pool: DatabasePool,
        authed_client: httpx.AsyncClient,
        external_mcp_app: FastAPI,
    ) -> None:
        conversation_id, assistant_message_id = await _create_conversation_with_turn(
            pool
        )
        items = await _seed_imported(authed_client, "Flow Revoke")
        detector, _ = _detector(
            pool,
            _proposal_response("flow-revoke__create_issue", {"title": "Bug"}),
        )
        await detector.run(
            {
                "conversation_id": str(conversation_id),
                "assistant_message_id": str(assistant_message_id),
            }
        )
        request_id = await _pending_request_id(pool, conversation_id)
        await _approve_request(pool, request_id)
        executor = _executor(pool)
        await executor.sweep()
        job = await _external_job(pool, conversation_id)
        assert job is not None

        # Revogação imediata (REQ-070): entre aprovação e execução o grant
        # some — a revalidação do runner barra a chamada.
        async with pool.connection() as conn:
            await conn.execute(
                "DELETE FROM tool_permissions WHERE tool_id = $1",
                items["create_issue"]["tool_id"],
            )

        runner = _runner(
            pool, transport=httpx2.ASGITransport(app=external_mcp_app)
        )
        with pytest.raises(McpConnectorError) as exc_info:
            await runner.run(job["payload"])
        assert exc_info.value.code == "tool_not_available"

        messages = await _assistant_messages(
            pool, conversation_id, "%Não foi possível executar%"
        )
        assert messages
        activity = await _activity(pool, EXTERNAL_TOOL_ACTIVITY_KIND, conversation_id)
        assert activity is not None
        assert activity["status"] == "FALHOU"
        audits = [
            row
            for row in await _audit_rows(pool, "mcp_tool_called")
            if row["payload"].get("conversation_id") == str(conversation_id)
        ]
        assert audits[0]["payload"]["ok"] is False
        assert audits[0]["payload"]["error"] == "tool_not_available"

    # SDD: AC-083 — servidor desabilitado pelo dono bloqueia a execução
    async def test_disabled_server_blocks_execution(
        self,
        pool: DatabasePool,
        authed_client: httpx.AsyncClient,
        external_mcp_app: FastAPI,
    ) -> None:
        conversation_id, assistant_message_id = await _create_conversation_with_turn(
            pool
        )
        items = await _seed_imported(authed_client, "Flow Disabled")
        await _set_permission(authed_client, items["get_weather"]["tool_id"], "LIVRE")
        detector, _ = _detector(
            pool,
            _proposal_response("flow-disabled__get_weather", {"city": "Recife"}),
        )
        await detector.run(
            {
                "conversation_id": str(conversation_id),
                "assistant_message_id": str(assistant_message_id),
            }
        )
        job = await _external_job(pool, conversation_id)
        assert job is not None

        async with pool.connection() as conn:
            await conn.execute(
                "UPDATE mcp_servers SET enabled = false WHERE name = 'Flow Disabled'"
            )

        runner = _runner(
            pool, transport=httpx2.ASGITransport(app=external_mcp_app)
        )
        with pytest.raises(McpConnectorError) as exc_info:
            await runner.run(job["payload"])
        assert exc_info.value.code == "tool_not_available"

    # SDD: AC-082/REQ-069 — conector fora do ar: falha registrada, chat segue
    async def test_unreachable_server_records_failure_without_leaking_credential(
        self, pool: DatabasePool, authed_client: httpx.AsyncClient
    ) -> None:
        conversation_id, assistant_message_id = await _create_conversation_with_turn(
            pool
        )
        items = await _seed_imported(
            authed_client, "Flow Offline", credential=CREDENTIAL
        )
        await _set_permission(authed_client, items["get_weather"]["tool_id"], "LIVRE")
        # Aponta para endpoint inatingível (conexão recusada).
        async with pool.connection() as conn:
            await conn.execute(
                "UPDATE mcp_servers SET url = $1 WHERE name = 'Flow Offline'",
                UNREACHABLE_URL,
            )
        detector, _ = _detector(
            pool,
            _proposal_response("flow-offline__get_weather", {"city": "Recife"}),
        )
        await detector.run(
            {
                "conversation_id": str(conversation_id),
                "assistant_message_id": str(assistant_message_id),
            }
        )
        job = await _external_job(pool, conversation_id)
        assert job is not None

        runner = _runner(pool, transport=None)  # rede real → conexão recusada
        with pytest.raises(McpConnectorError) as exc_info:
            await runner.run(job["payload"])
        assert exc_info.value.code == "connector_unreachable"

        messages = await _assistant_messages(
            pool, conversation_id, "%Não foi possível executar%"
        )
        assert messages
        assert all(CREDENTIAL not in message for message in messages)
        activity = await _activity(pool, EXTERNAL_TOOL_ACTIVITY_KIND, conversation_id)
        assert activity is not None
        assert activity["status"] == "FALHOU"
        audits = [
            row
            for row in await _audit_rows(pool, "mcp_tool_called")
            if row["payload"].get("conversation_id") == str(conversation_id)
        ]
        assert audits[0]["payload"]["error"] == "connector_unreachable"
        assert all(CREDENTIAL not in str(row["payload"]) for row in audits)

    # SDD: AC-082 — timeout gracioso: registrado e propagado (job morre)
    async def test_timeout_is_recorded_and_propagates(
        self, pool: DatabasePool, authed_client: httpx.AsyncClient
    ) -> None:
        conversation_id, assistant_message_id = await _create_conversation_with_turn(
            pool
        )
        items = await _seed_imported(authed_client, "Flow Timeout")
        await _set_permission(authed_client, items["get_weather"]["tool_id"], "LIVRE")
        detector, _ = _detector(
            pool,
            _proposal_response("flow-timeout__get_weather", {"city": "Recife"}),
        )
        await detector.run(
            {
                "conversation_id": str(conversation_id),
                "assistant_message_id": str(assistant_message_id),
            }
        )
        job = await _external_job(pool, conversation_id)
        assert job is not None

        runner = _runner(pool, transport=_TimeoutTransport())
        with pytest.raises(McpConnectorError) as exc_info:
            await runner.run(job["payload"])
        # O transporte lento vira falha de conexão registrada (o anyio
        # agrupa a exceção de timeout — o tipo exato não é contrato).
        assert exc_info.value.code == "connector_unreachable"

        messages = await _assistant_messages(
            pool, conversation_id, "%Não foi possível executar%"
        )
        assert messages
        activity = await _activity(pool, EXTERNAL_TOOL_ACTIVITY_KIND, conversation_id)
        assert activity is not None
        assert activity["status"] == "FALHOU"

    # Erro remoto da ferramenta: resultado de negócio — registra e conclui
    async def test_remote_tool_error_completes_without_raise(
        self,
        pool: DatabasePool,
        authed_client: httpx.AsyncClient,
        external_mcp_app: FastAPI,
    ) -> None:
        conversation_id, assistant_message_id = await _create_conversation_with_turn(
            pool
        )
        items = await _seed_imported(authed_client, "Flow RemoteError")
        await _set_permission(authed_client, items["fail_tool"]["tool_id"], "LIVRE")
        detector, _ = _detector(
            pool,
            _proposal_response("flow-remoteerror__fail_tool", {}),
        )
        await detector.run(
            {
                "conversation_id": str(conversation_id),
                "assistant_message_id": str(assistant_message_id),
            }
        )
        job = await _external_job(pool, conversation_id)
        assert job is not None

        runner = _runner(
            pool, transport=httpx2.ASGITransport(app=external_mcp_app)
        )
        # Não propaga: a ferramenta respondeu (com erro) — o job conclui.
        await runner.run(job["payload"])

        messages = await _assistant_messages(
            pool, conversation_id, "%Não foi possível executar%"
        )
        assert messages
        assert "fail_tool" in messages[0]
        activity = await _activity(pool, EXTERNAL_TOOL_ACTIVITY_KIND, conversation_id)
        assert activity is not None
        assert activity["status"] == "FALHOU"
        audits = [
            row
            for row in await _audit_rows(pool, "mcp_tool_called")
            if row["payload"].get("conversation_id") == str(conversation_id)
        ]
        assert audits[0]["payload"]["error"] == "remote_tool_error"

    # SDD: RN-003 — aprovação expirada não executa (borda do executor)
    async def test_expired_approval_does_not_execute(
        self, pool: DatabasePool, authed_client: httpx.AsyncClient
    ) -> None:
        conversation_id, _ = await _create_conversation_with_turn(pool)
        user_id = await _user_id(pool)
        payload: dict[str, Any] = {
            "conversation_id": str(conversation_id),
            "message_id": str(UUID(int=0)),
            "user_id": str(user_id),
            "action_type": "ferramenta_externa",
            "params": {"name": "flow-exp__get_weather", "params": {}},
            "justification": "Pedido do usuário.",
        }
        async with pool.connection() as conn:
            await conn.execute(
                "INSERT INTO approval_requests (operation, payload, status, expires_at)"
                " VALUES ($1, $2, 'APROVADA', $3)",
                CHAT_PROPOSAL_OPERATION,
                payload,
                datetime.now(UTC) - timedelta(hours=1),
            )

        processed = await _executor(pool).sweep()
        assert processed == 1  # falha registrada, sem efeito
        assert await _external_job(pool, conversation_id) is None
        failure = await _activity(
            pool, PROPOSAL_EXEC_ACTIVITY_KIND, conversation_id
        )
        assert failure is not None
        assert failure["payload"]["status"] == "falha"
