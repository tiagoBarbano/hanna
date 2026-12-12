"""Device flow GitHub para o preset Copilot (REQ-080 — Marco 10).

State machine do fluxo "Conectar com GitHub" executada **no backend**
(decisão da análise §6 do plano — não expõe ``client_id`` a CORS nem faz
polling no navegador):

- ``POST /models/copilot/connect`` — solicita device code ao GitHub
  (``POST github.com/login/device/code``) e devolve ``user_code``/
  ``verification_uri``/``interval``/``expires_in``;
- ``GET /models/copilot/connection`` — a cada chamada faz **um** poll do
  grant (``POST github.com/login/oauth/access_token``,
  ``grant=device_code``); a UI faz o polling periódico. Estados:
  ``pending`` | ``authorized`` | ``expired`` | ``error``.

Invariantes de segurança (QA-002/QA-003, RNF-019, RN-037):

- o grant pendente vive **em memória**, um pendente por vez — expiração
  natural ou restart da API invalida o pendente e o usuário reinicia o
  fluxo com mensagem clara ("conexão reiniciada"); nada sensível é
  persistido antes da conclusão;
- o token só é persistido em ``inference_models.github_token_*``
  **criptografado** (vault dedicado ``HANNA_MODELS_CREDENTIAL_KEY`` —
  fail-closed sem chave) e **vinculado à linha de modelo** de provedor
  ``copilot`` já cadastrado (conexão só existe a partir dela);
- tokens nunca aparecem em logs, auditoria ou respostas (RNF-019);
- egress de AUTENTICAÇÃO (github.com) exige o opt-in dedicado
  ``HANNA_COPILOT_DEVICE_FLOW_ENABLED`` (default ``false``, fail-closed)
  e ``HANNA_COPILOT_GITHUB_CLIENT_ID`` configurado — separado do desvio
  de inferência não-loopback (RN-034).
"""

# SDD: REQ-080, RNF-019, RN-037, AC-097, QA-002, QA-003
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import httpx

from hanna.features.activities.repository import AuditLogRepository
from hanna.features.models.repository import ModelRepository
from hanna.shared.db import DatabasePool
from hanna.shared.exceptions import DomainError, NotFoundError
from hanna.shared.logging import get_logger
from hanna.shared.vault import SecretVault

logger = get_logger(__name__)

#: Endpoint de solicitação de device code (OAuth device flow do GitHub).
GITHUB_DEVICE_CODE_URL = "https://github.com/login/device/code"
#: Endpoint de concessão de token (poll do grant).
GITHUB_TOKEN_URL = "https://github.com/login/oauth/access_token"
#: Escopo mínimo da API do Copilot para o app do dono (plano §1.4).
DEVICE_FLOW_SCOPE = "copilot"
#: Incremento de ``interval`` quando o GitHub responde ``slow_down``
#: (OAuth device flow §3.3 — "the interval MUST be increased by 5").
SLOW_DOWN_STEP_SECONDS = 5
#: Ações de auditoria do fluxo (payloads SEMPRE sem token — RNF-019).
COPILOT_CONNECT_STARTED_ACTION = "copilot_connect_started"
COPILOT_CONNECTION_AUTHORIZED_ACTION = "copilot_connection_authorized"


class CopilotDeviceFlowError(DomainError):
    """Erro do device flow GitHub com código estável."""

    def __init__(self, message: str, code: str, status_code: int = 400) -> None:
        super().__init__(message, code=code)
        self.status_code = status_code


class DeviceFlowDisabledError(CopilotDeviceFlowError):
    """Opt-in ``HANNA_COPILOT_DEVICE_FLOW_ENABLED`` desligado (fail-closed)."""

    def __init__(self) -> None:
        super().__init__(
            "O device flow do GitHub Copilot está desativado: ative "
            "explicitamente HANNA_COPILOT_DEVICE_FLOW_ENABLED=true para "
            "permitir o egress de autenticação a github.com.",
            code="device_flow_disabled",
            status_code=403,
        )


