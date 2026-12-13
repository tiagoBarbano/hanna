"""Serviço do registry de modelos de inferência (REQ-072/073/078/079).

Regras do domínio:

- CRUD com nome interno único, chave de API opcional criptografada no
  vault dedicado (RNF-017; fail-closed sem ``HANNA_MODELS_CREDENTIAL_KEY``
  ao cadastrar/editar com chave — QA-004);
- RN-030: no máximo um padrão — marcação nova limpa a anterior em
  transação com ``FOR UPDATE`` (defesa em profundidade: índice único
  parcial da V015);
- RN-031: remoção do padrão bloqueada enquanto existirem outros modelos,
  com orientação para marcar outro como padrão primeiro;
- RN-032/AC-093: remoção de modelo em uso realoca as conversas afetadas
  para o padrão na MESMA transação (nenhuma mensagem perdida);
- RN-034/AC-088: endpoints respeitam a restrição de inferência não-loopback
  vigente (``validate_loopback_url`` + ``HANNA_INFERENCE_ALLOW_NON_LOOPBACK``);
- auditoria sem segredo (RNF-018/019 — padrão ``mcp/service.py``);
- QO-002: teste de conexão com chamada mínima de geração
  (``max_tokens=1``) pelo adaptador resolvido do protocolo (RN-036),
  auditado.
"""

# SDD: REQ-072, REQ-073, REQ-078, REQ-079, RN-030, RN-031, RN-032, RN-034
# SDD: RNF-017, RNF-018, AC-086, AC-087, AC-088, AC-093, AC-094, AC-095, QO-002
import time
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urlparse
from uuid import UUID

import asyncpg

from hanna.features.activities.repository import AuditLogRepository
from hanna.features.models.presets import ModelPreset, get_preset
from hanna.features.models.repository import (
    UNSET,
    ConversationRef,
    ModelRecord,
    ModelRepository,
    _Unset,
)
from hanna.inference.client import (
    InferenceClient,
    InferenceError,
    NonLoopbackEndpointError,
    validate_loopback_url,
)
from hanna.inference.factory import adapter_for_protocol
from hanna.shared.db import DatabasePool
from hanna.shared.exceptions import ConflictError, DomainError, NotFoundError
from hanna.shared.logging import get_logger
from hanna.shared.vault import SecretVault, redact_secret

logger = get_logger(__name__)

#: Ação de auditoria de criação de modelo (RNF-018).
MODEL_CREATED_ACTION = "model_created"
#: Ação de auditoria de edição de modelo (RNF-018).
MODEL_UPDATED_ACTION = "model_updated"
#: Ação de auditoria de remoção de modelo (RNF-018).
MODEL_DELETED_ACTION = "model_deleted"
#: Ação de auditoria de marcação de padrão (RN-030).
MODEL_DEFAULT_SET_ACTION = "model_default_set"
#: Ação de auditoria de teste de conexão (QO-002).
MODEL_CONNECTION_TESTED_ACTION = "model_connection_tested"


class ModelEndpointNotAllowedError(DomainError):
    """RN-034: endpoint não-loopback sem o opt-in explícito do dono."""

    status_code = 400

    def __init__(self, message: str) -> None:
        super().__init__(message, code="non_loopback_endpoint")


class ModelVaultUnavailableError(DomainError):
    """QA-004/RNF-017: chave informada sem ``HANNA_MODELS_CREDENTIAL_KEY``.

    Fail-closed: não há caminho em texto claro nem persistência insegura.
    """

    status_code = 400

    def __init__(self, message: str) -> None:
        super().__init__(message, code="credential_key_required")


class ModelValidationError(DomainError):
    """Payload inválido de cadastro/edição (RN-034, presets, nomes)."""

    status_code = 400

    def __init__(self, message: str, code: str = "invalid_model") -> None:
        super().__init__(message, code=code)


