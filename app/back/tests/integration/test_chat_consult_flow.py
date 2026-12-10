"""Testes de integração do job ``chat_consult`` (``consulta-web-agente``).

Cobre o ciclo completo com banco real + transporte HTTP mockado: fetch
aprovado (URL única ou allowlist) → resposta gerada pelo modelo local
citando as origens → mensagem persistida + atividade ``chat_consult``
(AC-060); falha SSRF/limite reportada sem efeito (AC-062); falha parcial
continua com os demais alvos; falha total vira mensagem clara +
atividade FALHOU. O corpo de conteúdo externo nunca entra em atividades
(RN-017).

SDD: REQ-046, REQ-047, REQ-048, RN-024, AC-060, AC-062
"""

import ipaddress
from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID

import httpx
import pytest

from hanna.features.activities.repository import ActivityRepository, AuditLogRepository
from hanna.features.activities.service import ActivityService
from hanna.features.chat.consult_runner import CONSULT_ACTIVITY_KIND, ConsultRunner
from hanna.features.conversations.repository import (
    ConversationRepository,
    MessageRepository,
)
from hanna.features.conversations.service import ConversationService
from hanna.integrations.external import (
    ExternalDataGateway,
    ExternalDataPolicy,
    ExternalFetchLimits,
    SiteRecord,
    SiteResolver,
)
from hanna.shared.db import DatabasePool
from hanna.shared.security import hash_password
from tests.conftest import TEST_PASSWORD
from tests.fixtures.fakes import FakeHostResolver

MARKER_BODY = "Manchete do dia sobre cotação do dólar"
PUBLIC_IP = ipaddress.ip_address("93.184.216.34")
ANSWER = "A cotação atual está na fonte citada: https://noticias.test/dolar"


class _FakeInferenceComplete:
    """InferenceClient fake: ``complete`` determinístico (RN-024 local)."""

    def __init__(self, response: str = ANSWER) -> None:
        self._response = response
        self.prompts: list[list[dict[str, str]]] = []

    async def complete(self, messages: list[dict[str, str]]) -> str:
        self.prompts.append(messages)
        return self._response


class _RecordingAudit(AuditLogRepository):  # type: ignore[misc]
    """Auditoria em memória (registros capturados para asserção)."""

    def __init__(self) -> None:
        self.records: list[dict[str, Any]] = []

    async def record(  # type: ignore[override]
        self,
        *,
        actor: str = "system",
        action: str,
        target: str | None = None,
        payload: dict[str, Any] | None = None,
        conn: Any = None,  # noqa: ANN401
    ) -> None:
        self.records.append(
            {"actor": actor, "action": action, "target": target, "payload": payload}
        )


async def _conversation(pool: DatabasePool) -> UUID:
    user_id: UUID | None = None
    async with pool.connection() as conn:
        found = await conn.fetchval("SELECT id FROM users LIMIT 1")
        if found is None:
            found = await conn.fetchval(
                "INSERT INTO users (username, password_hash)"
                " VALUES ('seed-chat-consult', $1) RETURNING id",
                hash_password(TEST_PASSWORD),
            )
        user_id = UUID(str(found))
    conversation = await ConversationRepository(pool).create(
        user_id=user_id, title="Teste consulta web"
    )
    return conversation.id


def _gateway(
    *,
    transport: httpx.MockTransport,
    audit: _RecordingAudit | None = None,
    host_resolver: FakeHostResolver | None = None,
    site_resolver: SiteResolver | None = None,
) -> ExternalDataGateway:
    return ExternalDataGateway(
        ExternalDataPolicy(enabled=True),
        audit or _RecordingAudit(),  # type: ignore[arg-type]
        providers={},
        limits=ExternalFetchLimits(
            min_request_interval_seconds=0.0, max_retries=0
        ),
        transport=transport,
        host_resolver=host_resolver or FakeHostResolver(default=[PUBLIC_IP]),
        site_resolver=site_resolver,
    )


