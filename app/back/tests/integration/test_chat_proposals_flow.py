"""Testes de integração do fluxo de propostas de ação (``chat-que-age``).

Cobre o ciclo completo com banco real: detecção (job) → solicitação de
aprovação (carrier ``chat_proposal``, TTL 24 h — V-01) → decisão humana →
execução por varredura com revalidação na borda de uso e paridade de
formulário (AC-056); recusa sem efeito (AC-057); tipo fora da lista
fechada descartado com registro (AC-058); turno sem intenção gera zero
propostas (AC-059); idempotência de negócio na varredura (V-03); erro de
execução registrado sem efeito parcial (REQ-043).

SDD: REQ-040, REQ-041, REQ-042, REQ-043, RN-023, AC-056, AC-057, AC-058,
AC-059
"""

import ipaddress
import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest

from hanna.features.activities.repository import ActivityRepository, AuditLogRepository
from hanna.features.activities.service import ActivityService
from hanna.features.approvals.repository import ApprovalRequestRepository
from hanna.features.approvals.service import ApprovalService
from hanna.features.chat.consult_runner import (
    CHAT_CONSULT_JOB,
    CONSULT_FASTPATH_ACTIVITY_KIND,
)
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
from hanna.features.schedules.repository import (
    ScheduleRepository,
    ScheduleRunRepository,
)
from hanna.features.schedules.service import ScheduleService
from hanna.features.tasks.repository import TaskRepository
from hanna.features.tasks.service import TaskService
from hanna.inference.client import StreamChunk
from hanna.shared.db import DatabasePool
from hanna.shared.security import hash_password
from tests.conftest import TEST_PASSWORD
from tests.fixtures.fakes import FakeHostResolver

MARKER_TITLE = "Proposta de teste (chat-que-age)"
PUBLIC_IP = ipaddress.ip_address("93.184.216.34")


class _FakeInference:
    """InferenceClient fake: resposta de detecção determinística."""

    def __init__(self, response: str) -> None:
        self._response = response
        self.prompts: list[list[dict[str, str]]] = []

    async def stream(
        self, messages: list[dict[str, str]], **kwargs: object
    ) -> AsyncIterator[Any]:
        self.prompts.append(messages)
        yield StreamChunk(text=self._response)


async def _user_id(pool: DatabasePool) -> UUID:
    async with pool.connection() as conn:
        user_id = await conn.fetchval("SELECT id FROM users LIMIT 1")
        if user_id is None:
            user_id = await conn.fetchval(
                "INSERT INTO users (username, password_hash)"
                " VALUES ('seed-chat-proposal', $1) RETURNING id",
                hash_password(TEST_PASSWORD),
            )
    return UUID(str(user_id))


async def _create_conversation_with_turn(
    pool: DatabasePool, *, assistant_content: str = "Posso criar isso para você."
) -> tuple[UUID, UUID]:
    """Cria conversa + turno (mensagem do usuário + resposta da assistente)."""
    conversations = ConversationRepository(pool)
    user_id = await _user_id(pool)
    conversation = await conversations.create(user_id=user_id, title="Teste propostas")
    messages = MessageRepository(pool)
    async with pool.transaction() as conn:
        await messages.create(
            conn,
            conversation_id=conversation.id,
            role="user",
            content="Pode criar um agendamento diário às 9h com esse título?",
        )
        assistant_message = await messages.create(
            conn,
            conversation_id=conversation.id,
            role="assistant",
            content=assistant_content,
        )
    return conversation.id, assistant_message.id


async def _insert_approved_proposal(
    pool: DatabasePool,
    *,
    conversation_id: UUID,
    action_type: str,
    params: dict[str, Any],
    user_id: UUID | None = None,
    decision_options: dict[str, Any] | None = None,
    question: str | None = None,
) -> UUID:
    """Insere diretamente uma solicitação ``chat_proposal`` já APROVADA."""
    uid = user_id or await _user_id(pool)
    payload: dict[str, Any] = {
        "conversation_id": str(conversation_id),
        "message_id": str(uuid4()),
        "user_id": str(uid),
        "action_type": action_type,
        "params": params,
        "justification": "Pedido do usuário no chat.",
    }
    if decision_options is not None:
        payload["decision_options"] = decision_options
    if question is not None:
        payload["question"] = question
    async with pool.connection() as conn:
        row = await conn.fetchrow(
            "INSERT INTO approval_requests (operation, payload, status, expires_at)"
            " VALUES ($1, $2, 'APROVADA', $3) RETURNING id",
            CHAT_PROPOSAL_OPERATION,
            payload,
            datetime.now(UTC) + timedelta(hours=1),
        )
    return UUID(str(row["id"]))