def validate_model_base_url(base_url: str, *, allow_non_loopback: bool) -> str:
    """Valida o endpoint de um modelo conforme RN-034.

    Reutiliza integralmente :func:`validate_loopback_url` + o opt-in
    vigente ``HANNA_INFERENCE_ALLOW_NON_LOOPBACK`` (sem novo mecanismo de
    política). Sem o opt-in, apenas endpoints loopback são aceitos.

    Raises:
        ModelEndpointNotAllowedError: violação RN-034 (mensagem clara
            apontando a configuração exigida).
    """
    raw = base_url.strip()
    if not raw:
        raise ModelValidationError("Endpoint do modelo é obrigatório.")
    try:
        if allow_non_loopback:
            parsed = urlparse(raw)
            if parsed.scheme not in {"http", "https"} or not parsed.hostname:
                raise NonLoopbackEndpointError(
                    "Endpoint do modelo deve ser http(s) com host."
                )
        else:
            validate_loopback_url(raw)
    except NonLoopbackEndpointError as exc:
        raise ModelEndpointNotAllowedError(
            "Endpoint de modelo precisa ser loopback (RN-034): para cadastrar "
            "endpoints de rede, ative explicitamente o opt-in do dono "
            "HANNA_INFERENCE_ALLOW_NON_LOOPBACK=true. Detalhe: "
            f"{exc}"
        ) from exc
    return raw


@dataclass(frozen=True)
class _ResolvedFields:
    """Campos resolvidos do cadastro genérico (sem preset)."""

    protocol: str
    provider: str
    base_url: str


