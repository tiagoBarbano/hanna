"""Serviço de chat: transporte SSE e execução do turno do assistente.

``ChatService.event_stream`` faz o tailer do banco (fonte de verdade — plano
§2.10: SSE é transporte descartável, mensagens persistem) emitindo eventos
``message`` e ``activity`` para ``GET /conversations/{id}/events`` (REQ-002).

``AssistantTurnRunner`` executa o job ``assistant_turn`` no worker: monta o
contexto (histórico + memória), gera a resposta exclusivamente pelo
``InferenceClient`` local (REQ-003/RN-009) e persiste a mensagem do assistente
com guarda de idempotência (reexecução de job não duplica mensagem).
"""

# SDD: REQ-002, REQ-003, REQ-004, RN-009, AC-002, AC-003, AC-004
# SDD: REQ-040, RN-023 (enfileiramento da detecção de propostas — chat-que-age)
# SDD: REQ-075, RN-033 (modelo da conversa via resolver — fallback padrão)
import asyncio
import json
import time
from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID

from hanna.features.activities.service import ActivityService
from hanna.features.chat.proposals import CHAT_PROPOSAL_DETECT_JOB
from hanna.features.chat.repository import (
    INITIAL_CURSOR_ID,
    INITIAL_CURSOR_TS,
    ConversationEventRepository,
)
from hanna.features.conversations.service import (
    TURN_ACTIVITY_KIND,
    ConversationService,
)
from hanna.features.jobs.service import JobService
from hanna.features.permissions.repository import ToolRepository
from hanna.inference.client import (
    InferenceClient,
    InferenceError,
    InferenceUsage,
)
from hanna.inference.factory import ConversationModelResolver
from hanna.shared.db import DatabasePool
from hanna.shared.exceptions import NotFoundError
from hanna.shared.logging import get_logger

logger = get_logger(__name__)

#: Quantos ticks do poller sem novidade até enviar heartbeat SSE.
HEARTBEAT_TICKS = 15


class ChatService:
    """Tailer SSE da conversa (mensagens + eventos de atividade)."""

    def __init__(
        self,
        repository: ConversationEventRepository,
        conversations: ConversationService,
        *,
        poll_interval_seconds: float = 0.4,
    ) -> None:
        self._repository = repository
        self._conversations = conversations
        self._poll_interval = poll_interval_seconds

    async def authorize(self, *, conversation_id: UUID, user_id: UUID) -> None:
        """Valida posse da conversa pelo usuário autenticado (404 se não é dele)."""
        conversation = await self._conversations.get_conversation(conversation_id)
        if conversation.user_id != user_id:
            raise NotFoundError("Conversation not found", code="conversation_not_found")

    async def event_stream(self, *, conversation_id: UUID) -> AsyncIterator[str]:
        """Gera o stream SSE da conversa até o cliente desconectar.

        Cursor ``(created_at, id)`` por tabela; em cada tick emite mensagens
        e eventos de atividade novos e, sem novidade por ``HEARTBEAT_TICKS``
        ticks, um comentário heartbeat para manter a conexão viva.
        """
        yield _sse_event("connected", {"conversation_id": str(conversation_id)})
        message_ts, message_id = INITIAL_CURSOR_TS, INITIAL_CURSOR_ID
        activity_ts, activity_id = INITIAL_CURSOR_TS, INITIAL_CURSOR_ID
        quiet_ticks = 0
        while True:
            produced = False
            for message in await self._repository.poll_messages(
                conversation_id, after_ts=message_ts, after_id=message_id
            ):
                message_ts, message_id = message.created_at, message.id
                produced = True
                yield _sse_event(
                    "message",
                    {
                        "id": str(message.id),
                        "role": message.role,
                        "content": message.content,
                        "created_at": message.created_at.isoformat(),
                        "metrics": message.metrics,
                    },
                )
            for event in await self._repository.poll_activity_events(
                conversation_id, after_ts=activity_ts, after_id=activity_id
            ):
                activity_ts, activity_id = event.created_at, event.id
                produced = True
                yield _sse_event(
                    "activity",
                    {
                        "id": str(event.id),
                        "activity_id": str(event.activity_id),
                        "event_type": event.event_type,
                        "payload": event.payload,
                        "created_at": event.created_at.isoformat(),
                    },
                )
            if produced:
                quiet_ticks = 0
            else:
                quiet_ticks += 1
                if quiet_ticks >= HEARTBEAT_TICKS:
                    quiet_ticks = 0
                    yield ": heartbeat\n\n"
            await asyncio.sleep(self._poll_interval)


