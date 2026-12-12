"""Fábrica de clientes de inferência por modelo do registry (RN-033).

Resolve ``conversa → ModelRecord → ProtocolAdapter → InferenceClient`` com:

- **fallback ao padrão** (REQ-075): conversas sem seleção (incluindo as
  existentes, com ``model_id IS NULL``) resolvem para o modelo padrão;
- **cache LRU** (~32 clientes) chaveado por
  ``(model_id, protocol, base_url, fingerprint da chave)`` — a chave nunca
  é armazenada, apenas seu hash;
- **invalidação na edição**: a resolução relê a linha do modelo a cada
  turno; fingerprint divergente (endpoint/chave alterados) evicta e fecha
  o cliente antigo antes de criar o novo;
- **remoção**: conversas são realocadas para o padrão na mesma transação
  (RN-032), então a resolução deixa de apontar para o modelo removido; o
  cliente órfão fica limitado pelo LRU e é fechado na evicção/shutdown
  (sem vazamento de fd);
- **RN-033**: o mesmo resolver alimenta o turno
  (:class:`~hanna.features.chat.service.AssistantTurnRunner`), a detecção
  de propostas (:class:`~hanna.features.chat.proposals.ProposalDetector`)
  e o runner de consulta
  (:class:`~hanna.features.chat.consult_runner.ConsultRunner`);
- **fail-closed RNF-017**: modelo com chave salva e vault indisponível
  levanta erro claro (sem texto claro nem fallback silencioso).

O adaptador é escolhido pelo ``protocol`` do modelo (RN-036).
"""

# SDD: REQ-075, REQ-079, RN-032, RN-033, RN-036, RNF-017, AC-089, AC-090
import hashlib
from collections import OrderedDict
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Protocol
from uuid import UUID

from hanna.features.models.repository import ModelRecord, ModelRepository
from hanna.inference.adapters import (
    AnthropicAdapter,
    InferenceError,
    OpenAICompatibleAdapter,
    ProtocolAdapter,
    TokenInvalidError,
)
from hanna.inference.client import InferenceClient
from hanna.shared.db import DatabasePool
from hanna.shared.logging import get_logger
from hanna.shared.vault import SecretVault

logger = get_logger(__name__)

#: Protocolo Anthropic (adaptador ``/v1/messages``); demais caem no
#: OpenAI-compatible (default local llama-server e afins).
PROTOCOL_ANTHROPIC = "anthropic"


def adapter_for_protocol(protocol: str) -> ProtocolAdapter:
    """Escolhe o adaptador pelo protocolo do modelo (RN-036)."""
    if protocol == PROTOCOL_ANTHROPIC:
        return AnthropicAdapter()
    return OpenAICompatibleAdapter()


class ConversationModelResolver(Protocol):
    """Resolução de cliente de inferência por conversa (RN-033).

    Implementado por :class:`ModelClientFactory`; os runners aceitam
    qualquer objeto com esta superfície (facilita testes).
    """

    async def client_for_conversation(self, conversation_id: UUID) -> InferenceClient:
        """Cliente resolvido para a conversa (padrão quando sem seleção)."""
        ...  # pragma: no cover - interface


