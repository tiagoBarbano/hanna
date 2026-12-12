"""DTOs Pydantic v2 — registry de modelos de inferência.

Superfície da feature ``models`` (plano de
``ux-navegacao-selecao-modelo`` §1.2/§5.1): cadastro/listagem/edição/
remoção, marcação de padrão, uso por conversas e teste de conexão.
**Nenhum campo de segredo** (chave de API/token GitHub) é aceito na
resposta — RNF-017/019 exigem exibição mascarada/ausente.
"""

# SDD: REQ-072, REQ-073, REQ-078, REQ-079, RNF-017, RNF-019, AC-086, AC-093
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

#: Protocolos de adaptador suportados (RN-036).
ModelProtocol = Literal["openai_compatible", "anthropic"]

#: Provedores suportados (genérico + presets — REQ-079).
ModelProvider = Literal[
    "generic", "chatgpt", "claude", "copilot", "qwen_cloud", "qwen_local"
]


class ModelCreateRequest(BaseModel):
    """Corpo de criação de modelo (REQ-072/REQ-079).

    Dois caminhos: (a) **preset** — ``preset`` informa o provedor e
    pré-preenche protocolo/provedor/endpoint; o dono informa apenas nome
    e credenciais (AC-096); (b) **genérico** — ``protocol``/``provider``
    (opcionais, defaults ``openai_compatible``/``generic``) e ``base_url``
    obrigatórios.
    """

    name: str = Field(
        min_length=1,
        max_length=200,
        description="Nome interno único (deve ser o id de modelo que o "
        "provedor reconhece).",
    )
    display_name: str | None = Field(
        default=None,
        max_length=200,
        description="Nome de exibição (default: o próprio ``name``).",
    )
    preset: str | None = Field(
        default=None,
        max_length=50,
        description="Chave do preset de provedor (ex.: ``chatgpt``, "
        "``claude``, ``copilot``, ``qwen_cloud``, ``qwen_local``).",
    )
    protocol: ModelProtocol | None = Field(
        default=None, description="Protocolo do adaptador (genérico)."
    )
    provider: ModelProvider | None = Field(
        default=None, description="Provedor (genérico)."
    )
    base_url: str | None = Field(
        default=None,
        max_length=2000,
        description="Endpoint do provedor (genérico; preset pré-preenche).",
    )
    api_key: str | None = Field(
        default=None,
        max_length=500,
        description="Chave de API opcional — criptografada no vault "
        "(RNF-017); nunca retornada após salva.",
    )
    is_default: bool = Field(
        default=False, description="Marca como padrão do registry (RN-030)."
    )


class ModelUpdateRequest(BaseModel):
    """Corpo de atualização parcial de modelo (REQ-073).

    ``name`` é imutável (identificador interno). ``api_key``: ausente =
    mantém a atual; informada = substitui (criptografada — RNF-017).
    """

    display_name: str | None = Field(default=None, max_length=200)
    base_url: str | None = Field(
        default=None, max_length=2000, description="Novo endpoint do modelo."
    )
    api_key: str | None = Field(
        default=None, max_length=500, description="Nova chave de API."
    )
    is_default: bool | None = Field(
        default=None, description="Marca/desmarca como padrão (RN-030)."
    )


class ModelResponse(BaseModel):
    """Resposta com um modelo — **sem segredo** (RNF-017/019)."""

    id: UUID
    name: str
    display_name: str
    protocol: str
    provider: str
    base_url: str
    is_default: bool
    has_api_key: bool
    has_github_token: bool
    github_token_expires_at: datetime | None
    conversation_count: int = Field(
        default=0, description="Conversas que usam este modelo (QA-005)."
    )
    created_at: datetime
    updated_at: datetime | None


class ModelListResponse(BaseModel):
    """Listagem de modelos."""

    items: list[ModelResponse]
    total: int


class ModelPresetResponse(BaseModel):
    """Preset de provedor disponível para cadastro (REQ-079)."""

    key: str
    label: str
    protocol: str
    provider: str
    base_url: str
    requires_key: bool
    description: str


class ModelPresetListResponse(BaseModel):
    """Catálogo de presets."""

    items: list[ModelPresetResponse]
    total: int


class AffectedConversation(BaseModel):
    """Conversa afetada pela remoção de um modelo (REQ-078)."""

    conversation_id: UUID
    title: str


class ModelUsageResponse(BaseModel):
    """Uso de um modelo por conversas (pré-remoção — AC-093)."""

    model_id: UUID
    total: int
    items: list[AffectedConversation]


class ModelTestResponse(BaseModel):
    """Resultado do teste de conexão (QO-002)."""

    ok: bool
    detail: str
    latency_ms: int | None = None


# ------------------------------------------------------------- device flow
# SDD: REQ-080, RNF-019, AC-097, QA-002, QA-003


class CopilotConnectRequest(BaseModel):
    """Corpo de início do device flow (QA-003 — modelo Copilot já cadastrado)."""

    model_id: UUID = Field(
        description="Modelo de provedor ``copilot`` já cadastrado — a "
        "conexão só existe a partir dele.",
    )


class CopilotConnectResponse(BaseModel):
    """Device code solicitado ao GitHub (sem segredo — QA-002)."""

    model_id: UUID
    user_code: str = Field(description="Código digitado pelo dono no GitHub.")
    verification_uri: str = Field(
        description="URI de verificação aberta no navegador do dono."
    )
    interval: int = Field(description="Segundos entre polls do grant.")
    expires_in: int = Field(description="Segundos restantes do device code.")


class CopilotConnectionResponse(BaseModel):
    """Estado de um poll do grant (estados do plano §1.4 — sem token)."""

    state: Literal["pending", "authorized", "expired", "error"]
    model_id: UUID | None = None
    user_code: str | None = None
    verification_uri: str | None = None
    interval: int | None = None
    expires_in: int | None = Field(
        default=None, description="Segundos restantes do pendente."
    )
    detail: str | None = None
    github_token_expires_at: datetime | None = Field(
        default=None,
        description="Expiração do token persistido (RN-037; em authorized).",
    )
