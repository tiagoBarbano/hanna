"""Seed idempotente do modelo de ambiente no registry (QO-001/AC-090).

Evidência do Marco 1 do plano de implementação
(``ux-navegacao-selecao-modelo``): o modelo configurado por ambiente
semeia o registry como padrão na primeira execução; execuções repetidas
(API + worker competindo) não duplicam nem sobrescrevem.

SDD: REQ-075, AC-090, RNF-017 (QA-004 — seed sem chave)
"""

import asyncio
from collections.abc import AsyncIterator

import pytest_asyncio

from hanna.features.models.seed import seed_env_model
from hanna.shared.db import DatabasePool

_BASE_URL = "http://127.0.0.1:8080/v1"
_MODEL = "modelo-ambiente-teste"


@pytest_asyncio.fixture(autouse=True)
async def _clean_registry(pool: DatabasePool) -> AsyncIterator[None]:
    """Registry limpo por teste (o banco da sessão é compartilhado)."""
    async with pool.connection() as conn:
        await conn.execute("DELETE FROM inference_models")
    yield


class TestModelsSeed:
    async def test_seed_inserts_env_model_as_default(
        self, pool: DatabasePool
    ) -> None:
        """Primeira execução: modelo do ambiente vira padrão do registry."""
        result = await seed_env_model(
            pool, base_url=_BASE_URL, model=_MODEL, api_key=None
        )
        assert result.inserted is True
        async with pool.connection() as conn:
            row = await conn.fetchrow(
                "SELECT name, protocol, provider, base_url, is_default, "
                "api_key_encrypted FROM inference_models WHERE name = $1",
                _MODEL,
            )
        assert row is not None
        assert row["protocol"] == "openai_compatible"
        assert row["provider"] == "generic"
        assert row["base_url"] == _BASE_URL
        assert row["is_default"] is True
        assert row["api_key_encrypted"] is None

    async def test_seed_is_idempotent(self, pool: DatabasePool) -> None:
        """Segunda execução não duplica nem sobrescreve (ON CONFLICT)."""
        await seed_env_model(pool, base_url=_BASE_URL, model=_MODEL)
        result = await seed_env_model(
            pool, base_url="http://127.0.0.1:9999/v1", model=_MODEL
        )
        assert result.inserted is False
        async with pool.connection() as conn:
            rows = await conn.fetch(
                "SELECT COUNT(*) AS total FROM inference_models WHERE name = $1",
                _MODEL,
            )
            row = await conn.fetchrow(
                "SELECT base_url FROM inference_models WHERE name = $1", _MODEL
            )
        assert rows[0]["total"] == 1
        assert row["base_url"] == _BASE_URL  # primeiro valor preservado

    async def test_seed_without_key_does_not_require_vault(
        self, pool: DatabasePool
    ) -> None:
        """QA-004: com chave de ambiente e sem vault, chave não é persistida."""
        name = "modelo-sem-vault-teste"
        result = await seed_env_model(
            pool, base_url=_BASE_URL, model=name, api_key="segredo-do-ambiente"
        )
        assert result.inserted is True
        async with pool.connection() as conn:
            row = await conn.fetchrow(
                "SELECT api_key_encrypted FROM inference_models WHERE name = $1",
                name,
            )
        assert row["api_key_encrypted"] is None  # nunca em texto claro

    async def test_seed_concurrent_no_duplicate(self, pool: DatabasePool) -> None:
        """Corrida API+worker: o constraint UNIQUE impede duplicação."""
        name = "modelo-corrida-teste"
        results = await asyncio.gather(
            seed_env_model(pool, base_url=_BASE_URL, model=name),
            seed_env_model(pool, base_url=_BASE_URL, model=name),
        )
        assert sorted(result.inserted for result in results) == [False, True]
