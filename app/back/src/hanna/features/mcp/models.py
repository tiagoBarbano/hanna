"""Modelos de domínio da feature MCP (integracoes-mcp).

``McpToken`` representa um token bearer do servidor MCP da HANNA: o banco
guarda apenas o hash SHA-256 (``token_hash``), nunca o token cru — o segredo
é exibido uma única vez na criação (REQ-062, RNF-015).

``McpServerConfigState`` representa o toggle do servidor MCP no app (linha
única de ``mcp_server_config``; combinado com o env de deployment — REQ-064).

``McpServer`` representa um servidor MCP externo conectado (tabela
``mcp_servers``): a credencial vive **criptografada** (``credential_encrypted``,
Fernet — chave fora do banco; REQ-068). O domínio nunca expõe a credencial
decifrada fora do runner de execução.

# SDD: REQ-062, RNF-015, REQ-064, REQ-065, REQ-068, RN-029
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


@dataclass(frozen=True)
class McpServer:
    """Servidor MCP externo cadastrado pelo dono (REQ-065).

    Attributes:
        id: Identificador do servidor.
        name: Nome legível (``UNIQUE``; base do slug das ferramentas).
        url: Endpoint Streamable HTTP (validado no cadastro — V-07).
        credential_encrypted: Credencial Fernet (``None`` = servidor sem
            auth, ex.: Figma local); nunca o valor em claro.
        enabled: Toggle do dono; ``False`` pausa o uso no chat/execução
            (REQ-070/AC-083 — revalidação na execução, V-06).
        created_at: Instante de criação.
        updated_at: Instante da última alteração.
    """

    id: UUID
    name: str
    url: str
    credential_encrypted: str | None
    enabled: bool
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class McpServerConfigState:
    """Estado do toggle do servidor MCP da HANNA no app (REQ-064).

    Linha única da tabela ``mcp_server_config`` (V014). O servidor só
    responde com **ambas** as camadas ligadas: este toggle e o env
    ``HANNA_MCP_SERVER_ENABLED`` (camada de deployment — decisão 1 do plano).
    """

    enabled: bool
