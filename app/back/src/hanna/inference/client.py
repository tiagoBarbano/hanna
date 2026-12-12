"""Cliente de inferência — fachada OpenAI-compatible (plano §4.7, §1.3).

``InferenceClient`` permanece o tipo público (``complete``/``stream``/
``aclose``) consumido pelos runners/chat; o contrato de protocolo vive em
``hanna.inference.adapters`` (RN-036) — por default o adaptador
OpenAI-compatible (comportamento idêntico ao vigente, QO-001). Transporte,
retry limitado (5xx/429, sem fallback externo) e validação de endpoint
(RN-009/AC-003) ficam na fachada; autenticação/payload/parsing/erros são
do adaptador.

Exceção explícita (decisão do dono): ``allow_non_loopback=True`` permite
endpoint não-loopback (ex.: servidores de provedores com opt-in RN-034) —
desvio registrado de RN-009, fora do default. ``api_key`` opcional é
enviado conforme o contrato do adaptador (Bearer OpenAI-compatible;
``x-api-key`` Anthropic — Marco 5); o valor nunca é registrado em logs.
"""

# SDD: REQ-003, RN-009, RN-036, AC-003
import asyncio
from collections.abc import AsyncIterator, Sequence
from typing import Any
from urllib.parse import urlparse

import httpx

from hanna.inference.adapters.base import (
    InferenceError,
    InferenceUsage,
    NonLoopbackEndpointError,
    ProtocolAdapter,
    StreamChunk,
    TokenInvalidError,
    measure_generation,
    validate_loopback_url,
)
from hanna.inference.adapters.openai_compatible import OpenAICompatibleAdapter
from hanna.shared.logging import get_logger

logger = get_logger(__name__)

#: Mensagem de sistema base do assistente (HANNA local-first).
SYSTEM_PROMPT = (
    "Você é a HANNA, assistente pessoal de IA local-first. Responda em "
    "português de forma clara e objetiva. Use o contexto e as memórias "
    "fornecidas quando relevantes; não invente informações."
)


class InferenceClient:
    """Cliente HTTP de inferência composto por um :class:`ProtocolAdapter`.

    Sem fallback externo: qualquer falha após os retries limitados propaga
    ``InferenceError`` (REQ-003, RN-009). 401/403 do provedor propagam
    :class:`TokenInvalidError` (RN-037/QA-001 — código ``token_invalid``).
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
        adapter: ProtocolAdapter | None = None,
    ) -> None:
        """Valida o endpoint e configura o cliente.

        Args:
            base_url: endpoint OpenAI-compatible.
            model: nome do modelo servido.
            api_key: credencial opcional (nunca registrada em logs).
            allow_non_loopback: decisão explícita do dono para endpoint
                não-loopback (desvia de RN-009 — inferência local; o
                default ``False`` preserva RN-009/AC-003). O desvio é
                registrado em log no boot.
            adapter: adaptador de protocolo (RN-036); ``None`` →
                OpenAI-compatible (default — comportamento vigente).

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
        self._adapter = adapter if adapter is not None else OpenAICompatibleAdapter()
        self._client = httpx.AsyncClient(
            base_url=self._base_url,
            timeout=httpx.Timeout(timeout_seconds, connect=connect_timeout_seconds),
            transport=transport,
            headers=self._adapter.headers(api_key) or None,
        )

    @property
    def base_url(self) -> str:
        """URL base validada (loopback ou opt-in do dono)."""
        return self._base_url

    @property
    def model(self) -> str:
        """Modelo configurado no servidor/provedor."""
        return self._model

    async def aclose(self) -> None:
        """Fecha o cliente HTTP subjacente."""
        await self._client.aclose()

    async def complete(
        self, messages: Sequence[dict[str, str]], **overrides: object
    ) -> str:
        """Geração não-streaming pelo contrato do adaptador.

        Args:
            messages: Lista OpenAI de mensagens (``role``/``content``).
            **overrides: Overrides pontuais (ex.: ``max_tokens``).

        Returns:
            Texto da resposta do modelo.

        Raises:
            InferenceError: falha de transporte ou resposta inválida após
                retries limitados (sem fallback externo);
            TokenInvalidError: 401/403 do provedor (RN-037/QA-001).
        """
        payload = self._adapter.build_payload(
            self._model,
            messages,
            stream=False,
            max_tokens=overrides.pop("max_tokens", self._max_tokens),
            **overrides,
        )
        response = await self._post_with_retry(payload)
        return self._adapter.parse_complete(response)

    async def stream(
        self, messages: Sequence[dict[str, str]], **overrides: object
    ) -> AsyncIterator[StreamChunk]:
        """Geração em streaming (SSE) pelo contrato do adaptador.

        Yields:
            ``StreamChunk`` com o delta de texto; o chunk final pode trazer
            ``usage`` quando o protocolo/servidor o reporta (ausente →
            ``usage=None``, degradacão informada — plano §1.3).

        Raises:
            InferenceError: falha de transporte ou stream inválido após
                retries limitados (sem fallback externo).
        """
        payload = self._adapter.build_payload(
            self._model,
            messages,
            stream=True,
            max_tokens=overrides.pop("max_tokens", self._max_tokens),
            **overrides,
        )
        response = await self._post_with_retry(payload, stream=True)
        try:
            async for delta in self._adapter.parse_stream(response):
                yield delta
        finally:
            await response.aclose()

    async def _post_with_retry(
        self, payload: dict[str, Any], *, stream: bool = False
    ) -> httpx.Response:
        """POST com retry limitado (transporte/5xx); sem fallback externo."""
        last_error: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                request = self._client.build_request(
                    "POST", self._adapter.path, json=payload
                )
                response = await self._client.send(request, stream=stream)
                if response.status_code >= 500 or response.status_code == 429:
                    await response.aclose()
                    raise httpx.TransportError(
                        f"servidor de inferência indisponível "
                        f"(HTTP {response.status_code})"
                    )
                if response.status_code >= 400:
                    body = (await response.aread()).decode("utf-8", "replace")
                    await response.aclose()
                    raise self._adapter.map_error(response.status_code, body)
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
            f"Servidor de inferência indisponível após "
            f"{self._max_retries + 1} tentativa(s): {last_error}"
        ) from last_error


# Reexportação pública (importadores vigentes usam ``hanna.inference.client``).
__all__ = [
    "SYSTEM_PROMPT",
    "InferenceClient",
    "InferenceError",
    "InferenceUsage",
    "NonLoopbackEndpointError",
    "StreamChunk",
    "TokenInvalidError",
    "measure_generation",
    "validate_loopback_url",
]
