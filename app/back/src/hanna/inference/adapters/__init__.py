"""Adaptadores de protocolo de inferência (RN-036).

- :mod:`~hanna.inference.adapters.base` — contrato ``ProtocolAdapter`` e
  tipos compartilhados (reexportados por ``hanna.inference.client``);
- :mod:`~hanna.inference.adapters.openai_compatible` — contrato
  OpenAI-compatible (llama.cpp/OpenAI/DashScope/Copilot);
- ``anthropic`` (Marco 5) — contrato ``/v1/messages``.
"""

from hanna.inference.adapters.anthropic import ANTHROPIC_VERSION, AnthropicAdapter
from hanna.inference.adapters.base import (
    InferenceError,
    InferenceUsage,
    NonLoopbackEndpointError,
    ProtocolAdapter,
    StreamChunk,
    TokenInvalidError,
    measure_generation,
    parse_sse_data_lines,
    validate_loopback_url,
)
from hanna.inference.adapters.openai_compatible import OpenAICompatibleAdapter

__all__ = [
    "ANTHROPIC_VERSION",
    "AnthropicAdapter",
    "InferenceError",
    "InferenceUsage",
    "NonLoopbackEndpointError",
    "OpenAICompatibleAdapter",
    "ProtocolAdapter",
    "StreamChunk",
    "TokenInvalidError",
    "measure_generation",
    "parse_sse_data_lines",
    "validate_loopback_url",
]
