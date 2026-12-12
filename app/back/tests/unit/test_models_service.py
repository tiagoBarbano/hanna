"""Testes unitários do serviço do registry de modelos (regras puras).

SDD: REQ-072, REQ-073, RN-034, RNF-017, QA-004, QO-002

As regras de persistência/transação são cobertas nos testes de integração
(``tests/integration/test_models_api.py``); aqui cobrimos validação de
endpoint (RN-034), resolução de presets, fail-closed do vault (QA-004) e
redação de erros de conexão (RNF-017).
"""

# SDD: REQ-072, REQ-073, RN-034, RNF-017, QA-004
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from cryptography.fernet import Fernet

from hanna.features.activities.repository import AuditLogRepository
from hanna.features.models.repository import ModelRecord, ModelRepository
from hanna.features.models.service import (
    ModelEndpointNotAllowedError,
    ModelsService,
    ModelValidationError,
    ModelVaultUnavailableError,
    _sanitize_error,
    validate_model_base_url,
)
from hanna.shared.db import DatabasePool
from hanna.shared.vault import SecretVault

LOOPBACK_URL = "http://127.0.0.1:8080/v1"
LAN_URL = "http://192.168.1.50:8001/v1"
CLOUD_URL = "https://api.openai.com/v1"


def _service(
    *, vault_key: str | None = None, allow_non_loopback: bool = False
) -> ModelsService:
    """``ModelsService`` sem banco (regras puras não tocam o pool)."""
    pool = DatabasePool("postgres://unused")
    return ModelsService(
        pool,
        ModelRepository(pool),
        AuditLogRepository(pool),
        vault=SecretVault(vault_key, env_var="HANNA_MODELS_CREDENTIAL_KEY", label="x"),
        allow_non_loopback=allow_non_loopback,
    )


def _record(api_key_encrypted: str | None) -> ModelRecord:
    now = datetime.now(UTC)
    return ModelRecord(
        id=uuid4(),
        name="m",
        display_name="m",
        protocol="openai_compatible",
        provider="generic",
        base_url=LOOPBACK_URL,
        api_key_encrypted=api_key_encrypted,
        github_token_encrypted=None,
        github_token_expires_at=None,
        is_default=False,
        created_at=now,
        updated_at=None,
    )


class TestEndpointValidationRN034:
    """RN-034/AC-088: endpoints respeitam a restrição de inferência."""

    # SDD: RN-034, AC-088
    def test_loopback_allowed_by_default(self) -> None:
        assert validate_model_base_url(LOOPBACK_URL, allow_non_loopback=False)

    def test_non_loopback_blocked_without_optin(self) -> None:
        with pytest.raises(ModelEndpointNotAllowedError) as excinfo:
            validate_model_base_url(LAN_URL, allow_non_loopback=False)
        # Mensagem clara apontando o opt-in exigido (sem vazamento interno).
        assert "HANNA_INFERENCE_ALLOW_NON_LOOPBACK" in str(excinfo.value)

    def test_cloud_endpoint_blocked_without_optin(self) -> None:
        with pytest.raises(ModelEndpointNotAllowedError):
            validate_model_base_url(CLOUD_URL, allow_non_loopback=False)

    def test_non_loopback_allowed_with_optin(self) -> None:
        assert validate_model_base_url(LAN_URL, allow_non_loopback=True)
        assert validate_model_base_url(CLOUD_URL, allow_non_loopback=True)

    def test_empty_endpoint_rejected(self) -> None:
        with pytest.raises(ModelValidationError):
            validate_model_base_url("   ", allow_non_loopback=False)

    def test_bad_scheme_rejected_even_with_optin(self) -> None:
        with pytest.raises(ModelEndpointNotAllowedError):
            validate_model_base_url("ftp://127.0.0.1:21", allow_non_loopback=True)


