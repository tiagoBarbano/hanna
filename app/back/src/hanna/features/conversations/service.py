"""Serviço de conversas (REQ-002/004, plano §1.2/§4.5).

Conversas/mensagens, montagem de contexto (histórico + memória recuperada
por embeddings) e enfileiramento do turno do assistente via ``JobService``
(outbox transacional: mensagem + job na MESMA transação — plano §2.2).
"""

# SDD: REQ-002, REQ-004, AC-002, AC-004
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID, uuid4

from hanna.features.conversations.repository import (
    Conversation,
    ConversationRepository,
    Message,
    MessageRepository,
)
from hanna.features.jobs.service import JobService
from hanna.features.memory.repository import ScoredMemory
from hanna.features.memory.service import MemoryService
from hanna.inference.client import SYSTEM_PROMPT
from hanna.shared.db import DatabasePool
from hanna.shared.events import InProcessEventBus
from hanna.shared.exceptions import NotFoundError
from hanna.shared.logging import get_logger

logger = get_logger(__name__)

#: Kind do job de turno do assistente (handler no worker — passo 7).
ASSISTANT_TURN_JOB_KIND = "assistant_turn"

#: Kind da atividade de histórico de cada turno de chat (mínimo do passo 7).
TURN_ACTIVITY_KIND = "turno_chat"


@dataclass(frozen=True)
class TurnContext:
    """Contexto montado para um turno: histórico + memórias recuperadas."""

    history: list[Message] = field(default_factory=list)
    memories: list[ScoredMemory] = field(default_factory=list)

    def to_prompt_messages(self) -> list[dict[str, str]]:
        """Converte o contexto em mensagens OpenAI-compatible.

        Returns:
            Sistema (com memórias recuperadas) + histórico em ordem
            cronológica (REQ-004: recuperação de informações anteriores).
        """
        messages: list[dict[str, str]] = [{"role": "system", "content": SYSTEM_PROMPT}]
        if self.memories:
            memory_lines = [
                f"- [{item.memory.kind}] {item.memory.content}"
                for item in self.memories
            ]
            memories_block = (
                "Memórias relevantes recuperadas do usuário:\n"
                + "\n".join(memory_lines)
            )
            messages.append(
                {
                    "role": "system",
                    "content": memories_block,
                }
            )
        for message in self.history:
            # Placeholder de turno em geração (conteúdo vazio) não entra no
            # prompt — só mensagens reais.
            if not message.content.strip():
                continue
            messages.append({"role": message.role, "content": message.content})
        return messages


