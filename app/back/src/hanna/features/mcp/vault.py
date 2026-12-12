"""Vault de credenciais dos servidores MCP externos (Fernet).

Criptografia em repouso das credenciais (tokens do GitHub/Jira/Figma etc.):
a chave (``HANNA_MCP_CREDENTIAL_KEY``, 32 bytes base64) vive **fora do
banco**; salvamento/leitura sem chave é fail-closed (REQ-068). A API nunca
retorna a credencial após salva; o módulo também expõe a redação de
representações de segredos em textos livres (resultados, logs, auditoria,
notificações — decisão 7 do plano, padrão Nod).

A implementação vive em :mod:`hanna.shared.vault` (vault genérico
compartilhado com o registry de modelos — plano de
``ux-navegacao-selecao-modelo`` §1.2: chave DEDICADA por domínio, blast
radius separado); este módulo delega mantendo a API pública histórica
(:class:`McpVault`, :class:`McpVaultError`, :func:`redact`).

# SDD: REQ-068, RNF-015, AC-081
"""

from collections.abc import Iterable

from hanna.shared.vault import REDACTED, SecretVault, SecretVaultError, redact_secret

__all__ = ["REDACTED", "McpVault", "McpVaultError", "redact"]

#: Nome da variável de ambiente da chave MCP (domínio MCP).
_MCP_KEY_ENV = "HANNA_MCP_CREDENTIAL_KEY"


class McpVaultError(SecretVaultError):
    """Falha ao operar o vault de credenciais MCP (fail-closed — REQ-068)."""


class McpVault:
    """Criptografia Fernet em repouso + redação de segredos (domínio MCP).

    A chave é informada no construct a partir de ``HANNA_MCP_CREDENTIAL_KEY``.
    Chave ausente/vazia → vault indisponível (``available`` False) e qualquer
    uso de ``encrypt``/``decrypt`` levanta :class:`McpVaultError` (não há
    fallback em claro). Chave malformada → erro no construct.
    """

    def __init__(self, key: str | None) -> None:
        try:
            self._inner = SecretVault(
                key, env_var=_MCP_KEY_ENV, label="credencial do servidor MCP"
            )
        except SecretVaultError as exc:
            raise McpVaultError(str(exc)) from exc

    @property
    def available(self) -> bool:
        """True quando há chave configurada e o vault está operante."""
        return self._inner.available

    def encrypt(self, plaintext: str) -> str:
        """Criptografa uma credencial; sem chave → fail-closed (REQ-068)."""
        try:
            return self._inner.encrypt(plaintext)
        except SecretVaultError as exc:
            raise McpVaultError(str(exc)) from exc

    def decrypt(self, ciphertext: str) -> str:
        """Decriptografa uma credencial; sem chave/-token inválido → erro.

        Raises:
            McpVaultError: sem chave configurada, ciphertext corrompido ou a
                chave atual não corresponde àquela usada na criptografia.
        """
        try:
            return self._inner.decrypt(ciphertext)
        except SecretVaultError as exc:
            raise McpVaultError(str(exc)) from exc


def redact(text: str, secrets_to_hide: Iterable[str]) -> str:
    """Substitui ocorrências de segredos conhecidos por :data:`REDACTED`.

    Alias histórico de :func:`hanna.shared.vault.redact_secret` — mantém a
    API pública do domínio MCP (defesa em profundidade, RNF-015/AC-081).
    """
    return redact_secret(text, secrets_to_hide)
