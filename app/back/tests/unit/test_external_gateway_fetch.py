"""Testes do ``ExternalDataGateway.fetch_json`` (plano §7.2).

Cobre opt-in duplo (AC-029), divulgação antes/depois (AC-028/AC-020),
registro fechado de provedores (V-03), limites de rede (timeout, teto de
resposta, rate limit, retry em 429/5xx) e o caminho da **allowlist de
sites permitidos** (provider ``site``): ordem defensiva de bloqueios,
revalidação SSRF pré-GET com DNS mockado e divulgação sem corpo — com
transporte HTTP mockado e seam de DNS determinístico; nunca rede real.

SDD: REQ-018, RN-011, AC-028, AC-029; RNF-004 (herdados)
SDD: REQ-025, REQ-026, REQ-027, RN-016, RN-017, RNF-005,
     AC-037, AC-038, AC-039
"""

import ipaddress
import json
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest

from hanna.features.activities.repository import AuditLogRepository
from hanna.integrations.external import (
    AUDIT_ACTION_EXTERNAL_BLOCKED,
    AUDIT_ACTION_EXTERNAL_USED,
    BLOCK_REASON_NO_OPT_IN,
    BLOCK_REASON_SITE_DISABLED,
    BLOCK_REASON_SITE_NOT_FOUND,
    BLOCK_REASON_SSRF_BLOCKED,
    EXTERNAL_USED_EVENT,
    ExternalDataGateway,
    ExternalDataPolicy,
    ExternalFetchError,
    ExternalFetchLimits,
    ExternalTransmissionBlockedError,
    SiteRecord,
)
from hanna.integrations.providers import ProviderSpec
from hanna.integrations.providers.coingecko import coingecko_provider
from hanna.shared.events import InProcessEventBus
from tests.fixtures.fakes import FakeHostResolver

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


class FakeSiteResolver:
    """Lookup da allowlist em memória (seam ``SiteResolver`` do gateway)."""

    def __init__(self, sites: dict[UUID, SiteRecord] | None = None) -> None:
        self._sites = sites or {}
        self.calls: list[UUID] = []

    async def get(self, site_id: UUID) -> SiteRecord | None:
        self.calls.append(site_id)
        return self._sites.get(site_id)


def _gateway(
    *,
    enabled: bool,
    transport: httpx.MockTransport,
    audit: RecordingAudit | None = None,
    event_bus: InProcessEventBus | None = None,
    limits: ExternalFetchLimits = LIMITS,
    site_resolver: FakeSiteResolver | None = None,
    host_resolver: FakeHostResolver | None = None,
) -> tuple[ExternalDataGateway, RecordingAudit]:
    audit = audit or RecordingAudit()
    gateway = ExternalDataGateway(
        ExternalDataPolicy(enabled=enabled),
        audit,  # type: ignore[arg-type]
        event_bus=event_bus,
        providers=PROVIDERS,
        limits=limits,
        transport=transport,
        site_resolver=site_resolver,
        host_resolver=host_resolver,
    )
    return gateway, audit


def _no_network() -> httpx.MockTransport:
    """Transporte que falha se qualquer requisição de rede ocorrer."""

    def handler(request: httpx.Request) -> httpx.Response:
        msg = "nenhuma requisição de rede deveria ocorrer"
        raise AssertionError(msg)

    return httpx.MockTransport(handler)


def _blocked_reason(audit: RecordingAudit) -> str | None:
    """Motivo do primeiro bloqueio auditado (ou ``None``)."""
    for record in audit.records:
        if record["action"] == AUDIT_ACTION_EXTERNAL_BLOCKED:
            reason = record["payload"].get("reason")
            return str(reason) if reason is not None else None
    return None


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
        # RN-017/S-02: a fase de resposta registra o comprimento da
        # resposta (sem o corpo).
        response_record = next(
            record
            for record in audit.records
            if record["action"] == AUDIT_ACTION_EXTERNAL_USED
            and record["payload"]["phase"] == "response"
        )
        assert response_record["payload"]["response_bytes"] > 0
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


# ------------------------------------------------- allowlist de sites (V012)

SITE_ID = uuid4()
SITE_URL = "https://93.184.216.34/data"
PUBLIC_IP = ipaddress.ip_address("93.184.216.34")


def _site(
    site_id: UUID = SITE_ID, *, url: str = SITE_URL, enabled: bool = True
) -> SiteRecord:
    return SiteRecord(id=site_id, name="Preços", url=url, enabled=enabled)


