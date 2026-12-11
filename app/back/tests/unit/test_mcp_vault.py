"""Testes unitários do vault de credenciais MCP (Fernet + redação).

Cobre AC-081 (unitário): round-trip de criptografia, fail-closed sem chave
(não há fallback em claro), chave malformada/divergente e a redação de
representações de segredo em textos livres (defesa em profundidade).

# SDD: REQ-068, RNF-015, AC-081
"""

import pytest
from cryptography.fernet import Fernet

from hanna.features.mcp.vault import (
    REDACTED,
    McpVault,
    McpVaultError,
    redact,
)

_VALID_KEY = Fernet.generate_key().decode("utf-8")
_OTHER_KEY = Fernet.generate_key().decode("utf-8")


class TestEncryptDecrypt:
    """Round-trip Fernet e não vazamento do plaintext no ciphertext."""

    def test_roundtrip_returns_original(self) -> None:
        vault = McpVault(_VALID_KEY)
        secret = "ghp_sup3r_s3cret_token_123"
        ciphertext = vault.encrypt(secret)
        assert vault.decrypt(ciphertext) == secret

    def test_ciphertext_does_not_contain_plaintext(self) -> None:
        vault = McpVault(_VALID_KEY)
        secret = "ghp_sup3r_s3cret_token_123"
        ciphertext = vault.encrypt(secret)
        assert ciphertext != secret
        assert secret.encode("utf-8") not in ciphertext.encode("utf-8")

    def test_available_only_with_key(self) -> None:
        assert McpVault(_VALID_KEY).available is True
        assert McpVault(None).available is False
        assert McpVault("   ").available is False


class TestFailClosed:
    """Sem chave (ou chave inválida) não há caminho em claro (REQ-068)."""

    def test_encrypt_without_key_raises(self) -> None:
        vault = McpVault(None)
        with pytest.raises(McpVaultError):
            vault.encrypt("secret")

    def test_decrypt_without_key_raises(self) -> None:
        vault = McpVault(None)
        with pytest.raises(McpVaultError):
            vault.decrypt("qualquer-coisa")

    def test_empty_key_treated_as_absent(self) -> None:
        vault = McpVault("   ")
        with pytest.raises(McpVaultError):
            vault.encrypt("secret")

    def test_malformed_key_raises_at_construction(self) -> None:
        with pytest.raises(McpVaultError):
            McpVault("not-a-valid-fernet-key")

    def test_decrypt_with_divergent_key_raises(self) -> None:
        ciphertext = McpVault(_VALID_KEY).encrypt("secret")
        other = McpVault(_OTHER_KEY)
        with pytest.raises(McpVaultError):
            other.decrypt(ciphertext)


class TestRedaction:
    """Redação de segredo em texto livre (defesa em profundidade — AC-081)."""

    def test_redact_masks_all_occurrences(self) -> None:
        secret = "ghp_sup3r_s3cret"
        text = f"Authorization: Bearer {secret} (fallback {secret})"
        result = redact(text, [secret])
        assert secret not in result
        assert result.count(REDACTED) == 2

    def test_redact_ignores_empty_secrets(self) -> None:
        assert redact("nada a esconder", ["", ""]) == "nada a esconder"

    def test_redact_leaves_unrelated_text_intact(self) -> None:
        assert redact("chave=publica", ["segredo"]) == "chave=publica"
