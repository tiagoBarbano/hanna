"""Cliente de inferência OpenAI-compatible (plano §4.7).

``InferenceClient`` consome o servidor de inferência local (llama.cpp
``llama-server``) por HTTP **exclusivamente loopback**: nenhuma chamada sai
para a rede externa e não existe fallback externo (REQ-003, RN-009). Timeout
em todas as chamadas e retry limitado apenas para erros de transporte/5xx.

Exceção explícita (decisão do dono): ``allow_non_loopback=True`` permite
endpoint não-loopback (ex.: servidor de inferência em outro host da LAN) —
desvio registrado de RN-009, fora do default. ``api_key`` opcional adiciona
``Authorization: Bearer`` para endpoints que exigem autenticação (o valor
nunca é registrado em logs).
"""

# SDD: REQ-003, RN-009, AC-003
import asyncio
import json
import time
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

import httpx

from hanna.shared.logging import get_logger

logger = get_logger(__name__)

#: Hosts aceitos como destino local (RN-009: nenhum egress externo).
_LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


@dataclass(frozen=True)
class InferenceUsage:
    """Uso de tokens reportado pelo servidor local no fim do stream.

    Requer ``stream_options.include_usage`` no payload (OpenAI-compatible).
    ``predicted_per_second`` é a velocidade de geração medida pelo próprio
    llama.cpp (``timings.predicted_per_second``), quando disponível.
    """

    completion_tokens: int | None = None
    prompt_tokens: int | None = None
    predicted_per_second: float | None = None


@dataclass(frozen=True)
class StreamChunk:
    """Fragmento de um stream: delta de texto ou uso final de tokens."""

    text: str | None = None
    usage: InferenceUsage | None = None


#: Mensagem de sistema base do assistente (HANNA local-first).
SYSTEM_PROMPT = (
    "Você é a HANNA, assistente pessoal de IA local-first. Responda em "
    "português de forma clara e objetiva. Use o contexto e as memórias "
    "fornecidas quando relevantes; não invente informações."
)


class InferenceError(RuntimeError):
    """Falha ao consultar o servidor de inferência local."""


class NonLoopbackEndpointError(RuntimeError):
    """Configuração de inferência apontando para fora do loopback (RN-009)."""


def validate_loopback_url(base_url: str) -> str:
    """Valida que ``base_url`` aponta para um host loopback (RN-009).

    Args:
        base_url: URL base do servidor OpenAI-compatible local.

    Returns:
        A própria URL, quando válida.

    Raises:
        NonLoopbackEndpointError: host não-loopback, esquema não-HTTP(S) ou
            URL malformada — bloqueio de egress não-loopback (AC-003).
    """
    parsed = urlparse(base_url)
    if parsed.scheme not in {"http", "https"}:
        raise NonLoopbackEndpointError(
            f"Inference base_url must be http(s), got '{parsed.scheme or base_url}'"
        )
    host = parsed.hostname
    if host is None or host.lower() not in _LOOPBACK_HOSTS:
        raise NonLoopbackEndpointError(
            f"Inference base_url must be loopback (RN-009), got host '{host}'"
        )
    return base_url


