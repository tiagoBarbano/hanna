"""Testes do ``ExternalDataGateway.fetch_json`` (plano §7.2 — passo 5).

Cobre opt-in duplo (AC-029), divulgação antes/depois (AC-028/AC-020),
registro fechado de provedores (V-03) e limites de rede (timeout, teto de
resposta, rate limit, retry em 429/5xx) com transporte HTTP mockado.

SDD: REQ-018, RN-011, AC-028, AC-029; RNF-004 (herdados)
"""

from typing import Any

import httpx
import pytest

from hanna.features.activities.repository import AuditLogRepository
from hanna.integrations.external import (
    AUDIT_ACTION_EXTERNAL_BLOCKED,
    AUDIT_ACTION_EXTERNAL_USED,
    EXTERNAL_USED_EVENT,
    ExternalDataGateway,
    ExternalDataPolicy,
    ExternalFetchError,
    ExternalFetchLimits,
    ExternalTransmissionBlockedError,
)
from hanna.integrations.providers import ProviderSpec
from hanna.integrations.providers.coingecko import coingecko_provider
from hanna.shared.events import InProcessEventBus

PROVIDERS = {"coingecko": coingecko_provider("https://api.test/v3")}
LIMITS = ExternalFetchLimits(min_request_interval_seconds=0.0)


class RecordingAudit(AuditLogRepository):  # type: ignore[misc]
    """Auditoria em memória (registros capturados para asserção)."""

    def __init__(self) -> None:
        self.records: list[dict[str, Any]] = []

    async def record(  # type: ignore[override]
        self,
        *,
        actor: str = "system",
        action: str,
        target: str | None = None,
        payload: dict[str, Any] | None = None,
        conn: Any = None,  # noqa: ANN401
    ) -> None:
        self.records.append(
            {"actor": actor, "action": action, "target": target, "payload": payload}
        )


def _gateway(
    *,
    enabled: bool,
    transport: httpx.MockTransport,
    audit: RecordingAudit | None = None,
    event_bus: InProcessEventBus | None = None,
    limits: ExternalFetchLimits = LIMITS,
) -> tuple[ExternalDataGateway, RecordingAudit]:
    audit = audit or RecordingAudit()
    gateway = ExternalDataGateway(
        ExternalDataPolicy(enabled=enabled),
        audit,  # type: ignore[arg-type]
        event_bus=event_bus,
        providers=PROVIDERS,
        limits=limits,
        transport=transport,
    )
    return gateway, audit


class TestFetchJsonOptIn:
    """Opt-in duplo: política global + declaração por agendamento."""

    # SDD: RN-011, AC-029
    async def test_blocked_without_global_opt_in(self) -> None:
        """Sem ``HANNA_EXTERNAL_ENABLED``: falha sem rede e audita bloqueio."""

        def handler(request: httpx.Request) -> httpx.Response:
            msg = "nenhuma requisição de rede deveria ocorrer"
            raise AssertionError(msg)

        gateway, audit = _gateway(enabled=False, transport=httpx.MockTransport(handler))
        with pytest.raises(ExternalTransmissionBlockedError):
            await gateway.fetch_json("coingecko", {"coin_ids": ["bitcoin"]})
        blocked = [
            record
            for record in audit.records
            if record["action"] == AUDIT_ACTION_EXTERNAL_BLOCKED
        ]
        assert len(blocked) == 1
        assert blocked[0]["payload"]["reason"] == "no_explicit_opt_in"

    # SDD: RN-011, AC-029 (V-03)
    async def test_unknown_provider_blocked(self) -> None:
        """Provedor fora do registro fechado nunca é consultado."""
        gateway, audit = _gateway(
            enabled=True,
            transport=httpx.MockTransport(
                lambda request: (_ for _ in ()).throw(AssertionError("rede"))
            ),
        )
        with pytest.raises(ExternalTransmissionBlockedError):
            await gateway.fetch_json("twitter")
        assert any(
            record["action"] == AUDIT_ACTION_EXTERNAL_BLOCKED
            for record in audit.records
        )

    # SDD: REQ-018, AC-028
    async def test_success_audits_before_and_after(self) -> None:
        """Divulgação ANTES da requisição e resultado DEPOIS (AC-020/028)."""
        seen: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request)
            return httpx.Response(
                200, json={"bitcoin": {"usd": 100_000}}, request=request
            )

        event_bus = InProcessEventBus()
        events: list[object] = []

        async def capture(event: object) -> None:
            events.append(event)

        event_bus.subscribe(EXTERNAL_USED_EVENT, capture)

        gateway, audit = _gateway(
            enabled=True,
            transport=httpx.MockTransport(handler),
            event_bus=event_bus,
        )
        data = await gateway.fetch_json("coingecko", {"coin_ids": ["bitcoin"]})

        assert data == {"bitcoin": {"usd": 100_000}}
        assert len(seen) == 1
        assert str(seen[0].url).startswith("https://api.test/v3/simple/price")
        phases = [
            record["payload"]["phase"]
            for record in audit.records
            if record["action"] == AUDIT_ACTION_EXTERNAL_USED
        ]
        assert phases == ["request", "response"]
        assert len(events) == 2


class TestFetchJsonLimits:
    """Limites de rede do fetch (plano §4.3/§4.5)."""

    # SDD: RNF-004 (exposição controlada)
    async def test_retries_on_429_then_succeeds(self) -> None:
        attempts = {"count": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            attempts["count"] += 1
            if attempts["count"] == 1:
                return httpx.Response(429, request=request)
            return httpx.Response(200, json={"ok": True}, request=request)

        gateway, _ = _gateway(enabled=True, transport=httpx.MockTransport(handler))
        data = await gateway.fetch_json("coingecko")
        assert data == {"ok": True}
        assert attempts["count"] == 2

    async def test_gives_up_after_max_retries(self) -> None:
        gateway, _ = _gateway(
            enabled=True,
            transport=httpx.MockTransport(
                lambda request: httpx.Response(503, request=request)
            ),
        )
        with pytest.raises(ExternalFetchError):
            await gateway.fetch_json("coingecko")

    async def test_response_size_cap(self) -> None:
        """Resposta acima do teto é abortada (streaming + limite)."""

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, content=b"x" * 2048, request=request)

        gateway, _ = _gateway(
            enabled=True,
            transport=httpx.MockTransport(handler),
            limits=ExternalFetchLimits(
                min_request_interval_seconds=0.0, max_response_bytes=64
            ),
        )
        with pytest.raises(ExternalFetchError, match="teto"):
            await gateway.fetch_json("coingecko")

    async def test_provider_rejects_invalid_params(self) -> None:
        """Parâmetros livres não viram URL (validação do provedor)."""
        gateway, _ = _gateway(
            enabled=True,
            transport=httpx.MockTransport(
                lambda request: (_ for _ in ()).throw(AssertionError("rede"))
            ),
        )
        with pytest.raises(ValueError):
            await gateway.fetch_json("coingecko", {"coin_ids": ["; DROP"]})


class TestProviderRegistry:
    """Registro fechado com base URL https:// apenas (V-03)."""

    def test_https_enforced(self) -> None:
        with pytest.raises(ValueError):
            ProviderSpec(
                name="mal",
                base_url="http://api.example/v1",
                build_url=lambda params: ("/", {}),
            )

    def test_coingecko_default_is_https(self) -> None:
        spec = coingecko_provider()
        assert spec.base_url.startswith("https://")