class TestFetchJsonSiteAllowlist:
    """Caminho ``site`` — allowlist do usuário (REQ-025..027, plano §4.3)."""

    # SDD: RN-016, AC-039 (política antes de qualquer lookup)
    async def test_site_blocked_without_opt_in(self) -> None:
        """Sem opt-in: bloqueio ``no_explicit_opt_in`` sem lookup nem rede."""
        resolver = FakeSiteResolver({SITE_ID: _site()})
        gateway, audit = _gateway(
            enabled=False,
            transport=_no_network(),
            site_resolver=resolver,
        )
        with pytest.raises(ExternalTransmissionBlockedError) as exc_info:
            await gateway.fetch_json("site", {"site_id": str(SITE_ID)})
        assert exc_info.value.details["reason"] == BLOCK_REASON_NO_OPT_IN
        assert _blocked_reason(audit) == BLOCK_REASON_NO_OPT_IN
        assert resolver.calls == []  # nenhum acesso ao banco

    # SDD: REQ-026, AC-039
    @pytest.mark.parametrize(
        "params",
        [{}, {"site_id": None}, {"site_id": "não-é-uuid"}, {"site_id": 42}],
    )
    async def test_site_missing_or_invalid_id_blocked(
        self, params: dict[str, Any]
    ) -> None:
        """``site_id`` ausente/inválido → ``site_not_found`` sem rede."""
        resolver = FakeSiteResolver({SITE_ID: _site()})
        gateway, audit = _gateway(
            enabled=True,
            transport=_no_network(),
            site_resolver=resolver,
        )
        with pytest.raises(ExternalTransmissionBlockedError) as exc_info:
            await gateway.fetch_json("site", params)
        assert exc_info.value.details["reason"] == BLOCK_REASON_SITE_NOT_FOUND
        assert _blocked_reason(audit) == BLOCK_REASON_SITE_NOT_FOUND
        assert resolver.calls == []  # lookup só com id válido

    # SDD: REQ-026, AC-039
    async def test_site_not_in_allowlist_blocked(self) -> None:
        """Site inexistente na allowlist → ``site_not_found`` sem rede."""
        resolver = FakeSiteResolver()  # allowlist vazia
        gateway, audit = _gateway(
            enabled=True,
            transport=_no_network(),
            site_resolver=resolver,
        )
        with pytest.raises(ExternalTransmissionBlockedError):
            await gateway.fetch_json("site", {"site_id": str(SITE_ID)})
        assert _blocked_reason(audit) == BLOCK_REASON_SITE_NOT_FOUND
        assert resolver.calls == [SITE_ID]

    # SDD: REQ-026 (RN-016 — site desativado não é consultado)
    async def test_disabled_site_blocked(self) -> None:
        """Site ``enabled=false`` → ``site_disabled`` sem rede."""
        resolver = FakeSiteResolver({SITE_ID: _site(enabled=False)})
        gateway, audit = _gateway(
            enabled=True,
            transport=_no_network(),
            site_resolver=resolver,
        )
        with pytest.raises(ExternalTransmissionBlockedError) as exc_info:
            await gateway.fetch_json("site", {"site_id": str(SITE_ID)})
        assert exc_info.value.details["reason"] == BLOCK_REASON_SITE_DISABLED
        assert _blocked_reason(audit) == BLOCK_REASON_SITE_DISABLED

    # SDD: RNF-005, AC-039 (revalidação SSRF pré-GET — Q-T01)
    async def test_ssrf_blocked_before_get(self) -> None:
        """URL do site resolvendo para IP privado → ``ssrf_blocked`` sem GET."""
        resolver = FakeSiteResolver({SITE_ID: _site(url="https://internal.test/data")})
        host_resolver = FakeHostResolver(default=[ipaddress.ip_address("127.0.0.1")])
        gateway, audit = _gateway(
            enabled=True,
            transport=_no_network(),
            site_resolver=resolver,
            host_resolver=host_resolver,
        )
        with pytest.raises(ExternalTransmissionBlockedError) as exc_info:
            await gateway.fetch_json("site", {"site_id": str(SITE_ID)})
        assert exc_info.value.details["reason"] == BLOCK_REASON_SSRF_BLOCKED
        blocked = [
            record
            for record in audit.records
            if record["action"] == AUDIT_ACTION_EXTERNAL_BLOCKED
        ]
        assert len(blocked) == 1
        assert blocked[0]["payload"]["ssrf_code"] == "forbidden_host"
        assert host_resolver.calls == ["internal.test"]

    # SDD: REQ-025, REQ-027, AC-037 (divulgação sem corpo — RN-017/Q-T07)
    async def test_success_discloses_request_and_response_without_body(
        self,
    ) -> None:
        """Sucesso: divulgação ANTES/DEPOIS com ``site_id``+URL, sem corpo."""
        seen: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request)
            return httpx.Response(
                200,
                json={"secret_payload": "nao-divulgado"},
                request=request,
            )

        resolver = FakeSiteResolver({SITE_ID: _site()})
        host_resolver = FakeHostResolver(
            addresses={"93.184.216.34": [PUBLIC_IP]}, default=[PUBLIC_IP]
        )
        event_bus = InProcessEventBus()
        events: list[dict[str, Any]] = []

        async def capture(event: object) -> None:
            assert isinstance(event, dict)
            events.append(event)

        event_bus.subscribe(EXTERNAL_USED_EVENT, capture)

        gateway, audit = _gateway(
            enabled=True,
            transport=httpx.MockTransport(handler),
            event_bus=event_bus,
            site_resolver=resolver,
            host_resolver=host_resolver,
        )
        data = await gateway.fetch_json("site", {"site_id": str(SITE_ID)})

        assert data == {"secret_payload": "nao-divulgado"}
        assert len(seen) == 1
        assert str(seen[0].url) == SITE_URL

        used = [
            record
            for record in audit.records
            if record["action"] == AUDIT_ACTION_EXTERNAL_USED
        ]
        assert [record["payload"]["phase"] for record in used] == [
            "request",
            "response",
        ]
        # Divulgação carrega site_id + URL normalizada, nunca o corpo.
        for record in used:
            payload = record["payload"]
            assert payload["provider"] == "site"
            assert payload["site_id"] == str(SITE_ID)
            assert payload["url"] == SITE_URL
            assert "secret_payload" not in json.dumps(payload)
        # Evento com o mesmo conteúdo mínimo (destination + phase).
        assert len(events) == 2
        assert {event["phase"] for event in events} == {"request", "response"}
        assert all("secret_payload" not in json.dumps(event) for event in events)

    # SDD: Q-T02 (redirects nunca seguidos — sem "redirect para alvo privado")
    async def test_redirect_response_is_not_followed(self) -> None:
        """3xx com ``Location`` privado não é seguido; falha sem egress."""
        seen: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request)
            return httpx.Response(
                302,
                headers={"Location": "http://169.254.169.254/latest/"},
                request=request,
            )

        resolver = FakeSiteResolver({SITE_ID: _site()})
        gateway, _ = _gateway(
            enabled=True,
            transport=httpx.MockTransport(handler),
            site_resolver=resolver,
            host_resolver=FakeHostResolver(default=[PUBLIC_IP]),
        )
        with pytest.raises(ExternalFetchError):
            await gateway.fetch_json("site", {"site_id": str(SITE_ID)})
        # Nenhuma segunda requisição ao alvo do redirect.
        assert len(seen) == 1
        assert str(seen[0].url) == SITE_URL


