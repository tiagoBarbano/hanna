"""Testes do adaptador Anthropic — contrato ``/v1/messages`` (Marco 5).

SDD: REQ-079, RN-036, RN-037, RNF-019, AC-098, QA-001

Contrato confirmado contra a documentação oficial de streaming da Anthropic
(``message_start``/``content_block_delta``/``message_delta``/``message_stop``/
``event: error``; ``usage`` cumulativo em ``message_delta``).
"""

# SDD: RN-036, RN-037, AC-098, QA-001
from collections.abc import Callable

import httpx
import pytest

from hanna.inference.adapters.anthropic import (
    ANTHROPIC_VERSION,
    AnthropicAdapter,
)
from hanna.inference.adapters.base import (
    InferenceError,
    InferenceUsage,
    ProtocolAdapter,
    TokenInvalidError,
)
from hanna.inference.client import InferenceClient

LOOPBACK_URL = "http://127.0.0.1:8080/v1"


def _client(
    handler: Callable[[httpx.Request], httpx.Response],
    adapter: ProtocolAdapter | None = None,
    **kwargs: object,
) -> tuple[InferenceClient, list[httpx.Request]]:
    requests: list[httpx.Request] = []

    def recording(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return handler(request)

    client = InferenceClient(
        LOOPBACK_URL,
        model="claude-teste",
        max_retries=int(str(kwargs.pop("max_retries", 2))),
        retry_base_seconds=0.0,
        transport=httpx.MockTransport(recording),
        api_key=str(kwargs.pop("api_key", "")) or None,
        adapter=adapter if adapter is not None else AnthropicAdapter(),
        **kwargs,
    )
    return client, requests


def _sse(*events: tuple[str, str]) -> bytes:
    """Monta um corpo SSE a partir de pares (event, data-json)."""
    parts: list[bytes] = []
    for event_name, data in events:
        parts.append(f"event: {event_name}\n".encode())
        parts.append(f"data: {data}\n\n".encode())
    return b"".join(parts)


class TestAnthropicContract:
    """Auth, payload e parsing do contrato ``/v1/messages``."""

    def test_headers_x_api_key_and_version(self) -> None:
        adapter = AnthropicAdapter()
        headers = adapter.headers("sk-ant-teste")
        assert headers["x-api-key"] == "sk-ant-teste"
        assert headers["anthropic-version"] == ANTHROPIC_VERSION
        assert "Authorization" not in headers

    def test_headers_without_api_key(self) -> None:
        headers = AnthropicAdapter().headers(None)
        assert "x-api-key" not in headers
        assert headers["anthropic-version"] == ANTHROPIC_VERSION

    def test_build_payload_system_field_and_max_tokens(self) -> None:
        adapter = AnthropicAdapter()
        payload = adapter.build_payload(
            "claude-teste",
            [
                {"role": "system", "content": "Você é HANNA."},
                {"role": "user", "content": "oi"},
            ],
            stream=False,
        )
        # ``system`` é campo próprio; ``max_tokens`` obrigatório.
        assert payload["system"] == "Você é HANNA."
        assert payload["messages"] == [{"role": "user", "content": "oi"}]
        assert payload["max_tokens"] > 0
        assert payload["model"] == "claude-teste"

    def test_path_messages(self) -> None:
        assert AnthropicAdapter().path == "/messages"

    async def test_complete_extracts_text_blocks(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={
                    "content": [
                        {"type": "text", "text": "Olá"},
                        {"type": "text", "text": " mundo"},
                    ],
                    "usage": {"input_tokens": 10, "output_tokens": 5},
                },
            )

        client, requests = _client(handler, api_key="sk-ant-teste")
        content = await client.complete(
            [{"role": "user", "content": "oi"}], max_tokens=100
        )
        assert content == "Olá mundo"
        assert requests[0].url.path == "/v1/messages"
        assert requests[0].headers["x-api-key"] == "sk-ant-teste"

    async def test_complete_via_facade_sends_bearer_not_used(self) -> None:
        """A fachada injeta os headers do adaptador (x-api-key)."""

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200, json={"content": [{"type": "text", "text": "ok"}]}
            )

        client, requests = _client(handler, api_key="sk-ant-x")
        await client.complete([{"role": "user", "content": "oi"}], max_tokens=10)
        assert requests[0].headers["x-api-key"] == "sk-ant-x"
        assert "Authorization" not in requests[0].headers


