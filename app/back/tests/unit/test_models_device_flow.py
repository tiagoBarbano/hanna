"""Testes unitários da state machine do device flow GitHub (Marco 10).

SDD: REQ-080, RNF-019, RN-037, AC-097, QA-002, QA-003

O GitHub é simulado por ``httpx.MockTransport`` (sem rede); o banco é
falso (as regras de persistência são cobradas em
``test_models_device_flow_api.py``). Cobrimos: gating fail-closed do
opt-in/client_id (QA-002/plano §1.4), estados do poll
(``pending``/``authorized``/``expired``/``error``), ``slow_down``,
expiração do pendente em memória (QA-002), token criptografado e
vinculado à linha do modelo (QA-003/RNF-019) e ausência de texto claro
em logs/auditoria/respostas (RNF-019).
"""

# SDD: REQ-080, RNF-019, AC-097, QA-002, QA-003
import contextlib
import json
from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from cryptography.fernet import Fernet

from hanna.features.models.device_flow import (
    DEVICE_FLOW_SCOPE,
    CopilotDeviceFlow,
    CopilotDeviceFlowError,
    DeviceFlowDisabledError,
    DeviceFlowNotConfiguredError,
    NoPendingConnectionError,
)
from hanna.features.models.repository import ModelRecord
from hanna.features.models.service import ModelVaultUnavailableError
from hanna.shared.exceptions import NotFoundError
from hanna.shared.vault import SecretVault

#: Paths dos endpoints simulados (``request.url.path`` não inclui o host).
DEVICE_CODE_PATH = "/login/device/code"
TOKEN_PATH = "/login/oauth/access_token"

DEVICE_CODE = "dev-code-123"
USER_CODE = "WDJB-MJHT"
TOKEN = "ghu_super_secret_token"
VAULT_KEY = Fernet.generate_key().decode()


class _FakeRecord:
    """``ModelRecord`` mínimo para o device flow (provider copilot)."""

    def __init__(self, provider: str = "copilot") -> None:
        now = datetime.now(UTC)
        self.id = uuid4()
        self.name = f"copilot-{uuid4().hex[:8]}"
        self.display_name = self.name
        self.protocol = "openai_compatible"
        self.provider = provider
        self.base_url = "https://api.githubcopilot.com"
        self.api_key_encrypted: str | None = None
        self.github_token_encrypted: str | None = None
        self.github_token_expires_at: datetime | None = None
        self.is_default = False
        self.created_at = now
        self.updated_at = None
        self.conversation_count = 0


class _FakeRepo:
    """Repositório falso: guarda o token persistido (QA-003)."""

    def __init__(self, record: ModelRecord) -> None:
        self._record = record
        self.saved_token: str | None = None
        self.saved_expires_at: datetime | None = None

    async def get(self, model_id: UUID) -> ModelRecord | None:
        if model_id == self._record.id:
            return self._record
        return None

    async def lock_for_update(self, conn: object, model_id: UUID) -> None:
        return None

    async def set_github_token(
        self,
        conn: object,
        *,
        model_id: UUID,
        github_token_encrypted: str,
        github_token_expires_at: datetime | None,
    ) -> None:
        self.saved_token = github_token_encrypted
        self.saved_expires_at = github_token_expires_at


class _FakePool:
    """Pool falso: transação sem banco."""

    @contextlib.asynccontextmanager
    async def transaction(self) -> AsyncIterator[Any]:
        yield object()


class _FakeAudit:
    """Auditoria falsa: captura payloads para asserção sem segredo."""

    def __init__(self) -> None:
        self.entries: list[dict[str, Any]] = []

    async def record(self, **kwargs: object) -> None:
        self.entries.append(kwargs)


class _Clock:
    """Relógio controlável (expiração determinística — QA-002)."""

    def __init__(self) -> None:
        self.value = 1_000_000.0

    def __call__(self) -> float:
        return self.value

    def advance(self, seconds: float) -> None:
        self.value += seconds


def _device_code_response() -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "device_code": DEVICE_CODE,
            "user_code": USER_CODE,
            "verification_uri": "https://github.com/login/device",
            "expires_in": 900,
            "interval": 5,
        },
    )


def _build_flow(
    *,
    enabled: bool = True,
    client_id: str | None = "client-id-test",
    vault: SecretVault | None = None,
    record: ModelRecord | None = None,
    token_handler: Callable[[httpx.Request], httpx.Response] | None = None,
    clock: _Clock | None = None,
) -> tuple[CopilotDeviceFlow, _FakeRepo, _FakeAudit]:
    repo = _FakeRepo(record or _FakeRecord())  # type: ignore[arg-type]
    audit = _FakeAudit()
    clock = clock or _Clock()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == TOKEN_PATH:
            if token_handler is None:
                return httpx.Response(200, json={"error": "authorization_pending"})
            return token_handler(request)
        assert request.url.path == DEVICE_CODE_PATH
        return _device_code_response()

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    flow = CopilotDeviceFlow(  # type: ignore[arg-type]
        _FakePool(),  # type: ignore[arg-type]
        repository=repo,  # type: ignore[arg-type]
        audit=audit,  # type: ignore[arg-type]
        vault=(
            vault
            if vault is not None
            else SecretVault(
                VAULT_KEY,
                env_var="HANNA_MODELS_CREDENTIAL_KEY",
                label="credencial do modelo",
            )
        ),
        client_id=client_id,
        enabled=enabled,
        http_client=http,
        now=clock,
    )
    return flow, repo, audit