class DeviceFlowNotConfiguredError(CopilotDeviceFlowError):
    """``HANNA_COPILOT_GITHUB_CLIENT_ID`` ausente (app do dono não criado)."""

    def __init__(self) -> None:
        super().__init__(
            "HANNA_COPILOT_GITHUB_CLIENT_ID não configurado: crie o app "
            "OAuth do GitHub do dono (device flow habilitado) e informe o "
            "client ID público para habilitar a conexão.",
            code="device_flow_not_configured",
            status_code=503,
        )


class DeviceFlowUnavailableError(CopilotDeviceFlowError):
    """Falha transitória de comunicação com o GitHub (grant preservado)."""

    def __init__(self, detail: str) -> None:
        super().__init__(
            f"Não foi possível falar com o GitHub agora: {detail}. "
            "Tente novamente.",
            code="device_flow_unavailable",
            status_code=502,
        )


class NoPendingConnectionError(CopilotDeviceFlowError):
    """Nenhum grant pendente (QA-002 — reinicie o fluxo em ``/models``)."""

    def __init__(self) -> None:
        super().__init__(
            "Nenhuma conexão em andamento: a conexão foi reiniciada ou já "
            "concluída. Inicie novamente em /models.",
            code="no_pending_connection",
            status_code=404,
        )


@dataclass(frozen=True)
class DeviceCodeInfo:
    """Resultado do início do device flow (sem segredo — QA-002)."""

    model_id: UUID
    user_code: str
    verification_uri: str
    interval: int
    expires_in: int


@dataclass(frozen=True)
class ConnectionPollResult:
    """Resultado de um poll do grant (estados do plano §1.4)."""

    state: str  # pending | authorized | expired | error
    model_id: UUID | None = None
    user_code: str | None = None
    verification_uri: str | None = None
    interval: int | None = None
    #: Segundos restantes do pendente (quando ``pending``).
    expires_in: int | None = None
    detail: str | None = None
    github_token_expires_at: datetime | None = None


@dataclass
class _PendingGrant:
    """Grant pendente em memória (QA-002 — um por vez, nada persistido)."""

    model_id: UUID
    device_code: str
    user_code: str
    verification_uri: str
    interval: int
    expires_at: float  # epoch seconds (time.time())