class TestCreationFieldResolution:
    """Resolução de campos de cadastro (preset × genérico)."""

    def test_preset_resolves_fields(self) -> None:
        # Presets de nuvem exigem o opt-in RN-034 (fail-closed sem ele).
        service = _service(allow_non_loopback=True)
        resolved = service._resolve_creation_fields(
            preset_key="chatgpt", protocol=None, provider=None, base_url=None
        )
        assert resolved.protocol == "openai_compatible"
        assert resolved.provider == "chatgpt"
        assert resolved.base_url == "https://api.openai.com/v1"

    def test_preset_blocked_without_optin(self) -> None:
        # RN-034: preset de nuvem sem opt-in → recusa clara.
        service = _service()
        with pytest.raises(ModelEndpointNotAllowedError):
            service._resolve_creation_fields(
                preset_key="chatgpt", protocol=None, provider=None, base_url=None
            )

    def test_unknown_preset_rejected(self) -> None:
        service = _service()
        with pytest.raises(ModelValidationError) as excinfo:
            service._resolve_creation_fields(
                preset_key="gemini", protocol=None, provider=None, base_url=None
            )
        assert "gemini" in str(excinfo.value.message)

    def test_preset_conflict_rejected(self) -> None:
        service = _service()
        with pytest.raises(ModelValidationError):
            service._resolve_creation_fields(
                preset_key="claude",
                protocol="openai_compatible",
                provider=None,
                base_url=None,
            )

    def test_generic_defaults(self) -> None:
        service = _service()
        resolved = service._resolve_creation_fields(
            preset_key=None, protocol=None, provider=None, base_url=LOOPBACK_URL
        )
        assert resolved.protocol == "openai_compatible"
        assert resolved.provider == "generic"
        assert resolved.base_url == LOOPBACK_URL

    def test_generic_requires_base_url(self) -> None:
        service = _service()
        with pytest.raises(ModelValidationError):
            service._resolve_creation_fields(
                preset_key=None, protocol=None, provider=None, base_url=None
            )

    def test_generic_non_loopback_blocked_without_optin(self) -> None:
        service = _service()
        with pytest.raises(ModelEndpointNotAllowedError):
            service._resolve_creation_fields(
                preset_key=None,
                protocol=None,
                provider=None,
                base_url=LAN_URL,
            )


class TestVaultFailClosed:
    """QA-004/RNF-017: chave sem ``HANNA_MODELS_CREDENTIAL_KEY`` → fail-closed."""

    def test_encrypt_without_key_raises(self) -> None:
        service = _service(vault_key=None)
        with pytest.raises(ModelVaultUnavailableError):
            service._encrypt_secret("sk-segredo")

    def test_encrypt_with_key_roundtrips(self) -> None:
        key = Fernet.generate_key().decode("utf-8")
        service = _service(vault_key=key)
        encrypted = service._encrypt_secret("sk-segredo")
        assert encrypted != "sk-segredo"
        assert service._decrypt_secret(_record(encrypted)) == "sk-segredo"

    def test_blank_key_not_stored(self) -> None:
        service = _service(vault_key=None)
        assert service._encrypt_secret("   ") is None

    def test_decrypt_without_key_raises(self) -> None:
        service = _service(vault_key=None)
        with pytest.raises(ModelVaultUnavailableError):
            service._decrypt_secret(_record("algum-ciphertext"))

    def test_decrypt_missing_key_returns_none(self) -> None:
        key = Fernet.generate_key().decode("utf-8")
        service = _service(vault_key=key)
        assert service._decrypt_secret(_record(None)) is None


class TestErrorSanitization:
    """RNF-017: erros de conexão não vazam segredos."""

    def test_api_key_redacted_from_error(self) -> None:
        message = "falha: authorization bearer sk-supersecret falhou"
        safe = _sanitize_error(message, "sk-supersecret")
        assert "sk-supersecret" not in safe
        assert "<redacted>" in safe

    def test_long_message_truncated(self) -> None:
        safe = _sanitize_error("x" * 1000, None)
        assert len(safe) <= 301