def _detector(
    pool: DatabasePool,
    response: str,
    *,
    sites: ExternalSiteService | None = None,
    jobs: JobService | None = None,
) -> tuple[ProposalDetector, _FakeInference]:
    activity_service = ActivityService(ActivityRepository(pool))
    audit = AuditLogRepository(pool)
    inference = _FakeInference(response)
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
        proposal_approvals=ApprovalService(
            ApprovalRequestRepository(pool),
            activity_service,
            audit,
            ttl=CHAT_PROPOSAL_TTL,
        ),
        activities=activity_service,
        audit=audit,
        sites=sites,
        jobs=jobs,
    )
    return detector, inference


def _jobs_service(pool: DatabasePool) -> JobService:
    return JobService(
        pool, JobRepository(pool), AuditLogRepository(pool), retry_base_seconds=0.0
    )


def _sites_service(pool: DatabasePool) -> ExternalSiteService:
    return ExternalSiteService(
        pool,
        ExternalSiteRepository(pool),
        host_resolver=FakeHostResolver(default=[PUBLIC_IP]),
    )


async def _consult_job_payload(pool: DatabasePool) -> dict[str, Any]:
    """Payload do job ``chat_consult`` enfileirado (único da suíte)."""
    async with pool.connection() as conn:
        row = await conn.fetchrow(
            "SELECT payload FROM jobs WHERE kind = $1", CHAT_CONSULT_JOB
        )
    assert row is not None
    payload: dict[str, Any] = row["payload"]
    return payload


def _executor(pool: DatabasePool) -> ProposalExecutor:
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


async def _cleanup(pool: DatabasePool) -> None:
    async with pool.connection() as conn:
        # Atividades de aprovação criadas pelo detector (kind "aprovacao")
        # antes das próprias solicitações.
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
        await conn.execute(
            "DELETE FROM activities WHERE kind IN ($1, $2)",
            PROPOSAL_ACTIVITY_KIND,
            PROPOSAL_EXEC_ACTIVITY_KIND,
        )
        await conn.execute("DELETE FROM audit_logs WHERE action LIKE 'chat_proposal%'")
        await conn.execute(
            "DELETE FROM jobs WHERE kind = $1", CHAT_CONSULT_JOB
        )
        await conn.execute(
            "DELETE FROM schedules WHERE title LIKE 'Proposta de teste%'"
        )
        await conn.execute("DELETE FROM tasks WHERE title LIKE 'Proposta de teste%'")
        await conn.execute("DELETE FROM external_sites")


@pytest.fixture(autouse=True)
async def _clean_flow(pool: DatabasePool) -> AsyncIterator[None]:
    """Isolamento entre suítes: limpa artefatos de propostas ao final."""
    yield
    await _cleanup(pool)


