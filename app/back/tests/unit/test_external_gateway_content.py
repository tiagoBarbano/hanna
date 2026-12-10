"""Testes do modo de conteúdo livre no caminho ``site`` (passo 2 do plano).

Cobre: content-type decide o modo (``application/json``/``+json`` →
JSON; demais → texto), truncamento auditado em vez de erro no modo
texto, teto estrito mantido para JSON (registro fechado e sites JSON) e
divulgação com flags aditivas ``mode``/``truncated`` sem corpo.

SDD: REQ-036, REQ-037, REQ-038, RN-017, RN-020, AC-052, AC-053, AC-054
"""

from typing import Any

import httpx
import pytest

from hanna.integrations.external import (
    AUDIT_ACTION_EXTERNAL_USED,
    MAX_PROMPT_CONTENT_CHARS,
    ExternalDataGateway,
    ExternalFetchError,
    ExternalFetchLimits,
)
from tests.unit.test_external_gateway_fetch import (
    PUBLIC_IP,
    SITE_ID,
    FakeHostResolver,
    FakeSiteResolver,
    RecordingAudit,
    _gateway,
    _site,
)

LIMITS = ExternalFetchLimits(min_request_interval_seconds=0.0)
SMALL_LIMITS = ExternalFetchLimits(
    min_request_interval_seconds=0.0, max_response_bytes=64
)


def _host_resolver() -> FakeHostResolver:
    return FakeHostResolver(
        addresses={"93.184.216.34": [PUBLIC_IP]}, default=[PUBLIC_IP]
    )


def _site_gateway(
    transport: httpx.MockTransport,
    limits: ExternalFetchLimits = LIMITS,
) -> tuple[ExternalDataGateway, RecordingAudit]:
    resolver = FakeSiteResolver({SITE_ID: _site()})
    return _gateway(
        enabled=True,
        transport=transport,
        limits=limits,
        site_resolver=resolver,
        host_resolver=_host_resolver(),
    )


async def _fetch_site(gateway: ExternalDataGateway) -> Any:  # noqa: ANN401
    return await gateway.fetch_json("site", {"site_id": str(SITE_ID)})


def _response_payloads(audit: RecordingAudit) -> list[dict[str, Any]]:
    used = [
        record
        for record in audit.records
        if record["action"] == AUDIT_ACTION_EXTERNAL_USED
        and record["payload"] is not None
        and record["payload"].get("phase") == "response"
    ]
    assert len(used) == 1
    payload: dict[str, Any] = used[0]["payload"]
    return [payload]


class TestSiteContentTypeRouting:
    """REQ-036: no caminho ``site`` o content-type decide o modo."""

    # SDD: REQ-036, REQ-037, AC-052
    async def test_text_html_returns_extracted_text(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                headers={"content-type": "text/html; charset=utf-8"},
                text=(
                    "<html><body><script>alert('trap');</script>"
                    "<p>Dolar hoje: R$ 5,42 com queda.</p></body></html>"
                ),
                request=request,
            )

        gateway, audit = _site_gateway(httpx.MockTransport(handler))
        data = await _fetch_site(gateway)

        assert isinstance(data, str)
        assert "Dolar hoje: R$ 5,42" in data
        assert "alert" not in data
        payloads = _response_payloads(audit)
        assert payloads[0]["mode"] == "text"
        assert payloads[0]["truncated"] is False

    # SDD: V-06 (text/plain passa direto, sem extração de tags)
    async def test_text_plain_passes_through(self) -> None:
        body = "linha 1\nlinha 2 & <literal>"

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200, headers={"content-type": "text/plain"}, text=body, request=request
            )

        gateway, _ = _site_gateway(httpx.MockTransport(handler))
        data = await _fetch_site(gateway)
        assert data == body

    # SDD: AC-054 — site JSON mantém comportamento atual
    async def test_site_json_unchanged(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                json={"dolar": 5.42},
                request=request,
            )

        gateway, audit = _site_gateway(httpx.MockTransport(handler))
        data = await _fetch_site(gateway)
        assert data == {"dolar": 5.42}
        assert _response_payloads(audit)[0]["mode"] == "json"

    # SDD: V-06 — sufixo +json (RFC 6839) continua JSON
    async def test_json_suffix_content_type_stays_json(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                headers={"content-type": "application/vnd.api+json"},
                json={"ok": True},
                request=request,
            )

        gateway, _ = _site_gateway(httpx.MockTransport(handler))
        data = await _fetch_site(gateway)
        assert data == {"ok": True}

    # SDD: V-06 — content-type ausente cai no modo texto
    async def test_missing_content_type_falls_back_to_text(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, text="corpo puro", request=request)

        gateway, audit = _site_gateway(httpx.MockTransport(handler))
        data = await _fetch_site(gateway)
        assert data == "corpo puro"
        assert _response_payloads(audit)[0]["mode"] == "text"

    # SDD: AC-054 — registro fechado (coingecko) continua JSON obrigatório
    async def test_closed_registry_still_requires_json(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                headers={"content-type": "text/html"},
                text="<p>html</p>",
                request=request,
            )

        gateway, _ = _gateway(
            enabled=True,
            transport=httpx.MockTransport(handler),
        )
        with pytest.raises(ExternalFetchError, match="não é JSON"):
            await gateway.fetch_json("coingecko", {})


