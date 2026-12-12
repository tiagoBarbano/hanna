"""Adaptador Anthropic — contrato ``/v1/messages`` (Marco 5).

Divergências mapeadas frente ao contrato OpenAI-compatible (confirmadas
contra a documentação oficial de streaming da Anthropic — questão
registrada no plano §1.3):

- **Autenticação**: ``x-api-key`` + ``anthropic-version`` (em vez de
  ``Authorization: Bearer``);
- **Payload**: ``max_tokens`` obrigatório (constante no adaptador —
  parâmetros finos ficam fora do escopo, spec §3.2); ``system`` é campo
  próprio (mensagens ``role=system`` são extraídas de ``messages``);
- **Streaming SSE**: eventos nomeados próprios —
  ``message_start`` (``usage.input_tokens``), ``content_block_delta``
  (``delta.type == "text_delta"``), ``message_delta`` (``usage.output_tokens``
  cumulativo), ``message_stop`` e ``event: error`` (ex.:
  ``overloaded_error``); ``ping`` é ignorado;
- **Uso de tokens**: mapeado dos eventos; ausente → ``usage=None``
  (degradação informada já tratada em ``chat/service.py``);
- **RN-037/QA-001**: 401/403 → :class:`TokenInvalidError` (código
  ``token_invalid``) sem vazar corpo/token do provedor.
"""

# SDD: REQ-079, RN-036, RN-037, RNF-019, AC-098, QA-001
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

#: Versão pinada da API Anthropic (header ``anthropic-version`` — contrato
#: estável por versão de API, decisão de presets em código, plano §1.3).
ANTHROPIC_VERSION = "2023-06-01"

#: ``max_tokens`` obrigatório no contrato ``/v1/messages`` (constante).
DEFAULT_MAX_TOKENS = 512

#: Mensagem RN-037/QA-001 (sem corpo/token do provedor — RNF-019).
_TOKEN_INVALID_MESSAGE = (
    "Token do provedor inválido ou expirado (HTTP {status}). "
    "Reconecte a conexão do modelo em /models."
)


class AnthropicAdapter:
    """Contrato Anthropic ``/v1/messages`` (Claude)."""

    @property
    def path(self) -> str:
        return "/messages"

    def headers(self, api_key: str | None) -> dict[str, str]:
        headers = {"anthropic-version": ANTHROPIC_VERSION}
        if api_key:
            headers["x-api-key"] = api_key
        return headers

    def build_payload(
        self,
        model: str,
        messages: Sequence[dict[str, str]],
        *,
        stream: bool,
        **overrides: object,
    ) -> dict[str, Any]:
        # ``system`` é campo próprio: extrai mensagens role=system.
        system_parts = [
            message.get("content", "")
            for message in messages
            if message.get("role") == "system"
        ]
        chat_messages = [
            {"role": m.get("role", "user"), "content": m.get("content", "")}
            for m in messages
            if m.get("role") != "system"
        ]
        payload: dict[str, Any] = {
            "model": model,
            "messages": chat_messages,
            "max_tokens": DEFAULT_MAX_TOKENS,
        }
        if system_parts:
            payload["system"] = "\n\n".join(system_parts)
        if stream:
            payload["stream"] = True
        payload.update(overrides)
        return payload

    def parse_complete(self, response: httpx.Response) -> str:
        try:
            data: dict[str, Any] = response.json()
        except ValueError as exc:
            raise InferenceError(f"Resposta de inferência inválida: {exc}") from exc
        blocks = data.get("content")
        if not isinstance(blocks, list):
            raise InferenceError("Resposta de inferência sem blocos de conteúdo")
        texts = [
            block.get("text", "")
            for block in blocks
            if isinstance(block, dict) and block.get("type") == "text"
        ]
        content = "".join(texts)
        if not isinstance(content, str):
            raise InferenceError("Resposta de inferência sem texto")
        return content

    async def parse_stream(
        self, response: httpx.Response
    ) -> AsyncIterator[StreamChunk]:
        input_tokens: int | None = None
        async for event in parse_sse_data_lines(response):
            event_type = event.get("type")
            if event_type == "message_start":
                message = event.get("message") or {}
                usage = message.get("usage") or {}
                prompt = usage.get("input_tokens")
                if isinstance(prompt, int):
                    input_tokens = prompt
            elif event_type == "content_block_delta":
                delta = event.get("delta") or {}
                if delta.get("type") == "text_delta":
                    text = delta.get("text")
                    if isinstance(text, str) and text:
                        yield StreamChunk(text=text)
            elif event_type == "message_delta":
                # ``usage.output_tokens`` é cumulativo (docs oficiais).
                usage = event.get("usage") or {}
                completion = usage.get("output_tokens")
                if isinstance(completion, int):
                    yield StreamChunk(
                        usage=InferenceUsage(
                            completion_tokens=completion,
                            prompt_tokens=input_tokens,
                        )
                    )
            elif event_type == "error":
                error = event.get("error") or {}
                error_type = error.get("type", "unknown")
                raise InferenceError(
                    f"Erro do stream Anthropic ({error_type})"
                )
            elif event_type == "message_stop":
                return
            # ping e tipos desconhecidos: ignorados (política de
            # versionamento da API — tratar tipos novos graciosamente).

    def map_error(self, status_code: int, body: str) -> InferenceError:
        # RN-037/QA-001: 401/403 → token_invalid sem vazar corpo/token.
        if status_code in (401, 403):
            return TokenInvalidError(_TOKEN_INVALID_MESSAGE.format(status=status_code))
        return InferenceError(
            f"Erro do servidor de inferência (HTTP {status_code}): {body[:500]}"
        )