class TestGating:
    """Fail-closed do opt-in dedicado e do client_id (plano §1.4)."""

    # SDD: REQ-080, AC-097
    async def test_disabled_optin_is_rejected(self) -> None:
        flow, _, _ = _build_flow(enabled=False)
        with pytest.raises(DeviceFlowDisabledError) as excinfo:
            await flow.start_connect(uuid4())
        assert excinfo.value.code == "device_flow_disabled"
        assert excinfo.value.status_code == 403
        assert "HANNA_COPILOT_DEVICE_FLOW_ENABLED" in str(excinfo.value)

    async def test_missing_client_id_is_rejected(self) -> None:
        flow, _, _ = _build_flow(client_id=None)
        with pytest.raises(DeviceFlowNotConfiguredError) as excinfo:
            await flow.start_connect(uuid4())
        assert excinfo.value.code == "device_flow_not_configured"

    async def test_non_copilot_model_is_rejected(self) -> None:
        record = _FakeRecord(provider="generic")
        flow, _, _ = _build_flow(record=record)  # type: ignore[arg-type]
        with pytest.raises(CopilotDeviceFlowError) as excinfo:
            await flow.start_connect(record.id)  # type: ignore[union-attr]
        assert excinfo.value.code == "model_not_copilot"

    async def test_unknown_model_is_404(self) -> None:
        flow, _, _ = _build_flow()
        with pytest.raises(NotFoundError):
            await flow.start_connect(uuid4())


class TestStartConnect:
    """Início do device flow (QA-002 — pendente em memória, sem segredo)."""

    async def test_start_returns_user_code_and_stores_pending(self) -> None:
        record = _FakeRecord()
        flow, _, audit = _build_flow(record=record)  # type: ignore[arg-type]
        info = await flow.start_connect(record.id)  # type: ignore[union-attr]
        assert info.user_code == USER_CODE
        assert info.verification_uri == "https://github.com/login/device"
        assert info.interval == 5
        assert info.expires_in == 900
        # Auditoria iniciada sem qualquer segredo (RNF-019).
        started = [e for e in audit.entries if e["action"] == "copilot_connect_started"]
        assert len(started) == 1
        assert TOKEN not in json.dumps(started[0])

    async def test_restart_replaces_single_pending(self) -> None:
        """QA-002: UM pendente por vez — reiniciar substitui o anterior."""
        record = _FakeRecord()
        flow, _, _ = _build_flow(record=record)  # type: ignore[arg-type]
        await flow.start_connect(record.id)  # type: ignore[union-attr]
        await flow.start_connect(record.id)  # type: ignore[union-attr]
        result = await flow.poll_connection()
        assert result.state == "pending"
        assert result.user_code == USER_CODE


class TestPollStates:
    """Estados do poll: pending/authorized/expired/error (plano §1.4)."""

    async def test_no_pending_raises_clear_error(self) -> None:
        flow, _, _ = _build_flow()
        with pytest.raises(NoPendingConnectionError) as excinfo:
            await flow.poll_connection()
        assert excinfo.value.code == "no_pending_connection"
        assert "reiniciada" in str(excinfo.value)

    async def test_authorization_pending_keeps_pending(self) -> None:
        record = _FakeRecord()
        flow, _, _ = _build_flow(record=record)  # type: ignore[arg-type]
        await flow.start_connect(record.id)  # type: ignore[union-attr]
        result = await flow.poll_connection()
        assert result.state == "pending"
        assert result.user_code == USER_CODE
        assert result.expires_in == 900

    async def test_slow_down_increases_interval(self) -> None:
        record = _FakeRecord()

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"error": "slow_down"})

        flow, _, _ = _build_flow(  # type: ignore[arg-type]
            record=record, token_handler=handler
        )
        await flow.start_connect(record.id)  # type: ignore[union-attr]
        result = await flow.poll_connection()
        assert result.state == "pending"
        assert result.interval == 10  # 5 + SLOW_DOWN_STEP_SECONDS

    async def test_expired_token_state_clears_pending(self) -> None:
        record = _FakeRecord()

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"error": "expired_token"})

        flow, _, _ = _build_flow(  # type: ignore[arg-type]
            record=record, token_handler=handler
        )
        await flow.start_connect(record.id)  # type: ignore[union-attr]
        result = await flow.poll_connection()
        assert result.state == "expired"
        with pytest.raises(NoPendingConnectionError):
            await flow.poll_connection()

    async def test_access_denied_state_is_error(self) -> None:
        record = _FakeRecord()

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"error": "access_denied"})

        flow, _, _ = _build_flow(  # type: ignore[arg-type]
            record=record, token_handler=handler
        )
        await flow.start_connect(record.id)  # type: ignore[union-attr]
        result = await flow.poll_connection()
        assert result.state == "error"
        assert "recusada" in (result.detail or "")

    async def test_pending_expires_by_clock_without_github_call(
        self,
    ) -> None:
        """QA-002: expiração natural invalida o pendente em memória."""
        record = _FakeRecord()
        clock = _Clock()

        def handler(request: httpx.Request) -> httpx.Response:
            raise AssertionError("não deveria chamar o GitHub")  # pragma: no cover

        flow, _, _ = _build_flow(  # type: ignore[arg-type]
            record=record, token_handler=handler, clock=clock
        )
        await flow.start_connect(record.id)  # type: ignore[union-attr]
        clock.advance(901)
        result = await flow.poll_connection()
        assert result.state == "expired"
        with pytest.raises(NoPendingConnectionError):
            await flow.poll_connection()