class CopilotDeviceFlow:
    """State machine do device flow GitHub (REQ-080/QA-002/QA-003)."""

    def __init__(
        self,
        pool: DatabasePool,
        *,
        repository: ModelRepository,
        audit: AuditLogRepository,
        vault: SecretVault,
        client_id: str | None,
        enabled: bool,
        http_client: httpx.AsyncClient | None = None,
        now: Callable[[], float] = time.time,
    ) -> None:
        self._pool = pool
        self._repo = repository
        self._audit = audit
        self._vault = vault
        self._client_id = client_id
        self._enabled = enabled
        self._http = http_client
        self._owns_http = http_client is None
        self._now = now
        #: QA-002: UM pendente por vez, em memória (restart invalida).
        self._pending: _PendingGrant | None = None

    async def aclose(self) -> None:
        """Fecha o cliente HTTP se criado internamente (shutdown)."""
        if self._http is not None and self._owns_http:
            await self._http.aclose()

    # ------------------------------------------------------------------ API

    async def start_connect(
        self, model_id: UUID, *, actor: str = "user"
    ) -> DeviceCodeInfo:
        """Inicia o device flow para um modelo Copilot já cadastrado.

        Raises:
            DeviceFlowDisabledError: opt-in desligado (fail-closed).
            DeviceFlowNotConfiguredError: ``client_id`` ausente.
            NotFoundError: modelo inexistente.
            CopilotDeviceFlowError: modelo não-Copilot ou falha no GitHub.
        """
        if not self._enabled:
            raise DeviceFlowDisabledError()
        if self._client_id is None or not self._client_id.strip():
            raise DeviceFlowNotConfiguredError()
        record = await self._repo.get(model_id)
        if record is None:
            msg = f"modelo {model_id} não encontrado"
            raise NotFoundError(msg)
        if record.provider != "copilot":
            raise CopilotDeviceFlowError(
                "A conexão com GitHub só existe para modelos Copilot: "
                "cadastre um modelo do preset GitHub Copilot antes.",
                code="model_not_copilot",
            )
        data = await self._request_device_code()
        self._pending = _PendingGrant(
            model_id=model_id,
            device_code=str(data["device_code"]),
            user_code=str(data["user_code"]),
            verification_uri=str(data["verification_uri"]),
            interval=max(1, int(data.get("interval", 5))),
            expires_at=self._now() + float(data.get("expires_in", 900)),
        )
        # Auditoria sem segredo (QA-002: user_code não é persistido aqui;
        # apenas a intenção de conexão é registrada).
        await self._audit.record(
            actor=actor,
            action=COPILOT_CONNECT_STARTED_ACTION,
            target=str(model_id),
            payload={"name": record.name, "provider": record.provider},
        )
        logger.info("copilot_connect_started", model_id=str(model_id))
        return DeviceCodeInfo(
            model_id=model_id,
            user_code=self._pending.user_code,
            verification_uri=self._pending.verification_uri,
            interval=self._pending.interval,
            expires_in=max(0, int(self._pending.expires_at - self._now())),
        )

    async def poll_connection(self) -> ConnectionPollResult:
        """Um poll do grant pendente (chamado pelo polling periódico da UI).

        Returns:
            :class:`ConnectionPollResult` com o estado atual. Em
            ``authorized``, o token é criptografado e persistido na linha
            do modelo (QA-003/RNF-019) e o pendente é consumido.
        """
        pending = self._pending
        if pending is None:
            raise NoPendingConnectionError()
        if self._now() >= pending.expires_at:
            # Expiração natural (QA-002): pendente consumido; a UI
            # reinicia o fluxo com mensagem clara.
            self._pending = None
            logger.info("copilot_connection_expired", model_id=str(pending.model_id))
            return ConnectionPollResult(
                state="expired",
                model_id=pending.model_id,
                detail=(
                    "O código de conexão expirou. Inicie a conexão "
                    "novamente em /models."
                ),
            )
        try:
            payload = await self._request_token(pending)
        except httpx.HTTPError as exc:
            # Transitório: pendente preservado para nova tentativa.
            raise DeviceFlowUnavailableError(type(exc).__name__) from exc
        error = str(payload.get("error") or "")
        if error == "authorization_pending":
            return self._pending_result(pending)
        if error == "slow_down":
            pending.interval += SLOW_DOWN_STEP_SECONDS
            return self._pending_result(pending)
        if error == "expired_token":
            self._pending = None
            return ConnectionPollResult(
                state="expired",
                model_id=pending.model_id,
                detail=(
                    "O código de conexão expirou. Inicie a conexão "
                    "novamente em /models."
                ),
            )
        if error == "access_denied":
            self._pending = None
            logger.info("copilot_connection_denied", model_id=str(pending.model_id))
            return ConnectionPollResult(
                state="error",
                model_id=pending.model_id,
                detail="Autorização recusada no GitHub. Inicie a conexão novamente.",
            )
        access_token = payload.get("access_token")
        if not access_token:
            # Resposta inesperada do provedor: erro claro sem vazar corpo.
            self._pending = None
            return ConnectionPollResult(
                state="error",
                model_id=pending.model_id,
                detail="O GitHub respondeu sem token de acesso. Tente novamente.",
            )
        return await self._authorize(pending, str(access_token), payload)

    # -------------------------------------------------------------- privados

    async def _authorize(
        self, pending: _PendingGrant, access_token: str, payload: dict[str, Any]
    ) -> ConnectionPollResult:
        """Criptografa e persiste o token na linha do modelo (QA-003)."""
        if not self._vault.available:
            # Fail-closed RNF-019: sem chave não há caminho em claro nem
            # persistência insegura; o pendente permanece para nova
            # tentativa após configurar a chave.
            from hanna.features.models.service import ModelVaultUnavailableError

            raise ModelVaultUnavailableError(
                "HANNA_MODELS_CREDENTIAL_KEY ausente: não é possível "
                "armazenar o token do GitHub obtido (fail-closed — "
                "RNF-019). Configure a chave e conclua a conexão."
            )
        encrypted = self._vault.encrypt(access_token)
        expires_in = payload.get("expires_in")
        expires_at = (
            datetime.now(UTC) + timedelta(seconds=float(expires_in))
            if expires_in is not None
            else None
        )
        async with self._pool.transaction() as conn:
            await self._repo.lock_for_update(conn, pending.model_id)
            record = await self._repo.get(pending.model_id)
            if record is None:
                self._pending = None
                msg = f"modelo {pending.model_id} não encontrado"
                raise NotFoundError(msg)
            await self._repo.set_github_token(
                conn,
                model_id=pending.model_id,
                github_token_encrypted=encrypted,
                github_token_expires_at=expires_at,
            )
            # Auditoria SEM o token (RNF-019).
            await self._audit.record(
                actor="user",
                action=COPILOT_CONNECTION_AUTHORIZED_ACTION,
                target=str(pending.model_id),
                payload={
                    "name": record.name,
                    "token_type": str(payload.get("token_type") or "bearer"),
                    "expires_at": expires_at.isoformat() if expires_at else None,
                },
            )
        self._pending = None
        logger.info("copilot_connection_authorized", model_id=str(pending.model_id))
        return ConnectionPollResult(
            state="authorized",
            model_id=pending.model_id,
            github_token_expires_at=expires_at,
        )

    def _pending_result(self, pending: _PendingGrant) -> ConnectionPollResult:
        remaining = max(0, int(pending.expires_at - self._now()))
        return ConnectionPollResult(
            state="pending",
            model_id=pending.model_id,
            user_code=pending.user_code,
            verification_uri=pending.verification_uri,
            interval=pending.interval,
            expires_in=remaining,
        )

    async def _http_client(self) -> httpx.AsyncClient:
        if self._http is None:
            self._http = httpx.AsyncClient(timeout=httpx.Timeout(15.0))
            self._owns_http = True
        return self._http

    async def _request_device_code(self) -> dict[str, Any]:
        """``POST github.com/login/device/code`` (client público, sem secret)."""
        client = await self._http_client()
        response = await client.post(
            GITHUB_DEVICE_CODE_URL,
            data={"client_id": self._client_id, "scope": DEVICE_FLOW_SCOPE},
            headers={"Accept": "application/json"},
        )
        if response.status_code >= 400:
            raise DeviceFlowUnavailableError(
                f"solicitação de device code falhou (HTTP {response.status_code})"
            )
        try:
            raw = response.json()
        except ValueError as exc:
            raise DeviceFlowUnavailableError("resposta inválida do GitHub") from exc
        if not isinstance(raw, dict):
            raise DeviceFlowUnavailableError("resposta inesperada do GitHub")
        data: dict[str, Any] = raw
        if not data.get("device_code") or not data.get("user_code"):
            raise DeviceFlowUnavailableError("resposta sem device code")
        return data

    async def _request_token(
        self, pending: _PendingGrant
    ) -> dict[str, Any]:
        """``POST github.com/login/oauth/access_token`` (grant=device_code)."""
        client = await self._http_client()
        response = await client.post(
            GITHUB_TOKEN_URL,
            data={
                "client_id": self._client_id,
                "device_code": pending.device_code,
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
            },
            headers={"Accept": "application/json"},
        )
        try:
            payload = response.json()
        except ValueError as exc:
            raise DeviceFlowUnavailableError("resposta inválida do GitHub") from exc
        if not isinstance(payload, dict):
            raise DeviceFlowUnavailableError("resposta inesperada do GitHub")
        return payload