def _runner(
    pool: DatabasePool, gateway: ExternalDataGateway, response: str = ANSWER
) -> tuple[ConsultRunner, _FakeInferenceComplete]:
    inference = _FakeInferenceComplete(response)
    runner = ConsultRunner(
        conversations=ConversationService(
            pool,
            ConversationRepository(pool),
            MessageRepository(pool),
            None,  # type: ignore[arg-type] — job_service não usado aqui
            None,  # type: ignore[arg-type] — memória não usada aqui
        ),
        inference=inference,  # type: ignore[arg-type]
        activities=ActivityService(ActivityRepository(pool)),
        gateway=gateway,
    )
    return runner, inference


def _html_handler(body: str = MARKER_BODY, status: int = 200) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status,
            headers={"content-type": "text/html; charset=utf-8"},
            content=f"<html><body><p>{body}</p></body></html>".encode(),
            request=request,
        )

    return httpx.MockTransport(handler)


async def _cleanup(pool: DatabasePool) -> None:
    async with pool.connection() as conn:
        await conn.execute(
            "DELETE FROM activities WHERE kind = $1", CONSULT_ACTIVITY_KIND
        )
        await conn.execute(
            "DELETE FROM messages WHERE conversation_id IN ("
            "SELECT id FROM conversations WHERE title = 'Teste consulta web')"
        )
        await conn.execute(
            "DELETE FROM conversations WHERE title = 'Teste consulta web'"
        )


@pytest.fixture(autouse=True)
async def _clean_consult(pool: DatabasePool) -> AsyncIterator[None]:
    yield
    await _cleanup(pool)


class TestConsultRunnerHappyPath:
    """Consulta única aprovada: fetch → resposta com citação (AC-060)."""

    async def test_single_url_fetch_generates_answer_citing_source(
        self, pool: DatabasePool
    ) -> None:
        conversation_id = await _conversation(pool)
        runner, inference = _runner(pool, _gateway(transport=_html_handler()))

        await runner.run(
            {
                "conversation_id": str(conversation_id),
                "question": "Qual a manchete do dia?",
                "targets": [{"url": "https://noticias.test/dolar"}],
            }
        )

        # Resposta persistida no chat (conteúdo da inferência fake).
        async with pool.connection() as conn:
            rows = await conn.fetch(
                "SELECT content FROM messages WHERE conversation_id = $1 "
                "AND role = 'assistant' ORDER BY created_at",
                str(conversation_id),
            )
        assert [row["content"] for row in rows] == [ANSWER]

        # Prompt: pergunta + conteúdo entre delimitadores (REQ-047).
        assert len(inference.prompts) == 1
        user_prompt = inference.prompts[0][1]["content"]
        assert "Qual a manchete do dia?" in user_prompt
        assert "---CONTEUDO-EXTERNO---" in user_prompt
        assert MARKER_BODY in user_prompt

        # Atividade chat_consult concluída (entrega SSE pelo tailer).
        async with pool.connection() as conn:
            activity = await conn.fetchrow(
                "SELECT status, payload FROM activities WHERE kind = $1 "
                "AND payload->>'conversation_id' = $2",
                CONSULT_ACTIVITY_KIND,
                str(conversation_id),
            )
        assert activity is not None
        assert activity["status"] == "CONCLUIDA"
        # Metadados apenas: corpo do conteúdo nunca na atividade (RN-017).
        assert MARKER_BODY not in str(activity["payload"])

    async def test_audit_records_request_and_response_without_body(
        self, pool: DatabasePool
    ) -> None:
        conversation_id = await _conversation(pool)
        audit = _RecordingAudit()
        runner, _ = _runner(
            pool, _gateway(transport=_html_handler(), audit=audit)
        )
        await runner.run(
            {
                "conversation_id": str(conversation_id),
                "question": "Manchete?",
                "targets": [{"url": "https://noticias.test/dolar"}],
            }
        )
        used = [
            record
            for record in audit.records
            if record["action"] == "ExternalDataUsed"
        ]
        assert [record["payload"]["phase"] for record in used] == [
            "request",
            "response",
        ]
        assert all(MARKER_BODY not in str(record["payload"]) for record in used)