class ConversationService:
    """Conversas, mensagens, contexto e enfileiramento de turnos."""

    def __init__(
        self,
        pool: DatabasePool,
        conversations: ConversationRepository,
        messages: MessageRepository,
        job_service: JobService,
        memory_service: MemoryService | None = None,
        *,
        context_messages: int = 20,
        memory_limit: int = 5,
        event_bus: InProcessEventBus | None = None,
    ) -> None:
        self._pool = pool
        self._conversations = conversations
        self._messages = messages
        self._jobs = job_service
        self._memories = memory_service
        self._context_messages = context_messages
        self._memory_limit = memory_limit
        self._events = event_bus

    async def create_conversation(
        self, *, user_id: UUID, title: str = ""
    ) -> Conversation:
        """Cria uma conversa para o usuário single-user."""
        conversation = await self._conversations.create(user_id=user_id, title=title)
        logger.info("conversation_created", conversation_id=str(conversation.id))
        return conversation

    async def list_conversations(
        self, *, user_id: UUID, limit: int = 50, offset: int = 0
    ) -> tuple[list[Conversation], int]:
        """Lista conversas do usuário paginadas."""
        return await self._conversations.list_for_user(
            user_id, limit=limit, offset=offset
        )

    async def get_conversation(self, conversation_id: UUID) -> Conversation:
        """Retorna a conversa; 404 se não existe."""
        conversation = await self._conversations.find_by_id(conversation_id)
        if conversation is None:
            raise NotFoundError("Conversation not found", code="conversation_not_found")
        return conversation

    async def delete_conversation(self, conversation_id: UUID) -> bool:
        """Exclui conversa e mensagens (cascata V003)."""
        deleted = await self._conversations.delete(conversation_id)
        if deleted:
            logger.info("conversation_deleted", conversation_id=str(conversation_id))
        return deleted

    async def list_messages(
        self, conversation_id: UUID, *, limit: int | None = None
    ) -> list[Message]:
        """Lista mensagens da conversa (ordem cronológica)."""
        await self.get_conversation(conversation_id)
        return await self._messages.list_by_conversation(conversation_id, limit=limit)

    async def rename_conversation(
        self, *, conversation_id: UUID, user_id: UUID, title: str
    ) -> Conversation:
        """Renomeia uma conversa do usuário (título manual na interface)."""
        conversation = await self.get_conversation(conversation_id)
        if conversation.user_id != user_id:
            raise NotFoundError("Conversation not found", code="conversation_not_found")
        updated = await self._conversations.set_title(conversation_id, title)
        if not updated:
            raise NotFoundError("Conversation not found", code="conversation_not_found")
        logger.info("conversation_renamed", conversation_id=str(conversation_id))
        renamed = await self._conversations.find_by_id(conversation_id)
        assert renamed is not None  # recém-validada acima; refetch traz o título novo
        return renamed

    async def send_user_message(
        self, *, conversation_id: UUID, user_id: UUID, content: str
    ) -> Message:
        """Persiste a mensagem do usuário e enfileira o turno do assistente.

        A mensagem e o job ``assistant_turn`` são criados na MESMA transação
        (outbox — plano §2.2): nunca há mensagem sem turno enfileirado nem
        vice-versa. O worker executa o turno e entrega a resposta.
        """
        conversation = await self.get_conversation(conversation_id)
        if conversation.user_id != user_id:
            raise NotFoundError("Conversation not found", code="conversation_not_found")
        turn_id = uuid4()
        async with self._pool.transaction() as conn:
            message = await self._messages.create(
                conn,
                conversation_id=conversation_id,
                role="user",
                content=content,
            )
            await self._conversations.touch(conversation_id, conn=conn)
            if conversation.title == "":
                # Título automático: primeira mensagem vira título da conversa.
                await self._conversations.set_title(
                    conversation_id, _suggest_title(content), conn=conn
                )
            await self._jobs.enqueue_in(
                conn,
                kind=ASSISTANT_TURN_JOB_KIND,
                payload={
                    "conversation_id": str(conversation_id),
                    "turn_id": str(turn_id),
                    "user_message_id": str(message.id),
                },
                idempotency_key=f"assistant-turn:{turn_id}",
            )
        await self._emit(
            "MessageReceived",
            {
                "conversation_id": str(conversation_id),
                "message_id": str(message.id),
                "turn_id": str(turn_id),
            },
        )
        logger.info(
            "user_message_received",
            conversation_id=str(conversation_id),
            message_id=str(message.id),
            turn_id=str(turn_id),
        )
        return message

    async def persist_assistant_message(
        self,
        *,
        conversation_id: UUID,
        content: str,
        after_user_message_id: UUID | None = None,
        metrics: dict[str, Any] | None = None,
    ) -> Message | None:
        """Persiste a resposta do assistente (mensagem + ``updated_at`` juntos).

        Args:
            conversation_id: Conversa alvo.
            content: Texto gerado pelo servidor de inferência local.
            after_user_message_id: Quando informado, a gravação é suprimida se
                já existir mensagem do assistente posterior a ela — guarda de
                idempotência para reexecução do job ``assistant_turn`` (retry
                após commit não duplica mensagem).
            metrics: Métricas de geração do turno (tokens/s, TTFT etc.),
                exibidas no chat; ``None`` quando o servidor não reportou.

        Returns:
            A mensagem criada ou ``None`` quando a resposta já existia.
        """
        async with self._pool.transaction() as conn:
            if after_user_message_id is not None:
                existing = await conn.fetchval(
                    "SELECT 1 FROM messages "
                    "WHERE conversation_id = $1 AND role = 'assistant' "
                    "AND created_at >= ("
                    "  SELECT created_at FROM messages WHERE id = $2"
                    ") LIMIT 1",
                    conversation_id,
                    after_user_message_id,
                )
                if existing:
                    return None
            message = await self._messages.create(
                conn,
                conversation_id=conversation_id,
                role="assistant",
                content=content,
                metrics=metrics,
            )
            await self._conversations.touch(conversation_id, conn=conn)
        return message

    async def build_context(self, *, conversation_id: UUID) -> TurnContext:
        """Monta o contexto de um turno: histórico + memória recuperada.

        REQ-004: recupera informações anteriores da conversa; REQ-005: a
        memória aplicável é recuperada por busca semântica (embeddings
        locais) a partir da última mensagem do usuário.
        """
        history = await self._messages.list_by_conversation(
            conversation_id, limit=self._context_messages
        )
        memories: list[ScoredMemory] = []
        if self._memories is not None and self._memory_limit > 0:
            query = _last_user_content(history)
            if query:
                conversation = await self._conversations.find_by_id(conversation_id)
                if conversation is not None:
                    memories = await self._memories.search(
                        user_id=conversation.user_id,
                        query=query,
                        limit=self._memory_limit,
                    )
        return TurnContext(history=history, memories=memories)

    async def _emit(self, event_type: str, payload: dict[str, Any]) -> None:
        if self._events is not None:
            await self._events.publish(event_type, payload)


def _last_user_content(history: list[Message]) -> str | None:
    """Último conteúdo de mensagem do usuário no histórico (consulta de busca)."""
    for message in reversed(history):
        if message.role == "user" and message.content.strip():
            return message.content
    return None


#: Tamanho máximo do título automático (título manual aceita até 300).
_AUTO_TITLE_MAX = 60


def _suggest_title(content: str) -> str:
    """Título automático a partir da primeira mensagem do usuário.

    Usa a primeira linha não vazia, compacta espaços e trunca com reticências.
    """
    for line in content.splitlines():
        line = " ".join(line.split())
        if line:
            return line[:_AUTO_TITLE_MAX].rstrip() + (
                "…" if len(line) > _AUTO_TITLE_MAX else ""
            )
    return content.strip()[:_AUTO_TITLE_MAX]