class InferenceClient:
    """Cliente HTTP OpenAI-compatible contra o servidor de inferência local.

    Sem fallback externo: qualquer falha após os retries limitados propaga
    ``InferenceError`` (REQ-003, RN-009).
    """

    def __init__(
        self,
        base_url: str,
        *,
        model: str,
        timeout_seconds: float = 120.0,
        connect_timeout_seconds: float = 10.0,
        max_retries: int = 2,
        max_tokens: int = 512,
        retry_base_seconds: float = 0.5,
        transport: httpx.AsyncBaseTransport | None = None,
        api_key: str | None = None,
        allow_non_loopback: bool = False,
    ) -> None:
        """Valida o endpoint e configura o cliente.

        Args:
            base_url: endpoint OpenAI-compatible.
            model: nome do modelo servido.
            api_key: token bearer opcional (nunca registrado em logs).
            allow_non_loopback: decisão explícita do dono para endpoint
                não-loopback (desvia de RN-009 — inferência local; o
                default ``False`` preserva RN-009/AC-003). O desvio é
                registrado em log no boot.

        Raises:
            NonLoopbackEndpointError: endpoint inválido (esquema não-http(s)
                ou, sem ``allow_non_loopback``, host não-loopback).
        """
        if allow_non_loopback:
            parsed = urlparse(base_url)
            if parsed.scheme not in {"http", "https"}:
                raise NonLoopbackEndpointError(
                    "Inference base_url must be http(s), got "
                    f"'{parsed.scheme or base_url}'"
                )
            logger.warning(
                "inference_non_loopback_endpoint",
                base_url=base_url,
                reason="decisão do dono — desvia de RN-009 (inferência local)",
            )
        else:
            validate_loopback_url(base_url)
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._max_retries = max_retries
        self._max_tokens = max_tokens
        self._retry_base = retry_base_seconds
        self._client = httpx.AsyncClient(
            base_url=self._base_url,
            timeout=httpx.Timeout(timeout_seconds, connect=connect_timeout_seconds),
            transport=transport,
            headers={"Authorization": f"Bearer {api_key}"} if api_key else None,
        )

    @property
    def base_url(self) -> str:
        """URL base validada (loopback)."""
        return self._base_url

    @property
    def model(self) -> str:
        """Modelo configurado no servidor local."""
        return self._model

    async def aclose(self) -> None:
        """Fecha o cliente HTTP subjacente."""
        await self._client.aclose()

    async def complete(
        self, messages: Sequence[dict[str, str]], **overrides: object
    ) -> str:
        """Geração não-streaming (``/chat/completions``).

        Args:
            messages: Lista OpenAI de mensagens (``role``/``content``).
            **overrides: Overrides pontuais (ex.: ``max_tokens``).

        Returns:
            Texto da resposta do modelo.

        Raises:
            InferenceError: falha de transporte ou resposta inválida após
                retries limitados (sem fallback externo).
        """
        payload = self._build_payload(messages, stream=False, **overrides)
        response = await self._post_with_retry("/chat/completions", payload)
        try:
            data: dict[str, Any] = response.json()
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise InferenceError(f"Resposta de inferência inválida: {exc}") from exc
        if not isinstance(content, str):
            raise InferenceError("Resposta de inferência sem texto")
        return content

    async def stream(
        self, messages: Sequence[dict[str, str]], **overrides: object
    ) -> AsyncIterator[StreamChunk]:
        """Geração em streaming via SSE (``/chat/completions`` stream=true).

        Yields:
            ``StreamChunk`` com o delta de texto; o chunk final pode trazer
            ``usage`` (tokens gerados e velocidade de geração) quando o
            servidor honra ``stream_options.include_usage``.

        Raises:
            InferenceError: falha de transporte ou stream inválido após
                retries limitados (sem fallback externo).
        """
        payload = self._build_payload(messages, stream=True, **overrides)
        response = await self._post_with_retry(
            "/chat/completions", payload, stream=True
        )
        try:
            async for delta in _parse_sse_deltas(response):
                yield delta
        finally:
            await response.aclose()

    def _build_payload(
        self, messages: Sequence[dict[str, str]], *, stream: bool, **overrides: object
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": list(messages),
            "stream": stream,
            "max_tokens": self._max_tokens,
        }
        if stream:
            # Chunk final com uso de tokens e timings (llama.cpp/OpenAI).
            payload["stream_options"] = {"include_usage": True}
        payload.update(overrides)
        return payload

    async def _post_with_retry(
        self, path: str, payload: dict[str, Any], *, stream: bool = False
    ) -> httpx.Response:
        """POST com retry limitado (transporte/5xx); sem fallback externo."""
        last_error: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                request = self._client.build_request("POST", path, json=payload)
                response = await self._client.send(request, stream=stream)
                if response.status_code >= 500 or response.status_code == 429:
                    await response.aclose()
                    raise httpx.TransportError(
                        f"servidor local indisponível (HTTP {response.status_code})"
                    )
                if response.status_code >= 400:
                    body = (await response.aread()).decode("utf-8", "replace")
                    await response.aclose()
                    raise InferenceError(
                        f"Erro do servidor de inferência "
                        f"(HTTP {response.status_code}): {body[:500]}"
                    )
                return response
            except InferenceError:
                raise
            except (httpx.TransportError, httpx.TimeoutException) as exc:
                last_error = exc
                if attempt < self._max_retries:
                    delay = self._retry_base * (2**attempt)
                    logger.warning(
                        "inference_retry",
                        attempt=attempt + 1,
                        max_retries=self._max_retries,
                        error=str(exc),
                    )
                    await asyncio.sleep(delay)
        raise InferenceError(
            f"Servidor de inferência local indisponível após "
            f"{self._max_retries + 1} tentativa(s): {last_error}"
        ) from last_error


async def _parse_sse_deltas(response: httpx.Response) -> AsyncIterator[StreamChunk]:
    """Extrai deltas de texto e o uso final de tokens de um stream SSE."""
    buffer = ""
    async for chunk in response.aiter_text():
        buffer += chunk
        while "\n" in buffer:
            line, buffer = buffer.split("\n", 1)
            line = line.strip()
            if not line or not line.startswith("data:"):
                continue
            data = line[len("data:") :].strip()
            if data == "[DONE]":
                return
            try:
                event: dict[str, Any] = json.loads(data)
            except json.JSONDecodeError:
                continue
            usage = _parse_usage(event)
            if usage is not None:
                yield StreamChunk(usage=usage)
            choices = event.get("choices") or []
            if not choices:
                continue
            delta = choices[0].get("delta") or {}
            content = delta.get("content")
            if isinstance(content, str) and content:
                yield StreamChunk(text=content)


def _parse_usage(event: dict[str, Any]) -> InferenceUsage | None:
    """Extrai ``usage``/``timings`` do chunk final do stream (quando existe)."""
    raw_usage = event.get("usage")
    if not isinstance(raw_usage, dict):
        return None
    completion = raw_usage.get("completion_tokens")
    prompt = raw_usage.get("prompt_tokens")
    predicted: float | None = None
    timings = event.get("timings")
    if isinstance(timings, dict):
        value = timings.get("predicted_per_second")
        if isinstance(value, int | float) and not isinstance(value, bool):
            predicted = float(value)
    return InferenceUsage(
        completion_tokens=completion if isinstance(completion, int) else None,
        prompt_tokens=prompt if isinstance(prompt, int) else None,
        predicted_per_second=predicted,
    )


def measure_generation(started: float, token_count: int) -> dict[str, float]:
    """Métricas de uma geração concluída (TTFT já medido pelo chamador).

    Args:
        started: ``time.monotonic()`` do início da geração.
        token_count: Quantidade de deltas de texto recebidos.

    Returns:
        Dicionário com ``elapsed_seconds`` e ``tokens_per_second``.
    """
    elapsed = max(time.monotonic() - started, 1e-9)
    return {
        "elapsed_seconds": round(elapsed, 3),
        "tokens_per_second": round(token_count / elapsed, 2),
    }
