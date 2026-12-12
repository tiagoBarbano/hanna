"""Contrato dos adaptadores de protocolo de inferência (RN-036).

Cada adaptador de provedor mapeia autenticação (headers), montagem do
payload, parsing do streaming/SSE e mapeamento de erro do seu contrato.
O ``InferenceClient`` (``inference/client.py``) permanece o tipo público
(``stream``/``complete``/``aclose``) e é composto pelo adaptador — todos os
call sites vigentes são preservados.

Os tipos compartilhados (:class:`InferenceUsage`, :class:`StreamChunk`,
:class:`InferenceError`, :class:`NonLoopbackEndpointError`,
:func:`validate_loopback_url`) vivem aqui e são reexportados por
``hanna.inference.client`` para preservar os importadores vigentes.
"""

# SDD: REQ-079, RN-009, RN-036, RNF-019, QA-001
import json
import time
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from typing import Any, Protocol
from urllib.parse import urlparse

import httpx

#: Hosts aceitos como destino local (RN-009: nenhum egress externo).
_LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


@dataclass(frozen=True)
class InferenceUsage:
    """Uso de tokens reportado pelo servidor no fim do stream.

    Requer ``stream_options.include_usage`` no payload (OpenAI-compatible)
    ou os eventos de uso do protocolo nativo (Anthropic).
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


class InferenceError(RuntimeError):
    """Falha ao consultar o servidor de inferência."""


class TokenInvalidError(InferenceError):
    """RN-037/QA-001: credencial do provedor expirada, revogada ou inválida.

    Levantada para respostas 401/403 de qualquer adaptador: a mensagem
    orienta reconectar em ``/models`` **sem** vazar corpo/token do provedor
    (RNF-019). O código estável ``token_invalid`` permite ao turno falhar
    com mensagem clara (RN-037).
    """

    #: Código estável mapeado pela camada de chat (RN-037).
    code = "token_invalid"

    def __init__(
        self, message: str = "Token do provedor inválido ou expirado."
    ) -> None:
        super().__init__(message)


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


class ProtocolAdapter(Protocol):
    """Contrato de um adaptador de protocolo de inferência (RN-036).

    Implementações: ``OpenAICompatibleAdapter`` (llama.cpp/DashScope/
    OpenAI/Copilot) e ``AnthropicAdapter`` (``/v1/messages``). O cliente
    fachada cuida de transporte/retry; o adaptador cuida do contrato.
    """

    #: Caminho do endpoint de geração relativo ao ``base_url``.
    @property
    def path(self) -> str:
        """Caminho do endpoint de geração (ex.: ``/chat/completions``)."""
        ...  # pragma: no cover - interface

    def headers(self, api_key: str | None) -> dict[str, str]:
        """Headers de autenticação do protocolo (ex.: Bearer/x-api-key)."""
        ...  # pragma: no cover - interface

    def build_payload(
        self,
        model: str,
        messages: Sequence[dict[str, str]],
        *,
        stream: bool,
        **overrides: object,
    ) -> dict[str, Any]:
        """Monta o payload de geração no contrato do protocolo."""
        ...  # pragma: no cover - interface

    def parse_complete(self, response: httpx.Response) -> str:
        """Extrai o texto de uma resposta não-streaming."""
        ...  # pragma: no cover - interface

    def parse_stream(
        self, response: httpx.Response
    ) -> AsyncIterator[StreamChunk]:
        """Converte o stream SSE do protocolo em :class:`StreamChunk`."""
        ...  # pragma: no cover - interface

    def map_error(self, status_code: int, body: str) -> InferenceError:
        """Mapeia uma resposta 4xx/5xx para a exceção de domínio adequada.

        QA-001/RN-037: 401/403 → :class:`TokenInvalidError` (código
        ``token_invalid``), sem vazar corpo/token do provedor.
        """
        ...  # pragma: no cover - interface


async def parse_sse_data_lines(
    response: httpx.Response,
) -> AsyncIterator[dict[str, Any]]:
    """Itera os eventos ``data:`` de um stream SSE (compartilhado).

    Ignora keep-alives (linhas ``:``), eventos não-JSON e para em
    ``data: [DONE]`` (OpenAI) — o evento de fim próprio de outros
    protocolos (ex.: ``message_stop`` do Anthropic) é tratado pelo
    chamador via :func:`parse_sse_events`.
    """
    buffer = ""
    async for chunk in response.aiter_text():
        buffer += chunk
        while "\n" in buffer:
            line, buffer = buffer.split("\n", 1)
            line = line.strip()
            if not line or line.startswith(":"):
                continue
            if line.startswith("data:"):
                data = line[len("data:") :].strip()
                if data == "[DONE]":
                    return
                try:
                    yield json.loads(data)
                except json.JSONDecodeError:
                    continue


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