# ------------------------------------------- consulta única aprovada (REQ-047)

CONSULT_URL = "https://93.184.216.34/noticias"


class TestFetchApprovedUrl:
    """Caminho ``consult_approved_url`` — consulta avulsa aprovada.

    Reaplica os guards do caminho site (opt-in, SSRF pré-GET, limites,
    anti-redirect) sem depender da allowlist; o corpo nunca é auditado
    (RN-017). Autorização é a aprovação registrada — a borda de uso
    (``validate_use`` no executor) é responsabilidade do chamador.
    """

    # SDD: REQ-047/REQ-048 — sem opt-in, sem rede e sem lookup.
    async def test_blocked_without_opt_in(self) -> None:
        gateway, audit = _gateway(
            enabled=False, transport=_no_network(), host_resolver=FakeHostResolver()
        )
        with pytest.raises(ExternalTransmissionBlockedError) as exc_info:
            await gateway.fetch_approved_url(CONSULT_URL)
        assert exc_info.value.details["reason"] == BLOCK_REASON_NO_OPT_IN
        assert _blocked_reason(audit) == BLOCK_REASON_NO_OPT_IN

    # SDD: REQ-047 — URL não-https barrada pela normalização (sem rede).
    @pytest.mark.parametrize(
        "url",
        [
            "http://93.184.216.34/noticias",
            "https://user:pass@93.184.216.34/x",
            "https://93.184.216.34#frag",
        ],
    )
    async def test_invalid_url_blocked_before_get(self, url: str) -> None:
        gateway, audit = _gateway(
            enabled=True,
            transport=_no_network(),
            host_resolver=FakeHostResolver(default=[PUBLIC_IP]),
        )
        with pytest.raises(ExternalTransmissionBlockedError) as exc_info:
            await gateway.fetch_approved_url(url)
        assert exc_info.value.details["reason"] == BLOCK_REASON_SSRF_BLOCKED
        assert _blocked_reason(audit) == BLOCK_REASON_SSRF_BLOCKED

    # SDD: REQ-047, AC-062 — alvo privado bloqueado antes do GET.
    async def test_ssrf_private_ip_blocked_without_network(self) -> None:
        host_resolver = FakeHostResolver(default=[ipaddress.ip_address("10.0.0.1")])
        gateway, audit = _gateway(
            enabled=True,
            transport=_no_network(),
            host_resolver=host_resolver,
        )
        with pytest.raises(ExternalTransmissionBlockedError) as exc_info:
            await gateway.fetch_approved_url("https://interna.test/dados")
        assert exc_info.value.details["reason"] == BLOCK_REASON_SSRF_BLOCKED
        assert host_resolver.calls == ["interna.test"]

    # SDD: REQ-047 — sucesso em modo texto: divulgação antes/depois sem corpo.
    async def test_success_text_mode_discloses_without_body(self) -> None:
        seen: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request)
            return httpx.Response(
                200,
                headers={"content-type": "text/html; charset=utf-8"},
                content=b"<html><body><p>Manchete do dia</p></body></html>",
                request=request,
            )

        event_bus = InProcessEventBus()
        events: list[dict[str, Any]] = []

        async def capture(event: object) -> None:
            assert isinstance(event, dict)
            events.append(event)

        event_bus.subscribe(EXTERNAL_USED_EVENT, capture)
        gateway, audit = _gateway(
            enabled=True,
            transport=httpx.MockTransport(handler),
            event_bus=event_bus,
            host_resolver=FakeHostResolver(default=[PUBLIC_IP]),
        )
        result = await gateway.fetch_approved_url(CONSULT_URL)

        assert result.mode == "text"
        assert "Manchete do dia" in str(result.payload)
        assert len(seen) == 1
        used = [
            record
            for record in audit.records
            if record["action"] == AUDIT_ACTION_EXTERNAL_USED
        ]
        assert [record["payload"]["phase"] for record in used] == [
            "request",
            "response",
        ]
        for record in used:
            payload = record["payload"]
            assert payload["provider"] == "consult_approved_url"
            # Corpo nunca é auditado (RN-017) — só metadados.
            assert "Manchete do dia" not in json.dumps(payload)
        assert result.response_bytes > 0
        assert len(events) == 2

    # SDD: REQ-047 — redirects nunca seguidos (Q-T02 vigente).
    async def test_redirect_not_followed(self) -> None:
        seen: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request)
            return httpx.Response(
                302,
                headers={"Location": "http://169.254.169.254/latest/"},
                request=request,
            )

        gateway, _ = _gateway(
            enabled=True,
            transport=httpx.MockTransport(handler),
            host_resolver=FakeHostResolver(default=[PUBLIC_IP]),
        )
        with pytest.raises(ExternalFetchError):
            await gateway.fetch_approved_url(CONSULT_URL)
        assert len(seen) == 1

    # SDD: REQ-047 — corpo acima do teto é truncado no modo texto.
    async def test_large_text_truncated_at_cap(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                headers={"content-type": "text/plain"},
                content=b"y" * 4096,
                request=request,
            )

        gateway, _ = _gateway(
            enabled=True,
            transport=httpx.MockTransport(handler),
            limits=ExternalFetchLimits(
                min_request_interval_seconds=0.0, max_response_bytes=128
            ),
            host_resolver=FakeHostResolver(default=[PUBLIC_IP]),
        )
        result = await gateway.fetch_approved_url(CONSULT_URL)
        assert result.mode == "text"
        assert result.truncated is True
        assert len(str(result.payload)) <= 128
