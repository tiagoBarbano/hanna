"""Adaptador OpenAI-compatible (extraído do ``InferenceClient`` vigente).

Comportamento idêntico ao contrato anterior (QO-001): Bearer opcional,
payload ``model/messages/stream/max_tokens`` (+ ``stream_options``),
``/chat/completions``, SSE ``choices[0].delta.content`` + ``usage``/
``timings``.

QA-001/RN-037 (retificação §9): respostas 401/403 viram
:class:`TokenInvalidError` (código ``token_invalid``) com mensagem clara
orientando reconectar em ``/models`` — **sem** vazar corpo/token do
provedor. Demais 4xx preservam o comportamento vigente (corpo truncado na
mensagem).
"""

# SDD: REQ-003, REQ-079, RN-009, RN-036, RN-037, RNF-019, QA-001
from collections.abc import AsyncIterator, Sequence
from typing import Any

import httpx

from hanna.inference.adapters.base import (
    InferenceError,
    InferenceUsage,
    StreamChunk,
    TokenInvalidError,
    parse_sse_data_lines,
)

#: Mensagem RN-037/QA-001: reconectar em /models sem vazar detalhes.
_TOKEN_INVALID_MESSAGE = (
    "Token do provedor inválido ou expirado (HTTP {status}). "
    "Reconecte a conexão do modelo em /models."
)


class OpenAICompatibleAdapter:
    """Contrato OpenAI-compatible (llama.cpp, OpenAI, DashScope, Copilot)."""

    @property
    def path(self) -> str:
        return "/chat/completions"

    def headers(self, api_key: str | None) -> dict[str, str]:
        # Sem api_key não há header de auth (default local llama-server).
        if api_key:
            return {"Authorization": f"Bearer {api_key}"}
        return {}

    def build_payload(
        self,
        model: str,
        messages: Sequence[dict[str, str]],
        *,
        stream: bool,
        **overrides: object,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": model,
            "messages": list(messages),
            "stream": stream,
            "max_tokens": 512,
        }
        if stream:
            # Chunk final com uso de tokens e timings (llama.cpp/OpenAI).
            payload["stream_options"] = {"include_usage": True}
        payload.update(overrides)
        return payload

    def parse_complete(self, response: httpx.Response) -> str:
        try:
            data: dict[str, Any] = response.json()
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise InferenceError(f"Resposta de inferência inválida: {exc}") from exc
        if not isinstance(content, str):
            raise InferenceError("Resposta de inferência sem texto")
        return content

    async def parse_stream(
        self, response: httpx.Response
    ) -> AsyncIterator[StreamChunk]:
        async for event in parse_sse_data_lines(response):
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

    def map_error(self, status_code: int, body: str) -> InferenceError:
        # QA-001/RN-037: 401/403 → token_invalid sem vazar corpo/token.
        if status_code in (401, 403):
            return TokenInvalidError(_TOKEN_INVALID_MESSAGE.format(status=status_code))
        return InferenceError(
            f"Erro do servidor de inferência (HTTP {status_code}): {body[:500]}"
        )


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


__all__ = ["OpenAICompatibleAdapter"]