class TestProposalDetector:
    """Detecção (job ``chat_proposal_detect``) sobre turno persistido."""

    # SDD: REQ-040, AC-056 (preparação), RN-023
    async def test_detector_creates_proposal_with_24h_ttl(
        self, pool: DatabasePool
    ) -> None:
        conversation_id, assistant_message_id = await _create_conversation_with_turn(
            pool
        )
        response = json.dumps(
            {
                "proposals": [
                    {
                        "action_type": "criar_agendamento",
                        "params": {
                            "title": MARKER_TITLE,
                            "cron_expression": "0 9 * * *",
                        },
                        "justification": "Usuário pediu agendamento diário às 9h.",
                    }
                ]
            }
        )
        detector, inference = _detector(pool, response)
        await detector.run(
            {
                "conversation_id": str(conversation_id),
                "assistant_message_id": str(assistant_message_id),
            }
        )

        assert len(inference.prompts) == 1  # uma inferência de classificação
        async with pool.connection() as conn:
            row = await conn.fetchrow(
                "SELECT payload, status, expires_at FROM approval_requests "
                "WHERE operation = $1 AND payload->>'conversation_id' = $2",
                CHAT_PROPOSAL_OPERATION,
                str(conversation_id),
            )
        assert row is not None
        assert row["status"] == "PENDENTE"
        assert row["payload"]["action_type"] == "criar_agendamento"
        # V-01: TTL dedicado de 24 h (não os 15 min do serviço compartilhado).
        ttl = row["expires_at"] - datetime.now(UTC)
        assert timedelta(hours=23) < ttl <= CHAT_PROPOSAL_TTL
        # V-04: user_id presente para a execução.
        assert row["payload"]["user_id"]

        # Atividade de criação na conversa (V-05 — entregue pelo tailer SSE).
        async with pool.connection() as conn:
            activity = await conn.fetchrow(
                "SELECT payload FROM activities WHERE kind = $1 "
                "AND payload->>'conversation_id' = $2",
                PROPOSAL_ACTIVITY_KIND,
                str(conversation_id),
            )
        assert activity is not None
        assert activity["payload"]["action_type"] == "criar_agendamento"

    # SDD: AC-058 (lista fechada)
    async def test_detector_discards_unknown_action_type(
        self, pool: DatabasePool
    ) -> None:
        conversation_id, assistant_message_id = await _create_conversation_with_turn(
            pool
        )
        response = json.dumps(
            {
                "proposals": [
                    {
                        "action_type": "executar_comando",
                        "params": {"command": "rm -rf /"},
                    }
                ]
            }
        )
        detector, _ = _detector(pool, response)
        await detector.run(
            {
                "conversation_id": str(conversation_id),
                "assistant_message_id": str(assistant_message_id),
            }
        )

        async with pool.connection() as conn:
            count = await conn.fetchval(
                "SELECT count(*) FROM approval_requests WHERE operation = $1",
                CHAT_PROPOSAL_OPERATION,
            )
            audit = await conn.fetchval(
                "SELECT count(*) FROM audit_logs "
                "WHERE action = 'chat_proposal_discarded'"
            )
        assert count == 0  # nada vira solicitação
        assert audit >= 1  # descarte registrado

    # SDD: AC-059 (sem falso positivo); AC-063 (turno sem necessidade
    # externa gera zero propostas de consulta)
    async def test_detector_without_intent_creates_nothing(
        self, pool: DatabasePool
    ) -> None:
        conversation_id, assistant_message_id = await _create_conversation_with_turn(
            pool
        )
        detector, _ = _detector(pool, '{"proposals": []}')
        await detector.run(
            {
                "conversation_id": str(conversation_id),
                "assistant_message_id": str(assistant_message_id),
            }
        )

        async with pool.connection() as conn:
            count = await conn.fetchval(
                "SELECT count(*) FROM approval_requests WHERE operation = $1",
                CHAT_PROPOSAL_OPERATION,
            )
        assert count == 0

    # Parse defensivo: JSON inválido não falha o turno nem cria proposta.
    async def test_detector_with_invalid_json_is_safe(self, pool: DatabasePool) -> None:
        conversation_id, assistant_message_id = await _create_conversation_with_turn(
            pool
        )
        detector, _ = _detector(pool, "resposta livre sem JSON")
        await detector.run(
            {
                "conversation_id": str(conversation_id),
                "assistant_message_id": str(assistant_message_id),
            }
        )
        async with pool.connection() as conn:
            count = await conn.fetchval(
                "SELECT count(*) FROM approval_requests WHERE operation = $1",
                CHAT_PROPOSAL_OPERATION,
            )
        assert count == 0


