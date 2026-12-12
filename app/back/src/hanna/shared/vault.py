"""Vault genérico de credenciais (Fernet, fail-closed) + redação de segredos.

Criptografia em repouso de credenciais de diferentes domínios (conectores
MCP, registry de modelos): a chave vive **fora do banco**, em variável de
ambiente dedicada por domínio (``HANNA_MCP_CREDENTIAL_KEY`` ou
``HANNA_MODELS_CREDENTIAL_KEY`` — blast radius separado, decisão do plano
de ``ux-navegacao-selecao-modelo`` §1.2). Salvamento/leitura sem chave é
**fail-closed** — não há fallback em texto claro.

O módulo também expõe a redação de representações de segredos em textos
livres (resultados, logs, auditoria, notificações) como defesa em
profundidade.

# SDD: RNF-017, RNF-019, AC-087 (vault genérico — ux-navegacao-selecao-modelo)
"""

from collections.abc import Iterable

from cryptography.fernet import Fernet, InvalidToken

#: Marcador aplicado no lugar de um segredo redigido.
REDACTED = "<redacted>"

#: Dica de geração de chave válida (32 bytes base64 urlsafe).
_KEY_HINT = (
    "esperado 32 bytes base64 urlsafe — gere com ``python3 -c \"from "
    "cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\"``"
)


class SecretVaultError(Exception):
    """Falha ao operar o vault de credenciais (fail-closed)."""


class SecretVault:
    """Criptografia Fernet em repouso de um domínio de credenciais.

    A chave é informada no construct (ex.: ``HANNA_MODELS_CREDENTIAL_KEY``).
    Chave ausente/vazia → vault indisponível (``available`` False) e
    qualquer uso de ``encrypt``/``decrypt`` levanta :class:`SecretVaultError`
    (não há fallback em claro). Chave malformada → erro no construct.

    Args:
        key: Chave Fernet (32 bytes base64 urlsafe) ou ``None``/vazia quando
            o vault está desabilitado.
        env_var: Nome da variável de ambiente da chave (mensagens de erro).
        label: Rótulo do domínio nas mensagens (ex.: "credencial do modelo").
    """

    def __init__(self, key: str | None, *, env_var: str, label: str) -> None:
        self._env_var = env_var
        self._label = label
        self._fernet: Fernet | None = None
        if key is not None and key.strip():
            try:
                self._fernet = Fernet(key.strip().encode("utf-8"))
            except (ValueError, TypeError) as exc:
                raise SecretVaultError(
                    f"{env_var} inválida ({_KEY_HINT})."
                ) from exc

    @property
    def available(self) -> bool:
        """True quando há chave configurada e o vault está operante."""
        return self._fernet is not None

    def encrypt(self, plaintext: str) -> str:
        """Criptografa uma credencial; sem chave → fail-closed."""
        if self._fernet is None:
            raise SecretVaultError(
                f"{self._env_var} ausente: não é possível salvar a "
                f"{self._label} (fail-closed)."
            )
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")

    def decrypt(self, ciphertext: str) -> str:
        """Decriptografa uma credencial; sem chave/token inválido → erro.

        Raises:
            SecretVaultError: sem chave configurada, ciphertext corrompido
                ou a chave atual não corresponde àquela usada na
                criptografia.
        """
        if self._fernet is None:
            raise SecretVaultError(
                f"{self._env_var} ausente: não é possível usar a "
                f"{self._label} (fail-closed)."
            )
        try:
            return self._fernet.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
        except InvalidToken as exc:
            raise SecretVaultError(
                f"{self._label} corrompida ou chave divergente da original."
            ) from exc


def redact_secret(text: str, secrets_to_hide: Iterable[str]) -> str:
    """Substitui ocorrências de segredos conhecidos por :data:`REDACTED`.

    Defesa em profundidade: quando um valor sensível puder ter vazado para
    um texto livre (resultado de ferramenta, mensagem de erro de um serviço
    externo, payload de auditoria), este utilitário garante que
    representações reais do segredo não sejam expostas. Segredos vazios são
    ignorados.

    Args:
        text: Texto possivelmente contendo segredos.
        secrets_to_hide: Valores reais a redigir (ex.: chave de API, token).

    Returns:
        Texto com cada ocorrência de cada segredo substituída por
        ``<redacted>``.
    """
    result = text
    for secret in secrets_to_hide:
        if secret:
            result = result.replace(secret, REDACTED)
    return result