class TestAnthropicStream:
    """SSE próprio: deltas, usage cumulativo, error e message_stop."""

    async def test_stream_parses_deltas_and_usage(self) -> None:
        body = _sse(
            (
                "message_start",
                '{"type":"message_start","message":{"usage":{"input_tokens":7,'
                '"output_tokens":1}}}',
            ),
            (
                "content_block_start",
                '{"type":"content_block_start","index":0}',
            ),
            ("ping", '{"type":"ping"}'),
            (
                "content_block_delta",
                '{"type":"content_block_delta","index":0,"delta":'
                '{"type":"text_delta","text":"Ol"}}',
            ),
            (
                "content_block_delta",
                '{"type":"content_block_delta","index":0,"delta":'
                '{"type":"text_delta","text":", mundo"}}',
            ),
            ("content_block_stop", '{"type":"content_block_stop","index":0}'),
            (
                "message_delta",
                '{"type":"message_delta","delta":{"stop_reason":"end_turn"},'
                '"usage":{"output_tokens":15}}',
            ),
            ("message_stop", '{"type":"message_stop"}'),
        )

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200, content=body, headers={"Content-Type": "text/event-stream"}
            )

        client, _ = _client(handler)
        chunks = [
            chunk
            async for chunk in client.stream(
                [{"role": "user", "content": "oi"}], max_tokens=50
            )
        ]
        assert [c.text for c in chunks if c.text] == ["Ol", ", mundo"]
        usages = [c.usage for c in chunks if c.usage is not None]
        # usage mapeado dos eventos (output cumulativo + input do start).
        assert usages == [InferenceUsage(completion_tokens=15, prompt_tokens=7)]

    async def test_stream_without_usage_events_yields_no_usage(
        self,
    ) -> None:
        """Ausência de usage → sem chunk de uso (degradação informada)."""
        body = _sse(
            (
                "content_block_delta",
                '{"type":"content_block_delta","index":0,"delta":'
                '{"type":"text_delta","text":"oi"}}',
            ),
            ("message_stop", '{"type":"message_stop"}'),
        )

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200, content=body, headers={"Content-Type": "text/event-stream"}
            )

        client, _ = _client(handler)
        chunks = [
            chunk
            async for chunk in client.stream(
                [{"role": "user", "content": "oi"}], max_tokens=50
            )
        ]
        assert [c.text for c in chunks if c.text] == ["oi"]
        assert all(c.usage is None for c in chunks)

    async def test_stream_error_event_raises(self) -> None:
        body = _sse(
            (
                "error",
                '{"type":"error","error":{"type":"overloaded_error",'
                '"message":"Overloaded"}}',
            )
        )

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200, content=body, headers={"Content-Type": "text/event-stream"}
            )

        client, _ = _client(handler)
        with pytest.raises(InferenceError):
            [
                chunk
                async for chunk in client.stream(
                    [{"role": "user", "content": "oi"}], max_tokens=50
                )
            ]


class TestAuthErrorsRN037:
    """RN-037/QA-001: 401/403 → ``token_invalid`` sem vazar segredo."""

    @pytest.mark.parametrize("status", [401, 403])
    async def test_401_403_become_token_invalid(self, status: int) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                status,
                json={"type": "error", "error": {"message": f"leak {status}"}},
            )

        client, _ = _client(handler)
        with pytest.raises(TokenInvalidError) as excinfo:
            await client.complete([{"role": "user", "content": "oi"}])
        assert excinfo.value.code == "token_invalid"
        assert "/models" in str(excinfo.value)
        assert f"leak {status}" not in str(excinfo.value)

    async def test_other_4xx_keep_body(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                400, json={"type": "error", "error": {"message": "bad max"}}
            )

        client, _ = _client(handler)
        with pytest.raises(InferenceError) as excinfo:
            await client.complete([{"role": "user", "content": "oi"}])
        assert not isinstance(excinfo.value, TokenInvalidError)
        assert "bad max" in str(excinfo.value)