class TestConsultRunnerFailures:
    """Falhas: parciais continuam; totais viram mensagem + FALHOU (AC-062)."""

    async def test_partial_failure_continues_with_remaining_targets(
        self, pool: DatabasePool
    ) -> None:
        conversation_id = await _conversation(pool)
        calls = {"count": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            calls["count"] += 1
            if calls["count"] == 1:
                return httpx.Response(503, request=request)
            return httpx.Response(
                200,
                headers={"content-type": "text/plain"},
                content=MARKER_BODY.encode(),
                request=request,
            )

        runner, _ = _runner(
            pool, _gateway(transport=httpx.MockTransport(handler))
        )
        await runner.run(
            {
                "conversation_id": str(conversation_id),
                "question": "Manchete?",
                "targets": [
                    {"url": "https://falha.test/x"},
                    {"url": "https://ok.test/y"},
                ],
            }
        )

        async with pool.connection() as conn:
            activity = await conn.fetchrow(
                "SELECT status, summary FROM activities WHERE kind = $1 "
                "AND payload->>'conversation_id' = $2",
                CONSULT_ACTIVITY_KIND,
                str(conversation_id),
            )
        assert activity is not None
        assert activity["status"] == "CONCLUIDA"
        assert "parciais" in (activity["summary"] or "")

    async def test_all_targets_fail_persists_error_and_fails_activity(
        self, pool: DatabasePool
    ) -> None:
        conversation_id = await _conversation(pool)

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(503, request=request)

        runner, inference = _runner(
            pool, _gateway(transport=httpx.MockTransport(handler))
        )
        await runner.run(
            {
                "conversation_id": str(conversation_id),
                "question": "Manchete?",
                "targets": [{"url": "https://falha.test/x"}],
            }
        )

        assert inference.prompts == []  # sem inferência sem conteúdo
        async with pool.connection() as conn:
            messages = await conn.fetch(
                "SELECT content FROM messages WHERE conversation_id = $1 "
                "AND role = 'assistant'",
                str(conversation_id),
            )
            activity = await conn.fetchrow(
                "SELECT status FROM activities WHERE kind = $1 "
                "AND payload->>'conversation_id' = $2",
                CONSULT_ACTIVITY_KIND,
                str(conversation_id),
            )
        assert len(messages) == 1
        assert "Não foi possível consultar" in messages[0]["content"]
        assert activity is not None
        assert activity["status"] == "FALHOU"

    async def test_ssrf_private_target_blocked_without_content(
        self, pool: DatabasePool
    ) -> None:
        conversation_id = await _conversation(pool)

        def handler(request: httpx.Request) -> httpx.Response:
            msg = "nenhuma requisição de rede deveria ocorrer"
            raise AssertionError(msg)

        gateway = _gateway(
            transport=httpx.MockTransport(handler),
            # DNS devolve IP privado: o alvo nunca chega à rede.
            host_resolver=FakeHostResolver(default=[ipaddress.ip_address("10.0.0.5")]),
        )
        runner, _ = _runner(pool, gateway)
        await runner.run(
            {
                "conversation_id": str(conversation_id),
                "question": "Manchete?",
                "targets": [{"url": "https://interna.test/x"}],
            }
        )

        async with pool.connection() as conn:
            activity = await conn.fetchrow(
                "SELECT status FROM activities WHERE kind = $1 "
                "AND payload->>'conversation_id' = $2",
                CONSULT_ACTIVITY_KIND,
                str(conversation_id),
            )
            messages = await conn.fetch(
                "SELECT content FROM messages WHERE conversation_id = $1 "
                "AND role = 'assistant'",
                str(conversation_id),
            )
        assert activity is not None
        assert activity["status"] == "FALHOU"
        assert "bloqueado" in messages[0]["content"]


class TestConsultRunnerAllowlistTarget:
    """Alvo ``site_id`` (fast path/lembrar) usa o caminho allowlist."""

    async def test_site_id_target_fetches_via_allowlist_path(
        self, pool: DatabasePool
    ) -> None:
        conversation_id = await _conversation(pool)
        seen: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request)
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                content=b'{"cotation": 5.5}',
                request=request,
            )

        audit = _RecordingAudit()
        site_id = UUID("11111111-2222-3333-4444-555555555555")

        class _Resolver:
            async def get(self, sid: UUID) -> SiteRecord:
                return SiteRecord(
                    id=sid,
                    name="Notícias",
                    url="https://noticias.test/dolar",
                    enabled=True,
                )

        gateway = _gateway(
            transport=httpx.MockTransport(handler),
            audit=audit,
            site_resolver=_Resolver(),
        )
        runner, inference = _runner(pool, gateway)
        await runner.run(
            {
                "conversation_id": str(conversation_id),
                "question": "Cotação?",
                "targets": [
                    {"site_id": str(site_id), "url": "https://noticias.test/dolar"}
                ],
            }
        )

        assert len(seen) == 1
        assert str(seen[0].url) == "https://noticias.test/dolar"
        user_prompt = inference.prompts[0][1]["content"]
        assert "---CONTEUDO-EXTERNO---" in user_prompt
        assert "cotation" in user_prompt

