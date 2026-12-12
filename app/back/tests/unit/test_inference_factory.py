"""Testes unitários da fábrica de clientes por modelo (Marco 6).

SDD: REQ-075, REQ-079, RN-033, RN-036, RNF-017, AC-089, AC-090

Cobrem o resolver (conversa → modelo, fallback ao padrão), o cache LRU
com fechamento na evicção, a invalidação por fingerprint (edição de
endpoint/chave) e o fail-closed de chave sem vault.
"""

# SDD: REQ-075, RN-033, RN-036, RNF-017
from datetime import UTC, datetime
from uuid import UUID, uuid4

import httpx
import pytest

from hanna.features.models.repository import ModelRecord
from hanna.inference.adapters import (
    AnthropicAdapter,
    InferenceError,
    OpenAICompatibleAdapter,
)
from hanna.inference.client import InferenceClient
from hanna.inference.factory import ModelClientFactory, adapter_for_protocol
from hanna.shared.vault import SecretVault

LOOPBACK_URL = "http://127.0.0.1:8080/v1"
CONV_ID = uuid4()


def _record(
    *,
    id: UUID | None = None,
    name: str = "modelo-padrao",
    base_url: str = LOOPBACK_URL,
    protocol: str = "openai_compatible",
    api_key_encrypted: str | None = None,
    is_default: bool = True,
) -> ModelRecord:
    now = datetime.now(UTC)
    return ModelRecord(
        id=id or uuid4(),
        name=name,
        display_name=name,
        protocol=protocol,
        provider="generic",
        base_url=base_url,
        api_key_encrypted=api_key_encrypted,
        github_token_encrypted=None,
        github_token_expires_at=None,
        is_default=is_default,
        created_at=now,
        updated_at=None,
    )


class FakeConn:
    """Conexão fake: devolve o ``model_id`` pré-definido da conversa."""

    def __init__(self, model_id: UUID | None) -> None:
        self._model_id = model_id

    async def fetchval(self, query: str, *args: object) -> UUID | None:
        assert "FROM conversations" in query
        return self._model_id


class FakePool:
    """Pool fake com o ``model_id`` da conversa sob controle."""

    def __init__(self, model_id: UUID | None) -> None:
        self._model_id = model_id

    def connection(self) -> object:
        pool = self

        class _Ctx:
            async def __aenter__(self) -> FakeConn:
                return FakeConn(pool._model_id)

            async def __aexit__(self, *args: object) -> None:
                return None

        return _Ctx()


class FakeRepo:
    """Repositório fake: registro único + padrão."""

    def __init__(self, record: ModelRecord) -> None:
        self.record = record
        self.get_calls: list[UUID] = []
        self.default_calls = 0

    async def get(self, model_id: UUID) -> ModelRecord | None:
        self.get_calls.append(model_id)
        return self.record if model_id == self.record.id else None

    async def get_default(self) -> ModelRecord | None:
        self.default_calls += 1
        return self.record if self.record.is_default else None


class ClosingClient(InferenceClient):
    """Cliente que registra ``aclose`` (evicção/shutdown — sem fd)."""

    closed = False  # lido por instância; gravado em ``self.closed``

    async def aclose(self) -> None:
        self.closed = True
        await super().aclose()


def _sse_handler(request: httpx.Request) -> httpx.Response:
    return httpx.Response(
        200,
        content=(
            b'data: {"choices":[{"delta":{"content":"ok"}}]}\n\n'
            b"data: [DONE]\n\n"
        ),
        headers={"Content-Type": "text/event-stream"},
    )


def _factory(
    record: ModelRecord,
    *,
    conversation_model_id: UUID | None = None,
    vault: SecretVault | None = None,
    max_clients: int = 32,
    built: list[InferenceClient] | None = None,
) -> ModelClientFactory:
    def client_factory(base_url: str, **kwargs: object) -> InferenceClient:
        client = ClosingClient(
            base_url,
            model=kwargs.get("model", "m"),
            max_retries=0,
            retry_base_seconds=0.0,
            transport=httpx.MockTransport(_sse_handler),
        )
        if built is not None:
            built.append(client)
        return client

    return ModelClientFactory(
        FakePool(conversation_model_id),  # type: ignore[arg-type]
        vault=vault
        or SecretVault(
            None,
            env_var="HANNA_MODELS_CREDENTIAL_KEY",
            label="credencial do modelo",
        ),
        max_clients=max_clients,
        repository=FakeRepo(record),  # type: ignore[arg-type]
        client_factory=client_factory,
    )