class ModelsService:
    """Operações do registry de modelos (REQ-072/073/078/079)."""

    def __init__(
        self,
        pool: DatabasePool,
        repository: ModelRepository,
        audit: AuditLogRepository,
        *,
        vault: SecretVault,
        allow_non_loopback: bool,
        client_factory: Callable[..., InferenceClient] = InferenceClient,
    ) -> None:
        self._pool = pool
        self._repo = repository
        self._audit = audit
        self._vault = vault
        self._allow_non_loopback = allow_non_loopback
        self._client_factory = client_factory

    # ------------------------------------------------------------------ leitura

    async def list_models(self) -> list[ModelRecord]:
        """Lista modelos com contagem de conversas (REQ-073/QA-005)."""
        return await self._repo.list_all()

    async def get_model(self, model_id: UUID) -> ModelRecord:
        model = await self._repo.get(model_id)
        if model is None:
            msg = f"modelo {model_id} não encontrado"
            raise NotFoundError(msg)
        return model

    # ----------------------------------------------------------------- escrita

    async def create_model(
        self,
        *,
        name: str,
        display_name: str | None,
        preset_key: str | None,
        protocol: str | None,
        provider: str | None,
        base_url: str | None,
        api_key: str | None,
        is_default: bool,
        actor: str = "user",
    ) -> ModelRecord:
        """Cadastra um modelo (REQ-072/AC-086; preset — AC-096).

        Raises:
            ModelValidationError: preset desconhecido ou campos ausentes/
                conflitantes.
            ModelEndpointNotAllowedError: RN-034 sem opt-in.
            ModelVaultUnavailableError: chave informada sem vault (QA-004).
            ConflictError: nome interno já existe.
        """
        resolved = self._resolve_creation_fields(
            preset_key=preset_key,
            protocol=protocol,
            provider=provider,
            base_url=base_url,
        )
        encrypted_key = self._encrypt_secret(api_key)
        async with self._pool.transaction() as conn:
            if await self._repo.get_by_name(name) is not None:
                msg = f"já existe um modelo com o nome interno '{name}'"
                raise ConflictError(msg, code="duplicate_name")
            try:
                record = await self._repo.create(
                    conn,
                    name=name,
                    display_name=display_name or name,
                    protocol=resolved.protocol,
                    provider=resolved.provider,
                    base_url=resolved.base_url,
                    api_key_encrypted=encrypted_key,
                )
            except asyncpg.UniqueViolationError as exc:
                # Corrida entre duas criações do mesmo nome: o UNIQUE da
                # V015 é a defesa final (RN-030 é o índice do padrão).
                msg = f"já existe um modelo com o nome interno '{name}'"
                raise ConflictError(msg, code="duplicate_name") from exc
            if is_default:
                await self._mark_default(conn, record.id)
            await self._audit.record(
                actor=actor,
                action=MODEL_CREATED_ACTION,
                target=str(record.id),
                payload={
                    "name": record.name,
                    "provider": record.provider,
                    "protocol": record.protocol,
                    "is_default": is_default,
                    "has_api_key": encrypted_key is not None,
                },
                conn=conn,
            )
        logger.info(
            "model_created",
            model_id=str(record.id),
            name=record.name,
            provider=record.provider,
        )
        return record

    async def update_model(
        self,
        model_id: UUID,
        *,
        display_name: str | None,
        base_url: str | None,
        api_key: str | None,
        is_default: bool | None,
        actor: str = "user",
    ) -> ModelRecord:
        """Edita um modelo (REQ-073; ``name`` é imutável).

        ``api_key``: ``None`` mantém a atual; string substitui
        (criptografada — RNF-017).
        """
        async with self._pool.transaction() as conn:
            await self._repo.lock_for_update(conn, model_id)
            current = await self._repo.get(model_id)
            if current is None:
                msg = f"modelo {model_id} não encontrado"
                raise NotFoundError(msg)
            changes: dict[str, object] = {}
            new_base_url: str | None = None
            if base_url is not None:
                new_base_url = validate_model_base_url(
                    base_url, allow_non_loopback=self._allow_non_loopback
                )
                changes["base_url"] = new_base_url
            new_key: str | None | _Unset = UNSET
            if isinstance(api_key, str):
                new_key = self._encrypt_secret(api_key)
                changes["api_key_changed"] = True
            record = await self._repo.update(
                conn,
                model=current,
                display_name=display_name,
                base_url=new_base_url,
                api_key_encrypted=new_key,
            )
            if is_default:
                await self._mark_default(conn, model_id)
                changes["is_default"] = True
            elif is_default is False and current.is_default:
                # RN-031: o registry deve sempre ter ao menos um padrão —
                # desmarcar o atual exigiria marcar outro primeiro.
                raise ConflictError(
                    "O modelo padrão não pode perder a marcação enquanto não "
                    "houver substituto: marque outro modelo como padrão "
                    "primeiro (RN-031).",
                    code="default_model_required",
                )
            await self._audit.record(
                actor=actor,
                action=MODEL_UPDATED_ACTION,
                target=str(model_id),
                payload={"name": current.name, **changes},
                conn=conn,
            )
        logger.info("model_updated", model_id=str(model_id))
        return record

    async def set_default(self, model_id: UUID, *, actor: str = "user") -> ModelRecord:
        """Marca um modelo como padrão (RN-030/AC-090)."""
        async with self._pool.transaction() as conn:
            await self._repo.lock_for_update(conn, model_id)
            current = await self._repo.get(model_id)
            if current is None:
                msg = f"modelo {model_id} não encontrado"
                raise NotFoundError(msg)
            await self._mark_default(conn, model_id)
            await self._audit.record(
                actor=actor,
                action=MODEL_DEFAULT_SET_ACTION,
                target=str(model_id),
                payload={"name": current.name},
                conn=conn,
            )
        logger.info("model_default_set", model_id=str(model_id))
        return current

    async def delete_model(self, model_id: UUID, *, actor: str = "user") -> int:
        """Remove um modelo realocando conversas afetadas (REQ-078/RN-032).

        RN-031/AC-094: remoção do padrão é bloqueada enquanto existirem
        outros modelos (orientação para marcar outro como padrão).

        Returns:
            Quantidade de conversas realocadas para o padrão (AC-093).
        """
        async with self._pool.transaction() as conn:
            await self._repo.lock_for_update(conn, model_id)
            current = await self._repo.get(model_id)
            if current is None:
                msg = f"modelo {model_id} não encontrado"
                raise NotFoundError(msg)
            total = await self._repo.count_all()
            if total <= 1:
                # SDD: RN-031 — o registry deve sempre ter ao menos um
                # modelo padrão; o último modelo não pode ser removido
                # (decisão do dono no gate codeReview, achado R-2).
                raise ConflictError(
                    "O último modelo não pode ser removido: o registry "
                    "deve sempre ter ao menos um modelo. Cadastre outro "
                    "modelo antes de remover este (RN-031).",
                    code="last_model_in_use",
                )
            if current.is_default:
                raise ConflictError(
                    "O modelo padrão não pode ser removido enquanto "
                    "existirem outros modelos: marque outro como padrão "
                    "primeiro (RN-031).",
                    code="default_model_in_use",
                )
            default = await self._repo.get_default()
            default_id = None if current.is_default else (
                default.id if default is not None else None
            )
            reassigned = await self._repo.reassess_conversations(
                conn, model_id=model_id, default_id=default_id
            )
            await self._audit.record(
                actor=actor,
                action=MODEL_DELETED_ACTION,
                target=str(model_id),
                payload={
                    "name": current.name,
                    "reassigned_conversations": reassigned,
                },
                conn=conn,
            )
            await self._repo.delete(conn, model_id)
        logger.info(
            "model_deleted",
            model_id=str(model_id),
            reassigned_conversations=reassigned,
        )
        return reassigned

    # -------------------------------------------------------------- conexão

    async def test_connection(self, model_id: UUID) -> tuple[bool, str, int | None]:
        """Teste de conexão (QO-002): chamada mínima de geração auditada.

        Faz uma geração ``max_tokens=1`` pelo adaptador resolvido do
        protocolo do modelo (RN-036 — mesma superfície do uso real,
        decisão QO-002(a)), com o resultado auditado **sem segredo**
        (RNF-017/018).

        Returns:
            ``(ok, detalhe, latência_ms)`` — falhas viram ``ok=False`` com
            detalhe claro (sem exceção): o teste informa, não derruba.
        """
        model = await self.get_model(model_id)
        # QA-003: modelo Copilot autentica com o token GitHub vinculado à
        # linha; sem conexão, o teste informa o caminho (não derruba).
        if model.provider == "copilot" and model.github_token_encrypted is None:
            detail = (
                "O modelo Copilot requer conexão com GitHub: use o botão "
                "\"Conectar com GitHub\" em /models antes de testar."
            )
            await self._audit.record(
                actor="user",
                action=MODEL_CONNECTION_TESTED_ACTION,
                target=str(model_id),
                payload={"name": model.name, "ok": False},
            )
            return False, detail, None
        api_key = self._resolve_test_credential(model)
        started = time.monotonic()
        ok = True
        detail = "Conexão OK: geração mínima respondida."
        try:
            client = self._client_factory(
                model.base_url,
                model=model.name,
                api_key=api_key,
                adapter=adapter_for_protocol(model.protocol),
                timeout_seconds=15.0,
                connect_timeout_seconds=5.0,
                max_retries=0,
                allow_non_loopback=self._allow_non_loopback,
            )
            try:
                await client.complete(
                    [{"role": "user", "content": "ping"}], max_tokens=1
                )
            finally:
                await client.aclose()
        except (InferenceError, NonLoopbackEndpointError) as exc:
            ok = False
            detail = _sanitize_error(str(exc), api_key)
        latency_ms = int((time.monotonic() - started) * 1000)
        await self._audit.record(
            actor="user",
            action=MODEL_CONNECTION_TESTED_ACTION,
            target=str(model_id),
            payload={"name": model.name, "ok": ok, "latency_ms": latency_ms},
        )
        logger.info(
            "model_connection_tested", model_id=str(model_id), ok=ok,
            latency_ms=latency_ms,
        )
        return ok, detail, latency_ms

    async def usage(
        self, model_id: UUID, *, limit: int = 200
    ) -> tuple[int, list[ConversationRef]]:
        """Uso do modelo por conversas (pré-remoção — REQ-078/AC-093)."""
        await self.get_model(model_id)  # valida existência (404)
        total = await self._repo.count_conversations(model_id)
        refs = await self._repo.list_conversations(model_id, limit=limit)
        return total, refs

    # -------------------------------------------------------------- privados

    def _resolve_creation_fields(
        self,
        *,
        preset_key: str | None,
        protocol: str | None,
        provider: str | None,
        base_url: str | None,
    ) -> ModelPreset | _ResolvedFields:
        if preset_key is not None:
            preset = get_preset(preset_key)
            if preset is None:
                raise ModelValidationError(
                    f"preset desconhecido: '{preset_key}'.",
                    code="unknown_preset",
                )
            # Conflito preset × campos explícitos → recusa clara.
            if protocol is not None and protocol != preset.protocol:
                raise ModelValidationError(
                    f"protocolo informado conflita com o preset '{preset_key}'.",
                    code="preset_conflict",
                )
            if provider is not None and provider != preset.provider:
                raise ModelValidationError(
                    f"provedor informado conflita com o preset '{preset_key}'.",
                    code="preset_conflict",
                )
            if base_url is not None and base_url.strip() != preset.base_url:
                raise ModelValidationError(
                    f"endpoint informado conflita com o preset '{preset_key}'.",
                    code="preset_conflict",
                )
            validate_model_base_url(
                preset.base_url, allow_non_loopback=self._allow_non_loopback
            )
            return preset
        resolved_protocol = protocol or "openai_compatible"
        resolved_provider = provider or "generic"
        if base_url is None:
            raise ModelValidationError(
                "Informe o endpoint (base_url) ou escolha um preset.",
                code="base_url_required",
            )
        validated = validate_model_base_url(
            base_url, allow_non_loopback=self._allow_non_loopback
        )
        return _ResolvedFields(
            protocol=resolved_protocol,
            provider=resolved_provider,
            base_url=validated,
        )

    def _encrypt_secret(self, secret: str | None) -> str | None:
        """Criptografa chave de API informada (fail-closed sem vault)."""
        if secret is None or not secret.strip():
            return None
        if not self._vault.available:
            raise ModelVaultUnavailableError(
                "HANNA_MODELS_CREDENTIAL_KEY ausente: não é possível cadastrar "
                "modelo com chave de API (fail-closed — RNF-017). Gere a "
                "chave e configure-a para prosseguir."
            )
        return self._vault.encrypt(secret)

    def _resolve_test_credential(self, model: ModelRecord) -> str | None:
        """Credencial do teste de conexão (QA-003 — Copilot usa token GitHub)."""
        if model.github_token_encrypted is not None:
            if not self._vault.available:
                raise ModelVaultUnavailableError(
                    "HANNA_MODELS_CREDENTIAL_KEY ausente: não é possível usar "
                    "o token GitHub salvo no modelo (fail-closed — RNF-019)."
                )
            return self._vault.decrypt(model.github_token_encrypted)
        return self._decrypt_secret(model)

    def _decrypt_secret(self, model: ModelRecord) -> str | None:
        """Decriptografa a chave salva do modelo (None quando ausente)."""
        if model.api_key_encrypted is None:
            return None
        if not self._vault.available:
            raise ModelVaultUnavailableError(
                "HANNA_MODELS_CREDENTIAL_KEY ausente: não é possível usar o "
                "modelo com chave de API salva (fail-closed — RNF-017)."
            )
        return self._vault.decrypt(model.api_key_encrypted)

    async def _mark_default(self, conn: asyncpg.Connection, model_id: UUID) -> None:
        """RN-030: limpa o padrão anterior e marca o novo (mesma transação)."""
        await self._repo.clear_default(conn)
        await self._repo.set_default(conn, model_id)


def _sanitize_error(message: str, api_key: str | None) -> str:
    """Trunca e redige o erro de conexão (sem vazar segredo — RNF-017)."""
    safe = redact_secret(message, [api_key] if api_key else [])
    if len(safe) > 300:
        safe = safe[:300] + "…"
    return safe