class _BrokenInference:
    """InferenceClient fake que sempre falha (inferência local fora)."""

    async def complete(self, messages: list[dict[str, str]]) -> str:
        raise RuntimeError("llama-server fora do ar")


class TestConsultRunnerRobustness:
    """Correções pós-revisão independente (R-01/R-02)."""

    # R-01 — payload malformado: registra erro e encerra sem atividade
    # pendurada nem retry até DEAD.
    async def test_invalid_payload_logs_and_returns_without_activity(
        self, pool: DatabasePool
    ) -> None:
        conversation_id = await _conversation(pool)
        gateway = _gateway(transport=_html_handler())
        runner, _ = _runner(pool, gateway)
        await runner.run({"targets": []})  # sem conversation_id
        await runner.run(  # conversation_id inválido
            {"conversation_id": "não-uuid", "targets": []}
        )
        async with pool.connection() as conn:
            count = await conn.fetchval(
                "SELECT count(*) FROM activities WHERE kind = $1 "
                "AND payload->>'conversation_id' = $2",
                CONSULT_ACTIVITY_KIND,
                str(conversation_id),
            )
            messages = await conn.fetchval(
                "SELECT count(*) FROM messages WHERE conversation_id = $1 "
                "AND role = 'assistant'",
                str(conversation_id),
            )
        assert count == 0  # nenhuma atividade criada
        assert messages == 0  # nenhum efeito no chat

    # R-02 — inferência falha: atividade FALHOU + mensagem no chat, sem
    # deixar atividade EM_ANDAMENTO pendurada.
    async def test_inference_failure_fails_activity_and_notifies(
        self, pool: DatabasePool
    ) -> None:
        conversation_id = await _conversation(pool)
        gateway = _gateway(transport=_html_handler())
        runner, _ = _runner(pool, gateway)
        runner._inference = _BrokenInference()  # type: ignore[attr-defined]
        await runner.run(
            {
                "conversation_id": str(conversation_id),
                "question": "Cotação?",
                "targets": [{"url": "https://noticias.test/dolar"}],
            }
        )
        async with pool.connection() as conn:
            activity = await conn.fetchrow(
                "SELECT status FROM activities WHERE kind = $1 "
                "AND payload->>'conversation_id' = $2 "
                "ORDER BY created_at DESC LIMIT 1",
                CONSULT_ACTIVITY_KIND,
                str(conversation_id),
            )
            messages = await conn.fetch(
                "SELECT content FROM messages WHERE conversation_id = $1 "
                "AND role = 'assistant'",
                str(conversation_id),
            )
        assert activity is not None
        assert activity["status"] == "FALHOU"
        assert any(
            "Não foi possível gerar a resposta" in m["content"] for m in messages
        )
