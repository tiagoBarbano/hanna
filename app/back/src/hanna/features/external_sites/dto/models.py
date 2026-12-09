"""DTOs Pydantic v2 da feature de sites permitidos (plano §4.1).

SDD: REQ-022, REQ-023 (contratos de cadastro, listagem e atualização).
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class ExternalSiteCreateRequest(BaseModel):
    """Corpo de cadastro de site permitido (REQ-022)."""

    name: str = Field(
        min_length=1,
        max_length=100,
        description="Nome legível do site (1–100 caracteres).",
    )
    url: str = Field(
        min_length=1,
        description=(
            "URL completa do site; validação normativa (https:// + SSRF) "
            "no service (REQ-024)."
        ),
    )


class ExternalSiteUpdateRequest(BaseModel):
    """Corpo de edição (REQ-023): renomear, editar URL (revalida) e
    desativar/reativar."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    url: str | None = Field(
        default=None,
        min_length=1,
        description="URL alterada exige revalidação completa (REQ-024).",
    )
    enabled: bool | None = Field(
        default=None, description="Desativar (false) ou reativar (true)."
    )


class ExternalSiteResponse(BaseModel):
    """Site permitido na superfície pública (sem ``user_id`` — RN-018)."""

    id: UUID
    name: str
    url: str
    enabled: bool
    created_at: datetime
    updated_at: datetime | None


class ExternalSiteListResponse(BaseModel):
    """Listagem paginada da allowlist (REQ-023/AC-035)."""

    items: list[ExternalSiteResponse]
    total: int
