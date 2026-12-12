"""Testes do adaptador OpenAI-compatible (extração do Marco 4).

SDD: REQ-003, REQ-079, RN-009, RN-036, RN-037, RNF-019, QA-001, QO-001

Comportamento preservado frente ao ``InferenceClient`` vigente (testes
existentes verdes) + retificação QA-001: 401/403 de qualquer endpoint
compatível viram ``token_invalid`` sem vazar corpo/token do provedor.
"""

# SDD: RN-036, RN-037, QA-001, QO-001
from collections.abc import Callable

import httpx
import pytest

from hanna.inference.adapters.base import (
    InferenceError,
    TokenInvalidError,
)
from hanna.inference.adapters.openai_compatible import OpenAICompatibleAdapter
from hanna.inference.client import (
    InferenceClient,
    InferenceUsage,
    NonLoopbackEndpointError,
    StreamChunk,
    validate_loopback_url,
)

LOOPBACK_URL = "http://127.0.0.1:8080/v1"


def _client(
    handler: Callable[[httpx.Request], httpx.Response],
    **kwargs: object,
) -> tuple[InferenceClient, list[httpx.Request]]:
    requests: list[httpx.Request] = []

    def recording(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return handler(request)

    client = InferenceClient(
        LOOPBACK_URL,
        model="modelo-teste",
        max_retries=kwargs.pop("max_retries", 2),
        retry_base_seconds=0.0,
        transport=httpx.MockTransport(recording),
        **kwargs,
    )
    return client, requests


class TestAdapterContract:
    """Contrato do adaptador (payload, headers, parsing)."""

    def test_build_payload_openai_contract(self) -> None:
        adapter = OpenAICompatibleAdapter()
        payload = adapter.build_payload(
            "modelo", [{"role": "user", "content": "oi"}], stream=False
        )
        assert payload["model"] == "modelo"
        assert payload["messages"] == [{"role": "user", "content": "oi"}]
        assert payload["stream"] is False
        assert payload["max_tokens"] == 512
        assert "stream_options" not in payload

    def test_build_payload_stream_requests_usage(self) -> None:
        adapter = OpenAICompatibleAdapter()
        payload = adapter.build_payload(
            "modelo", [{"role": "user", "content": "oi"}], stream=True
        )
        assert payload["stream"] is True
        assert payload["stream_options"] == {"include_usage": True}

    def test_headers_bearer_when_api_key(self) -> None:
        adapter = OpenAICompatibleAdapter()
        assert adapter.headers("sk-teste") == {"Authorization": "Bearer sk-teste"}
        assert adapter.headers(None) == {}

    def test_path_and_error_mapping(self) -> None:
        adapter = OpenAICompatibleAdapter()
        assert adapter.path == "/chat/completions"
        err = adapter.map_error(400, "bad request")
        assert isinstance(err, InferenceError)
        assert not isinstance(err, TokenInvalidError)
        assert "bad request" in str(err)


class TestQAO001TokenInvalid:
    """QA-001/RN-037: 401/403 → ``token_invalid`` sem vazar segredo."""

    @pytest.mark.parametrize("status", [401, 403])
    async def test_401_403_become_token_invalid(self, status: int) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                status,
                json={"error": {"message": f"secret-token leak {status}"}},
            )

        client, _ = _client(handler)
        with pytest.raises(TokenInvalidError) as excinfo:
            await client.complete([{"role": "user", "content": "oi"}])
        # Código estável para o mapeamento RN-037 na camada de chat.
        assert excinfo.value.code == "token_invalid"
        # Mensagem clara orientando reconectar, sem corpo/token do provedor.
        assert "/models" in str(excinfo.value)
        assert "secret-token leak" not in str(excinfo.value)
        assert f"HTTP {status}" in str(excinfo.value)

    async def test_other_4xx_keep_body_truncated(self) -> None:
        """Demais 4xx preservam o comportamento vigente (corpo na msg)."""

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(422, text="context length exceeded")

        client, _ = _client(handler)
        with pytest.raises(InferenceError) as excinfo:
            await client.complete([{"role": "user", "content": "oi"}])
        assert not isinstance(excinfo.value, TokenInvalidError)
        assert "context length exceeded" in str(excinfo.value)


class TestBehaviourPreserved:
    """Comportamento idêntico ao ``InferenceClient`` vigente (QO-001)."""

    async def test_complete_via_facade(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {"message": {"role": "assistant", "content": "olá"}}
                    ]
                },
            )

        client, requests = _client(handler)
        content = await client.complete([{"role": "user", "content": "oi"}])
        assert content == "olá"
        assert requests[0].url.path == "/v1/chat/completions"

    async def test_stream_via_facade(self) -> None:
        sse_body = (
            b'data: {"choices":[{"delta":{"content":"Ol"}}]}\n\n'
            b'data: {"choices":[],"usage":{"completion_tokens":2,'
            b'"prompt_tokens":5}}\n\n'
            b"data: [DONE]\n\n"
        )

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200, content=sse_body, headers={"Content-Type": "text/event-stream"}
            )

        client, _ = _client(handler)
        chunks = [
            chunk
            async for chunk in client.stream([{"role": "user", "content": "oi"}])
        ]
        assert [c.text for c in chunks if c.text] == ["Ol"]
        usage = [c.usage for c in chunks if c.usage]
        assert usage[0].completion_tokens == 2

    async def test_5xx_retries_limited(self) -> None:
        attempts: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            attempts.append(request)
            return httpx.Response(503, text="unavailable")

        client, _ = _client(handler, max_retries=1)
        with pytest.raises(InferenceError):
            await client.complete([{"role": "user", "content": "oi"}])
        assert len(attempts) == 2  # 1 inicial + 1 retry

    async def test_reexports_from_client_module(self) -> None:
        # Importadores vigentes usam hanna.inference.client — os símbolos
        # continuam acessíveis por lá após a extração (QO-001).
        assert issubclass(NonLoopbackEndpointError, RuntimeError)
        assert InferenceUsage() is not None
        assert StreamChunk().text is None
        assert validate_loopback_url(LOOPBACK_URL) == LOOPBACK_URL