class ModelClientFactory:
    """Fábrica LRU de clientes por modelo do registry (RN-033)."""

    def __init__(
        self,
        pool: DatabasePool,
        *,
        vault: SecretVault,
        allow_non_loopback: bool = False,
        timeout_seconds: float = 120.0,
        connect_timeout_seconds: float = 10.0,
        max_retries: int = 2,
        max_tokens: int = 512,
        retry_base_seconds: float = 0.5,
        max_clients: int = 32,
        repository: ModelRepository | None = None,
        client_factory: Callable[..., InferenceClient] = InferenceClient,
    ) -> None:
        self._pool = pool
        self._vault = vault
        self._allow_non_loopback = allow_non_loopback
        self._timeout = timeout_seconds
        self._connect_timeout = connect_timeout_seconds
        self._max_retries = max_retries
        self._max_tokens = max_tokens
        self._retry_base = retry_base_seconds
        self._max_clients = max_clients
        self._repo = repository or ModelRepository(pool)
        self._client_factory = client_factory
        #: LRU: chave → cliente (mais recente por último).
        self._cache: OrderedDict[tuple[str, str, str, str], InferenceClient] = (
            OrderedDict()
        )

    # ------------------------------------------------------------------ API

    async def client_for_conversation(
        self, conversation_id: UUID
    ) -> InferenceClient:
        """Resolve o cliente do modelo da conversa (fallback: padrão).

        Raises:
            InferenceError: nenhum modelo disponível (sem seleção e sem
                padrão — cadastre em ``/models``) ou chave salva sem vault
                (fail-closed RNF-017).
        """
        record = await self._resolve_record(conversation_id)
        return await self._client_for_record(record)

    async def aclose(self) -> None:
        """Fecha todos os clientes em cache (shutdown do worker)."""
        clients = list(self._cache.values())
        self._cache.clear()
        for client in clients:
            try:
                await client.aclose()
            except Exception:  # pragma: no cover - best effort no shutdown
                logger.warning("model_client_close_failed", exc_info=True)

    async def invalidate(self, model_id: UUID) -> None:
        """Fecha e remove clientes em cache de um modelo (edição/remoção)."""
        stale = [
            key
            for key in self._cache
            if key[0] == str(model_id)
        ]
        for key in stale:
            client = self._cache.pop(key)
            try:
                await client.aclose()
            except Exception:  # pragma: no cover - best effort
                logger.warning("model_client_close_failed", exc_info=True)

    # -------------------------------------------------------------- privados

    async def _resolve_record(self, conversation_id: UUID) -> ModelRecord:
        """Modelo da conversa; sem seleção (``model_id IS NULL``) → padrão.

        A linha é relida a cada turno (lookup por PK — custo desprezível)
        para que edições/remoções tenham efeito imediato no próximo turno.
        """
        async with self._pool.connection() as conn:
            model_id = await conn.fetchval(
                "SELECT model_id FROM conversations WHERE id = $1",
                conversation_id,
            )
        record: ModelRecord | None = None
        if model_id is not None:
            record = await self._repo.get(model_id)
        if record is None:
            # Seleção apontando para linha inexistente (não deve ocorrer —
            # FK da V015) ou conversa sem seleção: cai no padrão (REQ-075).
            record = await self._repo.get_default()
        if record is None:
            raise InferenceError(
                "Nenhum modelo de inferência disponível: cadastre um modelo "
                "em /models e marque um como padrão (REQ-075)."
            )
        return record

    async def _client_for_record(self, record: ModelRecord) -> InferenceClient:
        """Cliente cacheado do modelo (LRU + invalidação por fingerprint)."""
        credential = self._resolve_credential(record)
        key = _cache_key(record, credential)
        cached = self._cache.get(key)
        if cached is not None:
            self._cache.move_to_end(key)
            return cached
        # Invalidação na edição: entradas antigas do mesmo modelo (fingerprint
        # divergente — endpoint/chave alterados) são fechadas e removidas.
        await self._evict_stale(str(record.id), keep=key)
        client = self._client_factory(
            record.base_url,
            model=record.name,
            api_key=credential,
            adapter=adapter_for_protocol(record.protocol),
            timeout_seconds=self._timeout,
            connect_timeout_seconds=self._connect_timeout,
            max_retries=self._max_retries,
            max_tokens=self._max_tokens,
            retry_base_seconds=self._retry_base,
            allow_non_loopback=self._allow_non_loopback,
        )
        self._cache[key] = client
        while len(self._cache) > self._max_clients:
            _, evicted = self._cache.popitem(last=False)
            await self._close(evicted)
        return client

    def _resolve_credential(self, record: ModelRecord) -> str | None:
        """Credencial bearer do modelo (QA-003/RN-037).

        Modelos Copilot autenticam com o **token GitHub** vinculado à
        linha (criptografado, com expiração — RNF-019); demais modelos,
        com a chave de API. Token expirado localmente → erro claro
        orientando reconectar em ``/models`` (sem reautenticação
        silenciosa nem fallback — RN-037).
        """
        # SDD: REQ-080, RNF-019, RN-037, QA-003
        if record.github_token_encrypted is not None:
            if not self._vault.available:
                raise InferenceError(
                    "HANNA_MODELS_CREDENTIAL_KEY ausente: o modelo selecionado "
                    "possui token GitHub salvo e não é possível usá-lo "
                    "(fail-closed — RNF-019)."
                )
            if record.github_token_expires_at is not None and (
                record.github_token_expires_at <= datetime.now(UTC)
            ):
                raise TokenInvalidError(
                    "Token do GitHub expirado: reconecte-se em /models "
                    "(botão \"Conectar com GitHub\" do modelo Copilot — "
                    "RN-037)."
                )
            return self._vault.decrypt(record.github_token_encrypted)
        return self._decrypt_key(record)

    def _decrypt_key(self, record: ModelRecord) -> str | None:
        """Chave de API do modelo (fail-closed RNF-017 sem vault)."""
        if record.api_key_encrypted is None:
            return None
        if not self._vault.available:
            raise InferenceError(
                "HANNA_MODELS_CREDENTIAL_KEY ausente: o modelo selecionado "
                "possui chave de API salva e não é possível usá-la "
                "(fail-closed — RNF-017)."
            )
        return self._vault.decrypt(record.api_key_encrypted)

    async def _evict_stale(
        self, model_id: str, *, keep: tuple[str, str, str, str]
    ) -> None:
        for key in [k for k in self._cache if k[0] == model_id and k != keep]:
            client = self._cache.pop(key)
            await self._close(client)

    async def _close(self, client: InferenceClient) -> None:
        try:
            await client.aclose()
        except Exception:  # pragma: no cover - best effort
            logger.warning("model_client_close_failed", exc_info=True)


def _cache_key(record: ModelRecord, api_key: str | None) -> tuple[str, str, str, str]:
    """Chave de cache sem segredo: identidade + fingerprint da chave."""
    fingerprint = hashlib.sha256((api_key or "").encode()).hexdigest()
    return (str(record.id), record.protocol, record.base_url, fingerprint)


__all__ = [
    "PROTOCOL_ANTHROPIC",
    "ConversationModelResolver",
    "ModelClientFactory",
    "adapter_for_protocol",
]