class TestSiteTruncation:
    """REQ-038/AC-053: truncamento auditado no modo texto."""

    # SDD: REQ-038, AC-053 (V-01: vale para o modo texto)
    async def test_text_body_over_limit_is_truncated_not_error(self) -> None:
        long_body = "<p>" + "x" * 5_000 + "</p>"

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                headers={"content-type": "text/html"},
                text=long_body,
                request=request,
            )

        gateway, audit = _site_gateway(
            httpx.MockTransport(handler), limits=SMALL_LIMITS
        )
        data = await _fetch_site(gateway)

        assert isinstance(data, str)
        assert len(data.encode()) <= 64
        payloads = _response_payloads(audit)
        assert payloads[0]["truncated"] is True
        assert payloads[0]["response_bytes"] <= 64  # pós-abort (V-02)

    # SDD: V-01 — site JSON acima do teto permanece erro (sem regressão)
    async def test_site_json_over_limit_still_errors(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                content=b'{"x": "' + b"y" * 10_000 + b'"}',
                request=request,
            )

        gateway, _ = _site_gateway(httpx.MockTransport(handler), limits=SMALL_LIMITS)
        with pytest.raises(ExternalFetchError, match="teto"):
            await _fetch_site(gateway)

    # SDD: REQ-038 (QO-015) — corte de caracteres enviados ao prompt
    async def test_prompt_char_limit_truncates_text(self) -> None:
        body = "palavra " * 20_000  # ~160k chars, abaixo do teto de bytes

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                headers={"content-type": "text/plain"},
                text=body,
                request=request,
            )

        gateway, audit = _site_gateway(
            httpx.MockTransport(handler),
            limits=ExternalFetchLimits(
                min_request_interval_seconds=0.0, max_response_bytes=1_000_000
            ),
        )
        data = await _fetch_site(gateway)

        assert isinstance(data, str)
        assert len(data) == MAX_PROMPT_CONTENT_CHARS
        assert _response_payloads(audit)[0]["truncated"] is True

    # SDD: R-02 (revisão) — corpo exatamente no teto não é truncado
    async def test_body_exactly_at_limit_is_not_truncated(self) -> None:
        body = "a" * 64  # tamanho exato do teto de SMALL_LIMITS

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200, headers={"content-type": "text/plain"}, text=body, request=request
            )

        gateway, audit = _site_gateway(
            httpx.MockTransport(handler), limits=SMALL_LIMITS
        )
        data = await _fetch_site(gateway)
        assert data == body
        assert _response_payloads(audit)[0]["truncated"] is False

    # SDD: R-02 (revisão) — multibyte UTF-8 na fronteira do corte:
    # decodificação com errors="replace" não pode falhar nem corromper
    # o texto anterior ao corte.
    async def test_multibyte_boundary_does_not_fail(self) -> None:
        # 63 bytes ASCII + "ão" (2 bytes): o corte em 64 cai no meio do
        # primeiro multibyte.
        body = "a" * 63 + "ão "
        assert len(body.encode()) > 64

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200, headers={"content-type": "text/plain"}, text=body, request=request
            )

        gateway, _ = _site_gateway(
            httpx.MockTransport(handler), limits=SMALL_LIMITS
        )
        data = await _fetch_site(gateway)
        assert isinstance(data, str)
        assert data.startswith("a" * 63)

    # SDD: RN-017 — divulgação nunca carrega o corpo (nem em modo texto)
    async def test_disclosure_never_contains_body(self) -> None:
        secret = "corpo-secreto-nao-divulgado"

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                headers={"content-type": "text/plain"},
                text=secret * 100,
                request=request,
            )

        gateway, audit = _site_gateway(httpx.MockTransport(handler))
        await _fetch_site(gateway)
        for record in audit.records:
            import json as _json

            assert secret not in _json.dumps(record["payload"])
