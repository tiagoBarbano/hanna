"""Vault de credenciais dos servidores MCP externos (Fernet).

Criptografia em repouso das credenciais (tokens do GitHub/Jira/Figma etc.):
a chave (``HANNA_MCP_CREDENTIAL_KEY``, 32 bytes base64) vive **fora do
banco**; salvamento/leitura sem chave é fail-closed (REQ-068). A API nunca
retorna a credencial após salva; o módulo também expõe a redação de
representações de segredos em textos livres (resultados, logs, auditoria,
notificações — decisão 7 do plano, padrão Nod).

# SDD: REQ-068, RNF-015, AC-081
"""

from collections.abc import Iterable

from cryptography.fernet import Fernet, InvalidToken

#: Marcador aplicado no lugar de um segredo redigido.
REDACTED = "<redacted>"


class McpVaultError(Exception):
    """Falha ao operar o vault de credenciais (fail-closed — REQ-068)."""


class McpVault:
    """Criptografia Fernet em repouso + redação de segredos.

    A chave é informada no construct a partir de ``HANNA_MCP_CREDENTIAL_KEY``.
    Chave ausente/vazia → vault indisponível (``available`` False) e qualquer
    uso de ``encrypt``/``decrypt`` levanta :class:`McpVaultError` (não há
    fallback em claro). Chave malformada → erro no construct.
    """

    def __init__(self, key: str | None) -> None:
        self._fernet: Fernet | None = None
        if key is not None and key.strip():
            try:
                self._fernet = Fernet(key.strip().encode("utf-8"))
            except (ValueError, TypeError) as exc:
                raise McpVaultError(
                    "HANNA_MCP_CREDENTIAL_KEY inválida (esperado 32 bytes "
                    "base64 urlsafe — gere com ``python3 -c \"from "
                    "cryptography.fernet import Fernet; "
                    "print(Fernet.generate_key().decode())\"``)."
                ) from exc

    @property
    def available(self) -> bool:
        """True quando há chave configurada e o vault está operante."""
        return self._fernet is not None

    def encrypt(self, plaintext: str) -> str:
        """Criptografa uma credencial; sem chave → fail-closed (REQ-068)."""
        if self._fernet is None:
            raise McpVaultError(
                "HANNA_MCP_CREDENTIAL_KEY ausente: não é possível salvar a "
                "credencial do servidor MCP (fail-closed — REQ-068)."
            )
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")

    def decrypt(self, ciphertext: str) -> str:
        """Decriptografa uma credencial; sem chave/-token inválido → erro.

        Raises:
            McpVaultError: sem chave configurada, ciphertext corrompido ou a
                chave atual não corresponde àquela usada na criptografia.
        """
        if self._fernet is None:
            raise McpVaultError(
                "HANNA_MCP_CREDENTIAL_KEY ausente: não é possível usar a "
                "credencial do servidor MCP (fail-closed — REQ-068)."
            )
        try:
            return self._fernet.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
        except InvalidToken as exc:
            raise McpVaultError(
                "credencial MCP corrompida ou chave divergente da original."
            ) from exc


def redact(text: str, secrets_to_hide: Iterable[str]) -> str:
    """Substitui ocorrências de segredos conhecidos por :data:`REDACTED`.

    Defesa em profundidade (RNF-015/AC-081): quando um valor sensível puder
    ter vazado para um texto livre (resultado de ferramenta, mensagem de
    erro de um servidor externo, payload de auditoria), este utilitário
    garante que representações reais do segredo não sejam expostas.
    Segredos vazios são ignorados.

    Args:
        text: Texto possivelmente contendo segredos.
        secrets_to_hide: Valores reais a redigir (ex.: credencial de
            conector, token bearer).

    Returns:
        Texto com cada ocorrência de cada segredo substituída por
        ``<redacted>``.
    """
    result = text
    for secret in secrets_to_hide:
        if secret:
            result = result.replace(secret, REDACTED)
    return result
