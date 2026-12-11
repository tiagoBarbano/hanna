"""DTOs da feature MCP (admin de tokens e configuração do servidor).

# SDD: REQ-062, REQ-063, REQ-064
"""

from datetime import datetime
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