class AssistantTurnRunner:
    """Handler do job ``assistant_turn`` (registrado no worker — passo 7).

    Fluxo: contexto (histórico + memória) → geração local via
    ``InferenceClient`` (stream agregado; TTFT medido para RN-010) →
    persistência atômica da mensagem do assistente → registro de atividade
    → enfileiramento da detecção de propostas (``chat_proposal_detect``,
    idempotente por mensagem — RN-023: fora do streaming do turno).
    """

    def __init__(
        self,
        pool: DatabasePool,
        conversations: ConversationService,
        inference: InferenceClient,
        activity_service: ActivityService,
        job_service: JobService | None = None,
        model_resolver: ConversationModelResolver | None = None,
    ) -> None:
        self._pool = pool
        self._conversations = conversations
        self._inference = inference
        self._activities = activity_service
        self._jobs = job_service
        # RN-033: quando presente, o modelo da conversa é resolvido por
        # turno (fallback ao padrão — REQ-075); ausente, mantém o cliente
        # de ambiente (composição sem registry).
        self._model_resolver = model_resolver

    async def _resolve_client(
        self, conversation_id: UUID
    ) -> InferenceClient:
        """Cliente do modelo da conversa (RN-033) ou o de ambiente."""
        if self._model_resolver is not None:
            return await self._model_resolver.client_for_conversation(
                conversation_id
            )
        return self._inference

    async def _with_integration_note(
        self, prompt: list[dict[str, str]]
    ) -> list[dict[str, str]]:
        """Menciona integrações externas ativas no prompt do turno.

        O texto do assistente é gerado de forma independente da detecção de
        propostas (job separado — RN-023): sem esta nota, o modelo nega
        acesso a serviços que o sistema vai buscar via conectores MCP logo
        em seguida e chega a pedir credenciais no chat (que persistem —
        observado na validação em uso). A nota lista os nomes das
        ferramentas externas habilitadas; sem ferramentas ativas o prompt
        não muda. Best-effort: falha na consulta não derruba o turno.
        """
        try:
            external = await ToolRepository(self._pool).list_external_tools()
        except Exception:
            logger.warning(
                "assistant_turn_integration_note_failed", exc_info=True
            )
            return prompt
        if not external:
            return prompt
        names = ", ".join(item.tool.name for item in external)
        note = {
            "role": "system",
            "content": (
                "O sistema possui integrações externas ativas (conectores "
                "MCP) que podem ser acionadas automaticamente em nome do "
                f"usuário: {names}. Quando o usuário pedir dados que uma "
                "dessas integrações atende, o sistema buscará os dados "
                "sozinho e o resultado será anexado à conversa. Nesses "
                "casos, NÃO diga que não tem acesso a esses serviços e NÃO "
                "peça credenciais, tokens ou senhas ao usuário no chat."
            ),
        }
        if not prompt:
            return [note]
        return [prompt[0], note, *prompt[1:]]

    async def run(self, payload: dict[str, Any]) -> None:
        """Executa um turno; levanta exceção em falha (retry/DEAD via JobService)."""
        conversation_id = UUID(str(payload["conversation_id"]))
        turn_id = str(payload.get("turn_id", ""))
        user_message_id = payload.get("user_message_id")

        context = await self._conversations.build_context(
            conversation_id=conversation_id
        )
        prompt = context.to_prompt_messages()
        prompt = await self._with_integration_note(prompt)

        started = time.monotonic()
        ttft_seconds: float | None = None
        chunks: list[str] = []
        usage: InferenceUsage | None = None
        client = await self._resolve_client(conversation_id)
        async for chunk in client.stream(prompt):
            if chunk.usage is not None:
                usage = chunk.usage
                continue
            if chunk.text is None:
                continue
            if ttft_seconds is None:
                ttft_seconds = time.monotonic() - started
            chunks.append(chunk.text)
        content = "".join(chunks).strip()
        if not content:
            raise InferenceError("Geração vazia do servidor de inferência local")
        elapsed = max(time.monotonic() - started, 1e-9)
        metrics: dict[str, Any] = {
            "turn_id": turn_id,
            "ttft_seconds": round(ttft_seconds or 0.0, 3),
            "elapsed_seconds": round(elapsed, 3),
            "characters": len(content),
            "context_messages": len(prompt),
            "memories_used": len(context.memories),
        }
        # Métricas de geração expostas na mensagem (chat) e no histórico.
        message_metrics: dict[str, Any] = {
            key: metrics[key]
            for key in ("ttft_seconds", "elapsed_seconds", "characters")
        }
        if usage is not None:
            if usage.completion_tokens is not None:
                metrics["completion_tokens"] = usage.completion_tokens
                message_metrics["completion_tokens"] = usage.completion_tokens
            tokens_per_second = _tokens_per_second(usage, elapsed, ttft_seconds)
            if tokens_per_second is not None:
                metrics["tokens_per_second"] = tokens_per_second
                message_metrics["tokens_per_second"] = tokens_per_second

        message = await self._conversations.persist_assistant_message(
            conversation_id=conversation_id,
            content=content,
            after_user_message_id=(
                UUID(str(user_message_id)) if user_message_id else None
            ),
            metrics=message_metrics,
        )
        if message is None:
            logger.info("assistant_turn_duplicate_skipped", **metrics)
            return

        await self._record_activity(
            conversation_id=conversation_id,
            turn_id=turn_id,
            metrics=metrics,
            summary=f"Turno do assistente {turn_id} concluído",
        )
        if self._jobs is not None:
            # Detecção de propostas fora do streaming (RN-023): job
            # assíncrono idempotente por mensagem do assistente.
            await self._jobs.enqueue(
                kind=CHAT_PROPOSAL_DETECT_JOB,
                payload={
                    "conversation_id": str(conversation_id),
                    "assistant_message_id": str(message.id),
                },
                idempotency_key=f"chat_proposal_detect:{message.id}",
            )
        logger.info("assistant_turn_done", **metrics)

    async def _record_activity(
        self,
        *,
        conversation_id: UUID,
        turn_id: str,
        metrics: dict[str, Any],
        summary: str,
    ) -> None:
        """Histórico do turno (mínimo do passo 7; API completa no passo 11)."""
        record = await self._activities.start(
            TURN_ACTIVITY_KIND,
            summary=summary,
            payload={
                "conversation_id": str(conversation_id),
                "turn_id": turn_id,
                **metrics,
            },
        )
        await self._activities.complete(
            record.activity.id,
            summary=(
                f"{summary} ({metrics['characters']} caracteres, "
                f"TTFT {metrics['ttft_seconds']}s)"
            ),
        )


def _tokens_per_second(
    usage: InferenceUsage, elapsed: float, ttft_seconds: float | None
) -> float | None:
    """Velocidade de geração (tokens/s) do turno.

    Usa a medida do próprio servidor (``timings.predicted_per_second``,
    llama.cpp); sem ela, deriva do tempo de decodificação do cliente
    (``elapsed - TTFT``) quando ``completion_tokens`` está disponível.
    """
    if usage.predicted_per_second is not None:
        return round(usage.predicted_per_second, 1)
    if usage.completion_tokens is None or ttft_seconds is None:
        return None
    decode_seconds = elapsed - ttft_seconds
    if decode_seconds <= 0:
        return None
    return round(usage.completion_tokens / decode_seconds, 1)


def _sse_event(event: str, data: dict[str, Any]) -> str:
    """Serializa um evento SSE (``event:`` + ``data:`` JSON)."""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
