"""Catálogo de presets de provedores (REQ-079/AC-096).

Presets estão em **código** (decisão do plano §2: constantes estáveis por
versão de API do provedor, atualização via release). Cada preset pré-
preenche protocolo/provedor/endpoint; o dono informa credenciais e nome do
modelo ("apenas configurando"). O adaptador é mapeado por **protocolo**
(RN-036), não pelo preset.

Presets iniciais: ChatGPT (OpenAI), Claude (API Anthropic), GitHub Copilot,
Qwen nuvem (DashScope, OpenAI-compatible) e Qwen local (llama-server, sem
chave).
"""

# SDD: REQ-079, RN-036, AC-096
from dataclasses import dataclass


@dataclass(frozen=True)
class ModelPreset:
    """Preset de provedor: metadados pré-preenchidos de cadastro."""

    key: str
    label: str
    protocol: str
    provider: str
    base_url: str
    requires_key: bool
    description: str


#: Catálogo de presets (chave → preset). Fonte única da UI e do serviço.
MODEL_PRESETS: dict[str, ModelPreset] = {
    "chatgpt": ModelPreset(
        key="chatgpt",
        label="ChatGPT (OpenAI)",
        protocol="openai_compatible",
        provider="chatgpt",
        base_url="https://api.openai.com/v1",
        requires_key=True,
        description="API da OpenAI (GPT); adaptador OpenAI-compatible.",
    ),
    "claude": ModelPreset(
        key="claude",
        label="Claude (API Anthropic)",
        protocol="anthropic",
        provider="claude",
        base_url="https://api.anthropic.com/v1",
        requires_key=True,
        description="API Anthropic (Claude); adaptador próprio (/v1/messages).",
    ),
    "copilot": ModelPreset(
        key="copilot",
        label="GitHub Copilot",
        protocol="openai_compatible",
        provider="copilot",
        base_url="https://api.githubcopilot.com",
        requires_key=True,
        description=(
            "GitHub Copilot; autenticação via device flow GitHub "
            '("Conectar com GitHub" em /models — REQ-080).'
        ),
    ),
    "qwen_cloud": ModelPreset(
        key="qwen_cloud",
        label="Qwen nuvem (DashScope)",
        protocol="openai_compatible",
        provider="qwen_cloud",
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        requires_key=True,
        description="DashScope (Alibaba Cloud); camada OpenAI-compatible.",
    ),
    "qwen_local": ModelPreset(
        key="qwen_local",
        label="Qwen local (llama-server)",
        protocol="openai_compatible",
        provider="qwen_local",
        base_url="http://127.0.0.1:8080/v1",
        requires_key=False,
        description="llama-server local (llama.cpp); sem chave de API.",
    ),
}


def get_preset(key: str) -> ModelPreset | None:
    """Retorna o preset pela chave (``None`` quando inexistente)."""
    return MODEL_PRESETS.get(key)


def list_presets() -> list[ModelPreset]:
    """Catálogo completo (ordem estável de inserção)."""
    return list(MODEL_PRESETS.values())
