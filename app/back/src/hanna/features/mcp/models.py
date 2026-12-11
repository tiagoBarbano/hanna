"""Modelos de domínio da feature MCP (integracoes-mcp).

``McpToken`` representa um token bearer do servidor MCP da HANNA: o banco
guarda apenas o hash SHA-256 (``token_hash``), nunca o token cru — o segredo
é exibido uma única vez na criação (REQ-062, RNF-015).

# SDD: REQ-062, RNF-015
"""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True)
class McpToken:
    """Token bearer do servidor MCP (somente hash — nunca plaintext).

    Attributes:
        id: Identificador do token.
        label: Rótulo escolhido pelo dono (ex.: "Claude Desktop").
        token_hash: SHA-256 (hexdigest) do token; jamais o token cru.
        created_at: Instante de criação.
        revoked_at: Instante de revogação pelo dono (``None`` = ativo).
    """

    id: UUID
    label: str
    token_hash: str
    created_at: datetime
    revoked_at: datetime | None
