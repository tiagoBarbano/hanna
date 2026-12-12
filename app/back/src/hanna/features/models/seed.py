"""Seed idempotente do modelo de ambiente no registry (QO-001).

Na primeira execução, o modelo configurado por ambiente
(``HANNA_INFERENCE_BASE_URL``/``HANNA_INFERENCE_MODEL``) semear o registry
como **padrão** (compatibilidade com o comportamento vigente — QO-001).
Idempotente: ``INSERT ... ON CONFLICT (name) DO NOTHING`` é seguro com API
e worker competindo no boot.

QA-004: o seed **não exige** ``HANNA_MODELS_CREDENTIAL_KEY`` — modelos sem
chave não usam o vault. Com ``HANNA_INFERENCE_API_KEY`` presente e vault
disponível, a chave é criptografada; sem vault, a chave não é persistida
(modelo cadastrado sem autenticação) e o boot registra um alerta para o
dono cadastrar a chave em ``/models`` — nunca em texto claro (RNF-017).
"""

# SDD: REQ-075, RNF-017 (QO-001 — seed do modelo de ambiente)
from dataclasses import dataclass

import asyncpg

from hanna.shared.db import DatabasePool
from hanna.shared.logging import get_logger
from hanna.shared.vault import SecretVault

logger = get_logger(__name__)

#: Nome interno do modelo semeado do ambiente (referência do seed).
ENV_MODEL_NAME_FALLBACK = "ambiente"

_INSERT_SEED = (
    "INSERT INTO inference_models "
    "(name, display_name, protocol, provider, base_url, api_key_encrypted, "
    " is_default) "
    "VALUES ($1, $2, 'openai_compatible', 'generic', $3, $4, "
    "  NOT EXISTS (SELECT 1 FROM inference_models WHERE is_default)) "
    "ON CONFLICT (name) DO NOTHING"
)


@dataclass(frozen=True)
class SeedResult:
    """Resultado do seed (superfície testável)."""

    inserted: bool
    model_name: str


async def seed_env_model(
    pool: DatabasePool,
    *,
    base_url: str,
    model: str,
    api_key: str | None = None,
    vault: SecretVault | None = None,
) -> SeedResult:
    """Semear o modelo de ambiente no registry se ele ainda não existe.

    Args:
        pool: Pool de banco (tabela ``inference_models`` da V015).
        base_url: Endpoint OpenAI-compatible do ambiente.
        model: Nome do modelo servido (``HANNA_INFERENCE_MODEL``).
        api_key: Chave de API do ambiente (criptografada se houver vault).
        vault: Vault de credenciais do registry (``SecretVault``); ausente
            ou indisponível → seed sem chave persistida (QA-004).

    Returns:
        :class:`SeedResult` com ``inserted`` e o nome do modelo semeado.
    """
    name = model.strip() or ENV_MODEL_NAME_FALLBACK
    encrypted: str | None = None
    if api_key:
        if vault is not None and getattr(vault, "available", False):
            encrypted = vault.encrypt(api_key)
        else:
            logger.warning(
                "models_seed_key_not_stored",
                reason="HANNA_MODELS_CREDENTIAL_KEY ausente — cadastre a "
                "chave do modelo em /models (nunca em texto claro — RNF-017)",
                model=name,
            )
    async with pool.connection() as conn:
        try:
            result = await conn.execute(
                _INSERT_SEED, name, model.strip() or name, base_url, encrypted
            )
        except asyncpg.UniqueViolationError:
            # Corrida com outro seed de nome diferente: o índice único
            # parcial (RN-030) rejeita o segundo padrão — idempotente
            # (o modelo já existe na visão do chamador).
            logger.info("models_seed_skipped_default_exists", model=name)
            return SeedResult(inserted=False, model_name=name)
    inserted = result.split()[-1] != "0"
    if inserted:
        logger.info("models_env_seeded", model=name, base_url=base_url)
    return SeedResult(inserted=inserted, model_name=name)
