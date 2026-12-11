"""DTOs da feature MCP (admin de tokens, configuração e conectores).

# SDD: REQ-062, REQ-063, REQ-064, REQ-065, REQ-066
"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class McpTokenCreateRequest(BaseModel):
    """Corpo de criação de token bearer do servidor MCP (REQ-062)."""

    label: str = Field(
        min_length=1,
        max_length=100,
        description="Rótulo legível do token (1–100 caracteres).",
    )


class McpTokenCreatedResponse(BaseModel):
    """Resultado da criação — o ``token`` cru é exibido **uma única vez**
    (o banco guarda apenas o hash; RNF-015)."""

    id: UUID
    label: str
    created_at: datetime
    token: str


class McpTokenResponse(BaseModel):
    """Token em listagem — **sem** hash nem plaintext (AC-076/RNF-015)."""

    id: UUID
    label: str
    created_at: datetime
    revoked: bool


class McpTokenListResponse(BaseModel):
    """Listagem de tokens do servidor MCP."""

    items: list[McpTokenResponse]


class McpConfigUpdateRequest(BaseModel):
    """Corpo de alteração do toggle do servidor no app (REQ-064)."""

    enabled: bool = Field(
        description=(
            "Liga (true) ou desliga (false) o servidor MCP no app; a camada "
            "de deployment (env) é independente."
        )
    )


class McpConfigResponse(BaseModel):
    """Estado do servidor MCP: toggle no app + camada de deployment.

    O mount só responde com **ambas** ligadas (decisão 1 do plano).
    """

    enabled: bool
    deployment_enabled: bool


PermissionLevelLiteral = Literal["LIVRE", "CONDICIONADA", "PROTEGIDA"]


class McpServerCreateRequest(BaseModel):
    """Corpo de cadastro de servidor MCP externo (REQ-065).

    ``credential`` é opcional (servidor sem auth, ex.: Figma local) e,
    quando informada, é criptografada no vault antes de tocar o banco —
    a API nunca a retorna após salva (REQ-068/RNF-015).
    """

    name: str = Field(min_length=1, max_length=100)
    url: str = Field(
        min_length=1,
        max_length=2048,
        description="Endpoint Streamable HTTP (http/https — V-07).",
    )
    credential: str | None = Field(
        default=None,
        max_length=4096,
        description="Credencial (token bearer/API) — criptografada (REQ-068).",
    )


class McpServerUpdateRequest(BaseModel):
    """Corpo de atualização parcial de servidor externo.

    Campos ausentes não são alterados; ``credential: null`` explícito
    remove a credencial (servidor passa a sem auth).
    """

    url: str | None = Field(default=None, max_length=2048)
    credential: str | None = Field(default=None, max_length=4096)
    enabled: bool | None = None


class McpServerResponse(BaseModel):
    """Servidor externo em listagem/detalhe — **sem** credencial."""

    id: UUID
    name: str
    url: str
    enabled: bool
    has_credential: bool
    created_at: datetime
    updated_at: datetime


class McpServerListResponse(BaseModel):
    """Listagem de servidores MCP externos."""

    items: list[McpServerResponse]


class McpConnectionTestResponse(BaseModel):
    """Resultado do teste de conexão (descoberta real de ferramentas)."""

    server_id: UUID
    tool_count: int
    tools: list[str]


class McpImportedToolResponse(BaseModel):
    """Ferramenta importada com a classificação do grant (decisão 8)."""

    tool_id: UUID
    name: str
    external_name: str
    permission: PermissionLevelLiteral


class McpImportResponse(BaseModel):
    """Resultado da importação de ferramentas de um servidor."""

    server_id: UUID
    imported: list[McpImportedToolResponse]


class McpServerToolResponse(BaseModel):
    """Ferramenta importada de um servidor com grant global atual."""

    tool_id: UUID
    name: str
    external_name: str
    enabled: bool
    permission: PermissionLevelLiteral | None


class McpServerToolListResponse(BaseModel):
    """Listagem de ferramentas importadas de um servidor externo."""

    items: list[McpServerToolResponse]
