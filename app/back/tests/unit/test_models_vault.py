"""Testes unitários do vault genérico de credenciais (Fernet + redação).

Cobre AC-087 (RNF-017/019): o vault compartilhado (``shared/vault.py``)
usada pelo registry de modelos — round-trip de criptografia, fail-closed
sem chave (não há fallback em claro), chave malformada/divergente e a
redação de segredos em textos livres (defesa em profundidade). A chave do
registry é DEDICADA (``HANNA_MODELS_CREDENTIAL_KEY`` — blast radius
separado da chave MCP).

# SDD: RNF-017, RNF-019, AC-087
"""

import pytest
from cryptography.fernet import Fernet

from hanna.shared.vault import (
    REDACTED,
    SecretVault,
    SecretVaultError,
    redact_secret,
)

_ENV_VAR = "HANNA_MODELS_CREDENTIAL_KEY"
_LABEL = "credencial do modelo"

_VALID_KEY = Fernet.generate_key().decode("utf-8")
_OTHER_KEY = Fernet.generate_key().decode("utf-8")


def _vault(key: str | None) -> SecretVault:
    return SecretVault(key, env_var=_ENV_VAR, label=_LABEL)


class TestEncryptDecrypt:
    """Round-trip Fernet e não vazamento do plaintext no ciphertext."""

    def test_roundtrip_returns_original(self) -> None:
        vault = _vault(_VALID_KEY)
        secret = "sk-model-sup3r-s3cret"
        ciphertext = vault.encrypt(secret)
        assert vault.decrypt(ciphertext) == secret

    def test_ciphertext_does_not_contain_plaintext(self) -> None:
        vault = _vault(_VALID_KEY)
        secret = "sk-model-sup3r-s3cret"
        ciphertext = vault.encrypt(secret)
        assert ciphertext != secret
        assert secret.encode("utf-8") not in ciphertext.encode("utf-8")

    def test_available_only_with_key(self) -> None:
        assert _vault(_VALID_KEY).available is True
        assert _vault(None).available is False
        assert _vault("   ").available is False


class TestFailClosed:
    """Sem chave (ou chave inválida) não há caminho em claro (RNF-017)."""

    def test_encrypt_without_key_raises(self) -> None:
        vault = _vault(None)
        with pytest.raises(SecretVaultError):
            vault.encrypt("secret")

    def test_decrypt_without_key_raises(self) -> None:
        vault = _vault(None)
        with pytest.raises(SecretVaultError):
            vault.decrypt("qualquer-coisa")

    def test_empty_key_treated_as_absent(self) -> None:
        vault = _vault("   ")
        with pytest.raises(SecretVaultError):
            vault.encrypt("secret")

    def test_malformed_key_raises_at_construction(self) -> None:
        with pytest.raises(SecretVaultError):
            _vault("not-a-valid-fernet-key")

    def test_decrypt_with_divergent_key_raises(self) -> None:
        ciphertext = _vault(_VALID_KEY).encrypt("secret")
        other = _vault(_OTHER_KEY)
        with pytest.raises(SecretVaultError):
            other.decrypt(ciphertext)


class TestRedaction:
    """Redação de segredo em texto livre (defesa em profundidade — AC-087)."""

    def test_redact_masks_all_occurrences(self) -> None:
        secret = "sk-model-sup3r-s3cret"
        text = f"Authorization: Bearer {secret} (fallback {secret})"
        result = redact_secret(text, [secret])
        assert secret not in result
        assert result.count(REDACTED) == 2

    def test_redact_ignores_empty_secrets(self) -> None:
        assert redact_secret("nada a esconder", ["", ""]) == "nada a esconder"

    def test_redact_leaves_unrelated_text_intact(self) -> None:
        assert redact_secret("chave=publica", ["segredo"]) == "chave=publica"