class TestProposalExecutor:
    """Execução por varredura (V-02) com paridade e revalidação."""

    # SDD: AC-056 — proposta aprovada cria agendamento idêntico ao formulário
    async def test_sweep_executes_approved_agendamento_proposal(
        self, pool: DatabasePool
    ) -> None:
        conversation_id, _ = await _create_conversation_with_turn(pool)
        await _insert_approved_proposal(
            pool,
            conversation_id=conversation_id,
            action_type="criar_agendamento",
            params={"title": MARKER_TITLE, "cron_expression": "0 9 * * *"},
        )
        executor = _executor(pool)
        processed = await executor.sweep()
        assert processed == 1

        async with pool.connection() as conn:
            schedule = await conn.fetchrow(
                "SELECT title, cron_expression, status FROM schedules WHERE title = $1",
                MARKER_TITLE,
            )
            messages = await conn.fetch(
                "SELECT content FROM messages WHERE conversation_id = $1 "
                "AND role = 'assistant' AND content LIKE '%Agendamento criado%'",
                conversation_id,
            )
        assert schedule is not None
        assert schedule["cron_expression"] == "0 9 * * *"
        assert schedule["status"] == "ATIVO"
        assert len(messages) == 1  # resultado visível no chat (SSE)

    # SDD: V-03 — reprocessamento não duplica (marcador de idempotência)
    async def test_sweep_does_not_duplicate_on_second_pass(
        self, pool: DatabasePool
    ) -> None:
        conversation_id, _ = await _create_conversation_with_turn(pool)
        await _insert_approved_proposal(
            pool,
            conversation_id=conversation_id,
            action_type="criar_agendamento",
            params={"title": MARKER_TITLE, "cron_expression": "0 9 * * *"},
        )
        executor = _executor(pool)
        await executor.sweep()
        second = await executor.sweep()
        assert second == 0

        async with pool.connection() as conn:
            count = await conn.fetchval(
                "SELECT count(*) FROM schedules WHERE title = $1", MARKER_TITLE
            )
        assert count == 1

    # SDD: R-01 (revisão independente) — a consulta da varredura exclui no
    # banco as solicitações já marcadas: propostas processadas não ocupam
    # o batch (LIMIT) e propostas novas além do limite são alcançadas.
    async def test_sweep_batch_is_not_blocked_by_marked_proposals(
        self, pool: DatabasePool, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        conversation_id, _ = await _create_conversation_with_turn(pool)
        marked_id = await _insert_approved_proposal(
            pool,
            conversation_id=conversation_id,
            action_type="criar_agendamento",
            params={
                "title": "Proposta de teste (marcada R-01)",
                "cron_expression": "0 9 * * *",
            },
        )
        await _insert_approved_proposal(
            pool,
            conversation_id=conversation_id,
            action_type="criar_agendamento",
            params={
                "title": "Proposta de teste (pendente R-01)",
                "cron_expression": "0 9 * * *",
            },
        )
        # Garante a ordem de varredura: a marcada é mais antiga.
        async with pool.connection() as conn:
            await conn.execute(
                "UPDATE approval_requests "
                "SET created_at = created_at - interval '1 minute' WHERE id = $1",
                marked_id,
            )
            await conn.execute(
                "INSERT INTO activities (kind, status, summary, payload) "
                "VALUES ($1, 'CONCLUIDA', 'marcador de idempotencia', $2)",
                PROPOSAL_EXEC_ACTIVITY_KIND,
                # dict: o codec jsonb do asyncpg serializa uma única vez
                # (str já seria reencodado como string JSON — R-01 debug).
                {"approval_request_id": str(marked_id)},
            )
        # Batch de 1: antes da correção a varredura consumiria o slot com a
        # marcada e a pendente nunca seria executada (starvation — R-01).
        monkeypatch.setattr(
            "hanna.features.chat.proposal_executor.PROPOSAL_SWEEP_BATCH", 1
        )
        executor = _executor(pool)
        processed = await executor.sweep()
        assert processed == 1

        async with pool.connection() as conn:
            rows = await conn.fetch(
                "SELECT title FROM schedules WHERE title LIKE 'Proposta de teste%'"
            )
        assert [row["title"] for row in rows] == [
            "Proposta de teste (pendente R-01)"
        ]

    # SDD: AC-057 — recusa encerra sem efeito
    async def test_sweep_ignores_denied_proposal(self, pool: DatabasePool) -> None:
        conversation_id, _ = await _create_conversation_with_turn(pool)
        request_id = await _insert_approved_proposal(
            pool,
            conversation_id=conversation_id,
            action_type="criar_agendamento",
            params={"title": MARKER_TITLE, "cron_expression": "0 9 * * *"},
        )
        async with pool.connection() as conn:
            await conn.execute(
                "UPDATE approval_requests SET status = 'REJEITADA' WHERE id = $1",
                request_id,
            )
        executor = _executor(pool)
        processed = await executor.sweep()
        assert processed == 0

        async with pool.connection() as conn:
            count = await conn.fetchval(
                "SELECT count(*) FROM schedules WHERE title = $1", MARKER_TITLE
            )
        assert count == 0

    # SDD: REQ-043 — revalidação falha sem efeito parcial
    async def test_sweep_records_failure_without_partial_effect(
        self, pool: DatabasePool
    ) -> None:
        conversation_id, _ = await _create_conversation_with_turn(pool)
        await _insert_approved_proposal(
            pool,
            conversation_id=conversation_id,
            action_type="criar_agendamento",
            # Cron inválido: passa na validação superficial da detecção,
            # falha na revalidação plena do serviço de destino.
            params={"title": MARKER_TITLE, "cron_expression": "não é cron"},
        )
        executor = _executor(pool)
        processed = await executor.sweep()
        assert processed == 1

        async with pool.connection() as conn:
            schedule = await conn.fetchval(
                "SELECT count(*) FROM schedules WHERE title = $1", MARKER_TITLE
            )
            failure = await conn.fetchrow(
                "SELECT payload FROM activities WHERE kind = $1 "
                "AND payload->>'conversation_id' = $2",
                PROPOSAL_EXEC_ACTIVITY_KIND,
                str(conversation_id),
            )
            message = await conn.fetchval(
                "SELECT content FROM messages WHERE conversation_id = $1 "
                "AND role = 'assistant' AND content ILIKE '%não foi possível%'",
                conversation_id,
            )
        assert schedule == 0  # sem efeito parcial
        assert failure is not None
        assert failure["payload"]["status"] == "falha"
        assert message is not None  # erro reportado no chat

    # SDD: REQ-041/REQ-043 — tarefa e site executam pelos serviços existentes
    async def test_sweep_executes_task_and_site_proposals(
        self, pool: DatabasePool
    ) -> None:
        conversation_id, _ = await _create_conversation_with_turn(pool)
        user_id = await _user_id(pool)
        await _insert_approved_proposal(
            pool,
            conversation_id=conversation_id,
            action_type="criar_tarefa",
            params={"title": f"{MARKER_TITLE} tarefa", "priority": "alta"},
            user_id=user_id,
        )
        await _insert_approved_proposal(
            pool,
            conversation_id=conversation_id,
            action_type="cadastrar_site",
            params={"name": "Exemplo", "url": "https://exemplo.com"},
            user_id=user_id,
        )
        executor = _executor(pool)
        processed = await executor.sweep()
        assert processed == 2

        async with pool.connection() as conn:
            task = await conn.fetchval(
                "SELECT count(*) FROM tasks WHERE title = $1",
                f"{MARKER_TITLE} tarefa",
            )
            site = await conn.fetchval(
                "SELECT count(*) FROM external_sites WHERE name = 'Exemplo'"
            )
        assert task == 1
        assert site == 1


class TestConsultDispatch:
    """Despacho ``consultar_site`` aprovado (REQ-045/046, D-3)."""

    # SDD: AC-060 — aprovar sem lembrar: job com alvo URL única, sem site
    async def test_dispatch_without_remember_enqueues_url_target(
        self, pool: DatabasePool
    ) -> None:
        conversation_id, _ = await _create_conversation_with_turn(pool)
        await _insert_approved_proposal(
            pool,
            conversation_id=conversation_id,
            action_type="consultar_site",
            params={"urls": ["https://noticias.test/dolar"]},
            question="Qual a cotação do dólar?",
        )
        executor = _executor(pool)
        processed = await executor.sweep()
        assert processed == 1

        payload = await _consult_job_payload(pool)
        assert payload["targets"] == [{"url": "https://noticias.test/dolar"}]
        assert payload["question"] == "Qual a cotação do dólar?"
        async with pool.connection() as conn:
            sites = await conn.fetchval("SELECT count(*) FROM external_sites")
        assert sites == 0  # nada entra na allowlist sem "lembrar"

    # SDD: AC-061 — aprovar com lembrar: site na allowlist + alvo site_id
    async def test_dispatch_with_remember_creates_site_and_uses_site_id(
        self, pool: DatabasePool
    ) -> None:
        conversation_id, _ = await _create_conversation_with_turn(pool)
        user_id = await _user_id(pool)
        await _insert_approved_proposal(
            pool,
            conversation_id=conversation_id,
            action_type="consultar_site",
            params={"urls": ["https://noticias.test/dolar"]},
            user_id=user_id,
            decision_options={"remember": True},
        )
        executor = _executor(pool)
        processed = await executor.sweep()
        assert processed == 1

        payload = await _consult_job_payload(pool)
        targets = payload["targets"]
        assert len(targets) == 1
        assert targets[0]["url"] == "https://noticias.test/dolar"
        assert targets[0]["site_id"]  # caminho allowlist
        async with pool.connection() as conn:
            site = await conn.fetchrow(
                "SELECT url, enabled FROM external_sites WHERE user_id = $1",
                str(user_id),
            )
        assert site is not None
        assert site["enabled"] is True


class TestAllowlistFastpath:
    """Fast path do detector: host já na allowlist dispensa cartão (QO-020)."""

    _CONSULT_RESPONSE = json.dumps(
        {
            "proposals": [
                {
                    "action_type": "consultar_site",
                    "params": {"urls": ["https://noticias.test/dolar"]},
                    "justification": "Usuário perguntou a cotação do dólar.",
                }
            ]
        }
    )

    async def _seed_site(
        self, pool: DatabasePool, *, url: str, enabled: bool
    ) -> ExternalSiteService:
        sites = _sites_service(pool)
        site = await sites.create(
            user_id=await _user_id(pool), name="Notícias", url=url
        )
        if not enabled:
            await sites.set_enabled(
                user_id=site.user_id, site_id=site.id, enabled=False
            )
        return sites

    # SDD: AC-061 (QO-020) — sem cartão, job enfileirado + atalho auditável
    async def test_enabled_host_skips_card_and_enqueues_job(
        self, pool: DatabasePool
    ) -> None:
        conversation_id, assistant_message_id = await _create_conversation_with_turn(
            pool
        )
        sites = await self._seed_site(
            pool, url="https://noticias.test/dolar", enabled=True
        )
        detector, _ = _detector(
            pool, self._CONSULT_RESPONSE, sites=sites, jobs=_jobs_service(pool)
        )
        await detector.run(
            {
                "conversation_id": str(conversation_id),
                "assistant_message_id": str(assistant_message_id),
            }
        )

        async with pool.connection() as conn:
            count = await conn.fetchval(
                "SELECT count(*) FROM approval_requests WHERE operation = $1",
                CHAT_PROPOSAL_OPERATION,
            )
            activity = await conn.fetchrow(
                "SELECT payload FROM activities WHERE kind = $1 "
                "AND payload->>'conversation_id' = $2",
                CONSULT_FASTPATH_ACTIVITY_KIND,
                str(conversation_id),
            )
        assert count == 0  # nenhum cartão
        payload = await _consult_job_payload(pool)
        assert len(payload["targets"]) == 1
        assert payload["targets"][0]["url"] == "https://noticias.test/dolar"
        assert payload["targets"][0]["site_id"]
        # V-02: atalho auditável com host + site_id.
        assert activity is not None
        assert activity["payload"]["hosts"] == ["noticias.test"]
        assert activity["payload"]["site_ids"]

    # SDD: V-02 — site desabilitado nunca autoriza o atalho
    async def test_disabled_site_falls_back_to_card(
        self, pool: DatabasePool
    ) -> None:
        conversation_id, assistant_message_id = await _create_conversation_with_turn(
            pool
        )
        sites = await self._seed_site(
            pool, url="https://noticias.test/dolar", enabled=False
        )
        detector, _ = _detector(
            pool, self._CONSULT_RESPONSE, sites=sites, jobs=_jobs_service(pool)
        )
        await detector.run(
            {
                "conversation_id": str(conversation_id),
                "assistant_message_id": str(assistant_message_id),
            }
        )

        async with pool.connection() as conn:
            count = await conn.fetchval(
                "SELECT count(*) FROM approval_requests WHERE operation = $1",
                CHAT_PROPOSAL_OPERATION,
            )
        assert count == 1  # cartão normal de aprovação

    # SDD: REQ-045 — host desconhecido gera cartão com a pergunta (V-04)
    async def test_unknown_host_creates_card_with_question(
        self, pool: DatabasePool
    ) -> None:
        conversation_id, assistant_message_id = await _create_conversation_with_turn(
            pool
        )
        detector, _ = _detector(pool, self._CONSULT_RESPONSE)
        await detector.run(
            {
                "conversation_id": str(conversation_id),
                "assistant_message_id": str(assistant_message_id),
            }
        )

        async with pool.connection() as conn:
            row = await conn.fetchrow(
                "SELECT payload FROM approval_requests WHERE operation = $1",
                CHAT_PROPOSAL_OPERATION,
            )
        assert row is not None
        assert row["payload"]["action_type"] == "consultar_site"
        # V-04: pergunta original no payload para o job ``chat_consult``.
        assert row["payload"]["question"]