class TestResolver:
    """Resolução conversa → modelo com fallback ao padrão (REQ-075)."""

    async def test_conversation_without_selection_uses_default(self) -> None:
        record = _record(name="padrao")
        factory = _factory(record, conversation_model_id=None)
        client = await factory.client_for_conversation(CONV_ID)
        assert isinstance(client, InferenceClient)
        assert client.model == "padrao"

    async def test_conversation_with_selection_uses_selected_model(self) -> None:
        record = _record(name="selecionado", is_default=False)
        factory = _factory(record, conversation_model_id=record.id)
        client = await factory.client_for_conversation(CONV_ID)
        assert client.model == "selecionado"

    async def test_missing_selection_and_no_default_raises_clear_error(self) -> None:
        record = _record(is_default=False)
        factory = _factory(record, conversation_model_id=None)
        with pytest.raises(InferenceError) as excinfo:
            await factory.client_for_conversation(CONV_ID)
        assert "/models" in str(excinfo.value)

    async def test_dangling_selection_falls_back_to_default(self) -> None:
        # Seleção aponta para linha inexistente → padrão (defensivo).
        record = _record(name="padrao")
        factory = _factory(record, conversation_model_id=uuid4())
        client = await factory.client_for_conversation(CONV_ID)
        assert client.model == "padrao"


class TestCacheAndInvalidation:
    """LRU + invalidação por fingerprint (edição/remoção)."""

    async def test_same_record_reuses_cached_client(self) -> None:
        record = _record()
        built: list[InferenceClient] = []
        factory = _factory(record, built=built)
        first = await factory.client_for_conversation(CONV_ID)
        second = await factory.client_for_conversation(CONV_ID)
        assert first is second
        assert len(built) == 1

    async def test_lru_eviction_closes_evicted_client(self) -> None:
        base = _record(name="m0")
        records = [
            _record(name=f"m{i}", is_default=(i == 0)) for i in range(3)
        ]
        built: list[ClosingClient] = []

        def client_factory(base_url: str, **kwargs: object) -> InferenceClient:
            client = ClosingClient(
                base_url,
                model=kwargs.get("model", "m"),
                max_retries=0,
                retry_base_seconds=0.0,
                transport=httpx.MockTransport(_sse_handler),
            )
            built.append(client)
            return client

        factory = ModelClientFactory(
            FakePool(None),  # type: ignore[arg-type]
            vault=SecretVault(
                None,
                env_var="HANNA_MODELS_CREDENTIAL_KEY",
                label="credencial do modelo",
            ),
            max_clients=2,
            repository=FakeRepo(base),  # type: ignore[arg-type]
            client_factory=client_factory,
        )
        # Três modelos distintos (o repo fake devolve o mesmo registro;
        # variamos via cache key direta para exercitar o LRU).
        for i in range(3):
            rec = records[i]
            await factory._client_for_record(rec)  # noqa: SLF001
        assert len(built) == 3
        # O mais antigo foi evictado e fechado.
        assert built[0].closed is True
        assert built[1].closed is False
        await factory.aclose()

    async def test_edit_changes_fingerprint_new_client_old_closed(
        self,
    ) -> None:
        record = _record(name="m", base_url=LOOPBACK_URL)
        built: list[ClosingClient] = []

        def client_factory(base_url: str, **kwargs: object) -> InferenceClient:
            client = ClosingClient(
                base_url,
                model=kwargs.get("model", "m"),
                max_retries=0,
                retry_base_seconds=0.0,
                transport=httpx.MockTransport(_sse_handler),
            )
            built.append(client)
            return client

        factory = ModelClientFactory(
            FakePool(None),  # type: ignore[arg-type]
            vault=SecretVault(
                None,
                env_var="HANNA_MODELS_CREDENTIAL_KEY",
                label="credencial do modelo",
            ),
            repository=FakeRepo(record),  # type: ignore[arg-type]
            client_factory=client_factory,
        )
        await factory._client_for_record(record)  # noqa: SLF001
        # Edição: endpoint alterado → fingerprint divergente.
        edited = _record(
            id=record.id,
            name="m",
            base_url="http://127.0.0.1:9090/v1",
        )
        await factory._client_for_record(edited)  # noqa: SLF001
        assert len(built) == 2
        assert built[0].closed is True  # cliente antigo invalidado
        await factory.aclose()


class TestFailClosedAndAdapters:
    """RNF-017 (chave sem vault) e mapeamento protocolo → adaptador."""

    async def test_key_without_vault_is_fail_closed(self) -> None:
        record = _record(api_key_encrypted="alguma-coisa")
        factory = _factory(record)  # vault sem chave (indisponível)
        with pytest.raises(InferenceError) as excinfo:
            await factory.client_for_conversation(CONV_ID)
        assert "HANNA_MODELS_CREDENTIAL_KEY" in str(excinfo.value)

    def test_adapter_selection_by_protocol(self) -> None:
        assert isinstance(
            adapter_for_protocol("anthropic"), AnthropicAdapter
        )
        assert isinstance(
            adapter_for_protocol("openai_compatible"), OpenAICompatibleAdapter
        )
        # Protocolos desconhecidos caem no OpenAI-compatible (default).
        assert isinstance(adapter_for_protocol("outro"), OpenAICompatibleAdapter)
