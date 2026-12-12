"""Testes unitários do cliente de inferência local (passo 6).

Cobrem o bloqueio de egress não-loopback (RN-009/AC-003: configuração sem
endpoints externos), o retry limitado sem fallback externo e o parsing de
stream SSE do ``InferenceClient``.
"""

# SDD: REQ-003, RN-009, AC-003, AC-026
import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from hanna.config.settings import Settings
from hanna.inference.client import (
    InferenceClient,
    InferenceError,
    InferenceUsage,
    NonLoopbackEndpointError,
    validate_loopback_url,
)

LOOPBACK_URL = "http://127.0.0.1:8080/v1"


class TestEgressBlocking:
    """Configuração de inferência só aceita loopback (RN-009)."""

    @pytest.mark.parametrize(
        "url",
        [
            "https://api.openai.com/v1",
            "http://api.anthropic.com/v1",
            "http://10.0.0.5:8080/v1",
            "http://192.168.1.10:8080/v1",
            "http://exemplo.local/v1",
        ],
    )
    def test_non_loopback_url_is_rejected(self, url: str) -> None:
        """Endpoints externos/privados não-loopback falham na construção."""
        with pytest.raises(NonLoopbackEndpointError):
            InferenceClient(url, model="modelo")

    @pytest.mark.parametrize(
        "url",
        ["ftp://localhost/v1", "file:///models/x.gguf", "garbage"],
    )
    def test_non_http_scheme_or_malformed_is_rejected(self, url: str) -> None:
        """Esquemas não-HTTP(S) e URLs malformadas são bloqueadas."""
        with pytest.raises(NonLoopbackEndpointError):
            validate_loopback_url(url)

    @pytest.mark.parametrize(
        "url",
        [
            "http://localhost:8080/v1",
            "http://127.0.0.1:8080/v1",
            "http://[::1]:8080/v1",
        ],
    )
    def test_loopback_urls_are_accepted(self, url: str) -> None:
        """Hosts loopback são aceitos (caminho local-first)."""
        assert validate_loopback_url(url) == url

    def test_default_settings_point_to_loopback(self) -> None:
        """A configuração padrão não declara endpoint externo (AC-026 base)."""
        settings = Settings(database_url="postgresql://unused")
        assert validate_loopback_url(settings.inference_base_url)
        assert settings.embeddings_model  # modelo local nomeado no plano §2.6


class TestNonLoopbackOptIn:
    """Opt-in explícito do dono para endpoint não-loopback (RN-009).

    RN-009 exige inferência local (loopback); o dono pode abrir exceção
    explícita via configuração (``inference_allow_non_loopback``). O
    default preserva RN-009 — sem o opt-in, endpoints não-loopback
    continuam bloqueados (AC-003).
    """

    LAN_URL = "http://192.168.0.238:8080/v1"

    def test_non_loopback_rejected_by_default(self) -> None:
        """Sem opt-in, endpoint não-loopback falha na construção (RN-009)."""
        with pytest.raises(NonLoopbackEndpointError):
            InferenceClient(self.LAN_URL, model="modelo")

    def test_allow_non_loopback_accepts_lan_host(self) -> None:
        """Com opt-in explícito, host da LAN é aceito (decisão do dono)."""
        client = InferenceClient(
            self.LAN_URL, model="modelo", allow_non_loopback=True
        )
        assert client.base_url == self.LAN_URL

    def test_allow_non_loopback_still_rejects_bad_scheme(self) -> None:
        """Opt-in não abre esquema não-HTTP(S)."""
        with pytest.raises(NonLoopbackEndpointError):
            InferenceClient(
                "ftp://192.168.0.238:8080/v1",
                model="modelo",
                allow_non_loopback=True,
            )

    async def test_api_key_sets_bearer_header(self) -> None:
        """``api_key`` vira ``Authorization: Bearer`` em toda requisição."""
        requests: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return httpx.Response(
                200, json={"choices": [{"message": {"content": "ok"}}]}
            )

        client = InferenceClient(
            LOOPBACK_URL,
            model="modelo",
            api_key="sk-teste",
            transport=httpx.MockTransport(handler),
        )
        await client.complete([{"role": "user", "content": "oi"}])
        assert len(requests) == 1
        assert requests[0].headers["Authorization"] == "Bearer sk-teste"

    async def test_without_api_key_no_authorization_header(self) -> None:
        """Sem ``api_key`` (default local), nenhuma header de auth."""
        requests: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return httpx.Response(
                200, json={"choices": [{"message": {"content": "ok"}}]}
            )

        client = InferenceClient(
            LOOPBACK_URL,
            model="modelo",
            transport=httpx.MockTransport(handler),
        )
        await client.complete([{"role": "user", "content": "oi"}])
        assert "Authorization" not in requests[0].headers