class TestAuthorized:
    """Token criptografado e vinculado à linha do modelo (QA-003/RNF-019)."""

    def _authorized_handler(self) -> Callable[[httpx.Request], httpx.Response]:
        def handler(request: httpx.Request) -> httpx.Response:
            assert request.url.path == TOKEN_PATH
            return httpx.Response(
                200,
                json={
                    "access_token": TOKEN,
                    "token_type": "bearer",
                    "expires_in": 28800,
                },
            )

        return handler

    async def test_authorized_persists_encrypted_token(self) -> None:
        record = _FakeRecord()
        vault = SecretVault(
            VAULT_KEY, env_var="HANNA_MODELS_CREDENTIAL_KEY", label="x"
        )
        flow, repo, audit = _build_flow(  # type: ignore[arg-type]
            record=record, token_handler=self._authorized_handler(), vault=vault
        )
        await flow.start_connect(record.id)  # type: ignore[union-attr]
        result = await flow.poll_connection()
        assert result.state == "authorized"
        assert result.github_token_expires_at is not None
        # Token persistido CRIPTOGRAFADO (nunca texto claro — RNF-019).
        assert repo.saved_token is not None
        assert repo.saved_token != TOKEN
        assert TOKEN.encode() not in repo.saved_token.encode()
        assert vault.decrypt(repo.saved_token) == TOKEN
        # Auditoria sem o token (RNF-019).
        authorized = [
            e
            for e in audit.entries
            if e["action"] == "copilot_connection_authorized"
        ]
        assert len(authorized) == 1
        assert TOKEN not in json.dumps(authorized[0])
        # Pendente consumido.
        with pytest.raises(NoPendingConnectionError):
            await flow.poll_connection()

    async def test_authorized_without_vault_is_fail_closed(self) -> None:
        """QA-004/RNF-019: sem chave, não há persistência insegura."""
        record = _FakeRecord()
        flow, repo, _ = _build_flow(  # type: ignore[arg-type]
            record=record,
            token_handler=self._authorized_handler(),
            vault=SecretVault(None, env_var="HANNA_MODELS_CREDENTIAL_KEY", label="x"),
        )
        await flow.start_connect(record.id)  # type: ignore[union-attr]
        with pytest.raises(ModelVaultUnavailableError):
            await flow.poll_connection()
        assert repo.saved_token is None
        # Pendente preservado (não consumido): nova tentativa com vault
        # indisponível segue fail-closed, em vez de "no_pending_connection".
        with pytest.raises(ModelVaultUnavailableError):
            await flow.poll_connection()

    async def test_request_sends_client_id_and_scope(self) -> None:
        record = _FakeRecord()
        seen: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request)
            if request.url.path == TOKEN_PATH:
                return httpx.Response(200, json={"error": "authorization_pending"})
            return _device_code_response()

        http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        repo = _FakeRepo(record)  # type: ignore[arg-type]
        flow = CopilotDeviceFlow(  # type: ignore[arg-type]
            _FakePool(),  # type: ignore[arg-type]
            repository=repo,  # type: ignore[arg-type]
            audit=_FakeAudit(),  # type: ignore[arg-type]
            vault=SecretVault(VAULT_KEY, env_var="K", label="x"),
            client_id="client-id-test",
            enabled=True,
            http_client=http,
        )
        await flow.start_connect(record.id)  # type: ignore[union-attr]
        code_request = seen[0]
        body = code_request.content.decode()
        assert "client-id-test" in body
        assert DEVICE_FLOW_SCOPE in body
        # Client público: NENHUM client secret no produto (plano §1.4).
        assert "client_secret" not in body