class TestInferenceClientBehaviour:
    """Retry limitado, ausência de fallback externo e parsing SSE."""

    def _client_with_transport(
        self,
        handler: Callable[[httpx.Request], httpx.Response],
        *,
        max_retries: int = 2,
    ) -> tuple[InferenceClient, list[httpx.Request]]:
        requests: list[httpx.Request] = []

        def recording_handler(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return handler(request)

        client = InferenceClient(
            LOOPBACK_URL,
            model="modelo-teste",
            max_retries=max_retries,
            retry_base_seconds=0.0,
            transport=httpx.MockTransport(recording_handler),
        )
        return client, requests

    async def test_complete_returns_message_content(self) -> None:
        """Resposta 200 OpenAI-compatible é extraída corretamente."""

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={
                    "choices": [{"message": {"role": "assistant", "content": "olá"}}]
                },
            )

        client, requests = self._client_with_transport(handler)
        content = await client.complete([{"role": "user", "content": "oi"}])
        assert content == "olá"
        assert len(requests) == 1
        assert requests[0].url.path == "/v1/chat/completions"
        body: dict[str, Any] = json.loads(requests[0].content)
        assert body["model"] == "modelo-teste"
        assert body["stream"] is False

    async def test_retry_is_limited_and_there_is_no_external_fallback(
        self,
    ) -> None:
        """5xx esgota os retries e falha — nenhuma tentativa além do local."""
        attempts: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            attempts.append(request)
            return httpx.Response(503, text="unavailable")

        client, _ = self._client_with_transport(handler, max_retries=2)
        with pytest.raises(InferenceError):
            await client.complete([{"role": "user", "content": "oi"}])
        # 1 tentativa inicial + 2 retries limitados; nada além do loopback.
        assert len(attempts) == 3
        assert all(str(r.url).startswith(LOOPBACK_URL) for r in attempts)

    async def test_client_error_does_not_retry(self) -> None:
        """4xx é erro terminal (não retenta) e propaga InferenceError."""
        attempts: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            attempts.append(request)
            return httpx.Response(400, text="bad request")

        client, _ = self._client_with_transport(handler)
        with pytest.raises(InferenceError):
            await client.complete([{"role": "user", "content": "oi"}])
        assert len(attempts) == 1

    async def test_stream_parses_sse_deltas(self) -> None:
        """Stream SSE OpenAI-compatible é convertido em deltas de texto."""
        sse_body = (
            b'data: {"choices":[{"delta":{"content":"Ol"}}]}\n\n'
            b'data: {"choices":[{"delta":{"content":", mundo"}}]}\n\n'
            b": keep-alive\n\n"
            b"data: [DONE]\n\n"
        )

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200, content=sse_body, headers={"Content-Type": "text/event-stream"}
            )

        client, requests = self._client_with_transport(handler)
        chunks = [
            chunk async for chunk in client.stream([{"role": "user", "content": "oi"}])
        ]
        assert [chunk.text for chunk in chunks] == ["Ol", ", mundo"]
        assert all(chunk.usage is None for chunk in chunks)
        body: dict[str, Any] = json.loads(requests[0].content)
        assert body["stream"] is True
        # include_usage pede o chunk final com tokens ao servidor local.
        assert body["stream_options"] == {"include_usage": True}

    async def test_stream_captures_usage_and_timings(self) -> None:
        """Chunk final com ``usage``/``timings`` vira ``StreamChunk.usage``."""
        sse_body = (
            b'data: {"choices":[{"delta":{"content":"Ol"}}]}\n\n'
            b'data: {"choices":[],"usage":{"completion_tokens":10,"prompt_tokens":3},'
            b'"timings":{"predicted_per_second":43.6,"predicted_n":10}}\n\n'
            b"data: [DONE]\n\n"
        )

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200, content=sse_body, headers={"Content-Type": "text/event-stream"}
            )

        client, _ = self._client_with_transport(handler)
        chunks = [
            chunk async for chunk in client.stream([{"role": "user", "content": "oi"}])
        ]
        assert [chunk.text for chunk in chunks if chunk.text is not None] == ["Ol"]
        usages = [chunk.usage for chunk in chunks if chunk.usage is not None]
        assert usages == [
            InferenceUsage(
                completion_tokens=10, prompt_tokens=3, predicted_per_second=43.6
            )
        ]

    async def test_stream_without_usage_chunk_still_yields_text(self) -> None:
        """Servidor sem ``include_usage`` não quebra o stream (sem métricas)."""
        sse_body = b'data: {"choices":[{"delta":{"content":"oi"}}]}\n\ndata: [DONE]\n\n'

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200, content=sse_body, headers={"Content-Type": "text/event-stream"}
            )

        client, _ = self._client_with_transport(handler)
        chunks = [
            chunk async for chunk in client.stream([{"role": "user", "content": "oi"}])
        ]
        assert [chunk.text for chunk in chunks] == ["oi"]
