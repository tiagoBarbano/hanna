"""Ponto único de divulgação/controle de dados externos (RNF-004/RN-009).

Regras aprovadas:
- **Nenhum envio por padrão** (RN-009/AC-026): sem opt-in explícito,
  qualquer operação que dependa de envio fora do ambiente local falha
  ANTES de enviar qualquer dado.
- **Opt-in explícito** via configuração (``HANNA_EXTERNAL_ENABLED``).
- **Divulgação obrigatória** (RNF-004/AC-020): toda transmissão externa
  registrada em ``audit_logs`` (``ExternalDataUsed``) e emitida como
  evento ``ExternalDataUsed`` no barramento in-process.

O gateway concentra dois caminhos de consulta somente-leitura:

- provedores do **registro fechado** (``ProviderSpec`` — ex.: CoinGecko,
  QO-009);
- **sites permitidos** pelo usuário (allowlist ``external_sites``, V012):
  ``provider="site"`` resolve ``site_id`` via ``site_resolver`` injetado,
  exige site ativo (RN-016) e revalida SSRF do IP resolvido imediatamente
  antes do GET (RNF-005).

Qualquer integração futura passa por este mesmo ponto; a divulgação
(divulgação obrigatória RNF-004/AC-020) nunca inclui corpo de resposta
(RN-017).
"""

# SDD: RNF-004, RN-009, AC-020, AC-026
# SDD: REQ-018, RN-011, AC-028, AC-029 (fetch_json — agendamentos)
# SDD: REQ-025, REQ-026, REQ-027, RN-016, RN-017, RNF-005, AC-037, AC-038, AC-039
# SDD: REQ-036, REQ-037, REQ-038, RN-020, RN-021, AC-052, AC-053
# (conteúdo livre — caminho site)
import asyncio
import json
import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal, NamedTuple, NoReturn, Protocol
from uuid import UUID

import httpx

from hanna.features.activities.repository import AuditLogRepository
from hanna.integrations.providers import ProviderSpec
from hanna.integrations.ssrf import (
    HostResolver,
    SsrfValidationError,
    assert_public_addresses,
    normalize_url,
    system_host_resolver,
)
from hanna.integrations.web_text import extract_visible_text
from hanna.shared.events import InProcessEventBus
from hanna.shared.exceptions import DomainError
from hanna.shared.logging import get_logger

logger = get_logger(__name__)

#: Evento de domínio emitido quando há divulgação de uso externo (plano §4.8).
EXTERNAL_USED_EVENT = "ExternalDataUsed"

#: Ações auditadas no ponto único de divulgação.
AUDIT_ACTION_EXTERNAL_USED = "ExternalDataUsed"
AUDIT_ACTION_EXTERNAL_BLOCKED = "ExternalDataBlocked"

# SDD: REQ-038, AC-053 — corte do conteúdo de texto enviado à inferência
# local (custo de contexto; QO-015). Aplicado APÓS a extração e o
# truncamento de rede; ambos os cortes marcam ``truncated`` na divulgação.
MAX_PROMPT_CONTENT_CHARS = 24_000


class FetchResult(NamedTuple):
    """Resultado de um GET com limites.

    Attributes:
        payload: JSON decodificado (modo ``json``) ou texto visível
            normalizado (modo ``text``).
        response_bytes: comprimento do corpo lido na rede, **pós-abort**
            (no truncamento de texto, o teto atingido — V-02 da
            validação do plano).
        mode: ``"json"`` ou ``"text"``.
        truncated: True quando houve corte (rede ou prompt).
    """

    payload: object
    response_bytes: int
    mode: Literal["json", "text"]
    truncated: bool


def _content_type_is_json(content_type: str) -> bool:
    """True para ``application/json`` e sufixos ``+json`` (RFC 6839)."""
    mime = content_type.split(";", 1)[0].strip().lower()
    return mime == "application/json" or mime.endswith("+json")

#: Statuses que motivam retry limitado do fetch externo (plano §4.3).
_RETRYABLE_STATUSES = frozenset({429, 500, 502, 503, 504})

#: Nome do provedor da allowlist de sites permitidos (REQ-025 — registro
#: fechado: apenas provedores do registro e o caminho ``site``).
SITE_PROVIDER = "site"

#: Provedor da consulta única aprovada (``consulta-web-agente`` —
#: REQ-047). Distingue o tráfego de consulta avulsa do caminho ``site``
#: na auditoria; o caminho só é chamado pelo executor a partir de
#: ``approval_requests`` APROVADA (validação na borda de uso).
CONSULT_PROVIDER = "consult_approved_url"

#: Motivos de bloqueio auditado do caminho ``site`` (REQ-026/AC-039, Q-T07).
BLOCK_REASON_NO_OPT_IN = "no_explicit_opt_in"
BLOCK_REASON_UNKNOWN_PROVIDER = "unknown_provider"
BLOCK_REASON_SITE_NOT_FOUND = "site_not_found"
BLOCK_REASON_SITE_DISABLED = "site_disabled"
BLOCK_REASON_SSRF_BLOCKED = "ssrf_blocked"


@dataclass(frozen=True)
class ExternalFetchLimits:
    """Limites de rede do fetch externo (plano §4.5 — defaults seguros)."""

    timeout_seconds: float = 10.0
    connect_timeout_seconds: float = 5.0
    max_retries: int = 2
    max_response_bytes: int = 1_048_576
    min_request_interval_seconds: float = 2.0


class ExternalFetchError(RuntimeError):
    """Falha de rede/resposta no fetch externo (exceção do gateway)."""


class _NonRetryableFetchError(ExternalFetchError):
    """Erro 4xx/tamanho de resposta: não vale retry (uso interno)."""


@dataclass(frozen=True)
class ExternalDataPolicy:
    """Política de dados externos — opt-in explícito (RN-009).

    Attributes:
        enabled: ``False`` por padrão; só ``True`` com configuração
            explícita do usuário permite transmissão externa.
    """

    enabled: bool = False


@dataclass(frozen=True)
class SiteRecord:
    """Registro de site permitido resolvido pelo gateway (REQ-025).

    Superfície mínima consumida pelo fetch — nunca expõe ``user_id``.
    """

    id: UUID
    name: str
    url: str
    enabled: bool


class SiteResolver(Protocol):
    """Seam de lookup da allowlist (plano §4.3).

    O repositório concreto é adaptado na composição (``main.py`` e
    ``worker/__main__.py``); o protocolo vive aqui para evitar import
    cíclico de features em ``integrations``.
    """

    async def get(self, site_id: UUID) -> SiteRecord | None:
        """Registro do site pelo ``site_id`` (``None`` se inexistente)."""
        ...


class ExternalTransmissionBlockedError(DomainError):
    """Envio externo bloqueado: sem opt-in, destino inválido ou SSRF."""

    status_code = 403

    def __init__(self, destination: str, reason: str = "no_explicit_opt_in") -> None:
        super().__init__(
            "External transmission is disabled by default (RN-009)",
            code="external_transmission_blocked",
            details={"destination": destination, "reason": reason},
        )


class ExternalDataGateway:
    """Ponto único por onde qualquer dado externo passa (RNF-004).

    Invariantes:
    - toda execução declara ``external=False`` por padrão;
    - transmissão exige opt-in da política E declaração explícita;
    - sem isso, falha sem enviar (AC-026) e o bloqueio é auditado;
    - com opt-in, a divulgação (``ExternalDataUsed``) é obrigatória (AC-020).
    """

    def __init__(
        self,
        policy: ExternalDataPolicy,
        audit_repository: AuditLogRepository,
        *,
        event_bus: InProcessEventBus | None = None,
        providers: Mapping[str, ProviderSpec] | None = None,
        limits: ExternalFetchLimits | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        site_resolver: SiteResolver | None = None,
        host_resolver: HostResolver | None = None,
    ) -> None:
        self._policy = policy
        self._audit = audit_repository
        self._event_bus = event_bus
        self._providers: Mapping[str, ProviderSpec] = providers or {}
        self._limits = limits or ExternalFetchLimits()
        self._transport = transport
        #: Seam de lookup da allowlist (composição adapta o repositório).
        self._site_resolver = site_resolver
        #: Seam de DNS para a revalidação SSRF pré-GET (RNF-005/Q-T01).
        self._host_resolver: HostResolver = host_resolver or system_host_resolver
        #: Rate limit por host (intervalo mínimo entre requisições).
        self._last_request_at: dict[str, float] = {}
        self._host_lock = asyncio.Lock()

    async def transmit(
        self,
        *,
        destination: str,
        payload: dict[str, Any],
        external: bool = False,
    ) -> None:
        """Transmite dados a um serviço externo sob controle obrigatório.

        Raises:
            ExternalTransmissionBlockedError: sem opt-in ou sem declaração
                ``external=True`` — nada é enviado (AC-026).
        """
        if not (self._policy.enabled and external):
            await self._audit.record(
                actor="system",
                action=AUDIT_ACTION_EXTERNAL_BLOCKED,
                target=destination,
                payload={"reason": "no_explicit_opt_in"},
            )
            logger.warning("external_transmission_blocked", destination=destination)
            raise ExternalTransmissionBlockedError(destination)

        # MVP sem serviço externo implementado (plano §4.7): a transmissão
        # é registrada/divulgada, nunca executada contra destinos reais.
        await self._audit.record(
            actor="system",
            action=AUDIT_ACTION_EXTERNAL_USED,
            target=destination,
            payload={"payload_keys": sorted(payload.keys())},
        )
        if self._event_bus is not None:
            await self._event_bus.publish(
                EXTERNAL_USED_EVENT,
                {"destination": destination, "payload_keys": sorted(payload.keys())},
            )
        logger.info("external_data_used", destination=destination)

    async def fetch_json(
        self, provider: str, params: dict[str, Any] | None = None
    ) -> object:
        """Consulta somente-leitura de um provedor registrado (plano §4.3).

        Opt-in duplo: política global ``HANNA_EXTERNAL_ENABLED`` **e**
        declaração pelo chamador (provider do agendamento). Sem opt-in,
        falha sem rede e audita o bloqueio (AC-029); com opt-in, a
        divulgação é registrada ANTES da requisição e o resultado DEPOIS
        (AC-028). Aplica timeout, teto de resposta, rate limit por host e
        retry limitado em 429/5xx.

        Raises:
            ExternalTransmissionBlockedError: sem opt-in, provedor
                desconhecido (registro fechado — nada sai sem declaração),
                ``site_id`` ausente/inexistente, site desativado ou SSRF
                (caminho ``site`` — REQ-026/AC-039).
            ExternalFetchError: falha de rede/resposta após tentativas.
        """
        params = params or {}
        # 1. Política ANTES de qualquer lookup (RN-016/AC-029): sem opt-in
        # não há rede nem consulta ao banco.
        if not self._policy.enabled:
            await self._block(
                target=provider,
                reason=BLOCK_REASON_NO_OPT_IN,
                payload={"reason": BLOCK_REASON_NO_OPT_IN, "provider": provider},
            )

        # 2. Caminho da allowlist de sites permitidos (REQ-025).
        if provider == SITE_PROVIDER:
            return await self._fetch_site(params)

        # 3. Provedores do registro fechado mantêm o comportamento vigente
        # (V-03): fora do registro, bloqueio sem rede.
        spec = self._providers.get(provider)
        if spec is None:
            await self._block(
                target=provider,
                reason=BLOCK_REASON_UNKNOWN_PROVIDER,
                payload={
                    "reason": BLOCK_REASON_UNKNOWN_PROVIDER,
                    "provider": provider,
                },
            )

        destination = spec.base_url

        # Divulgação obrigatória ANTES da requisição (AC-020/AC-028).
        await self._audit.record(
            actor="system",
            action=AUDIT_ACTION_EXTERNAL_USED,
            target=destination,
            payload={
                "provider": provider,
                "params": params or {},
                "phase": "request",
            },
        )
        if self._event_bus is not None:
            await self._event_bus.publish(
                EXTERNAL_USED_EVENT,
                {"destination": destination, "provider": provider, "phase": "request"},
            )
        logger.info("external_fetch_request", provider=provider)

        path, query = spec.build_url(params or {})
        url = f"{spec.base_url}{path}"
        # Registro fechado: JSON obrigatório (AC-054 — sem mudança de
        # comportamento).
        result = await self._fetch_with_limits(url, query, provider=provider)
        payload, response_bytes = result.payload, result.response_bytes

        # Resultado registrado DEPOIS da resposta (nunca segredos); o
        # comprimento da resposta é registrado sem o corpo (RN-017/S-02).
        await self._audit.record(
            actor="system",
            action=AUDIT_ACTION_EXTERNAL_USED,
            target=destination,
            payload={
                "provider": provider,
                "phase": "response",
                "status": "ok",
                "response_bytes": response_bytes,
            },
        )
        if self._event_bus is not None:
            await self._event_bus.publish(
                EXTERNAL_USED_EVENT,
                {
                    "destination": destination,
                    "provider": provider,
                    "phase": "response",
                    "response_bytes": response_bytes,
                },
            )
        return payload

    async def fetch_approved_url(self, url: str) -> FetchResult:
        """Fetch de URL de consulta única aprovada (REQ-047, passo 2).

        Caminho da consulta avulsa (domínio fora da allowlist): só é
        chamado pelo executor de propostas a partir de
        ``approval_requests`` APROVADA — a validação na borda de uso é
        responsabilidade do executor (mesmo padrão REQ-043). Reaplica os
        guards do caminho ``site``: opt-in, revalidação SSRF
        imediatamente antes do GET, rate limit por host, retry limitado,
        redirects nunca seguidos, teto de bytes e truncamento de prompt.
        O corpo nunca é persistido (RN-017) — só metadados são auditados.

        Args:
            url: URL declarada na proposta (já validada como ``https://``
                na borda de detecção; re-normalizada aqui com o mesmo
                padrão da allowlist).

        Returns:
            :class:`FetchResult` — payload já processado (JSON ou texto
            visível), ``response_bytes``, ``mode`` e ``truncated``.

        Raises:
            ExternalTransmissionBlockedError: sem opt-in ou alvo bloqueado
                por SSRF — sem rede, com o bloqueio auditado.
            ExternalFetchError: falha de rede/resposta após tentativas.
        """
        # SDD: REQ-047, REQ-048 — opt-in antes de qualquer lookup/rede.
        if not self._policy.enabled:
            await self._block(
                target=url,
                reason=BLOCK_REASON_NO_OPT_IN,
                payload={
                    "reason": BLOCK_REASON_NO_OPT_IN,
                    "provider": CONSULT_PROVIDER,
                },
            )

        # Revalidação SSRF imediatamente antes do GET (mesma ordem
        # defensiva do caminho site); o alvo é tratado como não confiável.
        try:
            normalized = normalize_url(url)
            await assert_public_addresses(self._host_resolver, normalized.host)
        except SsrfValidationError as exc:
            await self._block(
                target=url,
                reason=BLOCK_REASON_SSRF_BLOCKED,
                payload={
                    "reason": BLOCK_REASON_SSRF_BLOCKED,
                    "provider": CONSULT_PROVIDER,
                    "url": url,
                    "ssrf_code": exc.code,
                },
            )

        # Divulgação ANTES da requisição — sem corpo (RN-017).
        await self._audit.record(
            actor="system",
            action=AUDIT_ACTION_EXTERNAL_USED,
            target=normalized.url,
            payload={
                "provider": CONSULT_PROVIDER,
                "url": normalized.url,
                "phase": "request",
            },
        )
        if self._event_bus is not None:
            await self._event_bus.publish(
                EXTERNAL_USED_EVENT,
                {
                    "destination": normalized.url,
                    "provider": CONSULT_PROVIDER,
                    "phase": "request",
                },
            )
        logger.info("external_fetch_request", provider=CONSULT_PROVIDER)

        # SDD: REQ-047 — conteúdo livre: content-type decide JSON ou
        # texto (mesmo comportamento do caminho site, REQ-036).
        result = await self._fetch_with_limits(
            normalized.url, {}, provider=CONSULT_PROVIDER, expect="auto"
        )

        # Resultado registrado DEPOIS da resposta — metadados, nunca
        # corpo (RN-017).
        await self._audit.record(
            actor="system",
            action=AUDIT_ACTION_EXTERNAL_USED,
            target=normalized.url,
            payload={
                "provider": CONSULT_PROVIDER,
                "url": normalized.url,
                "phase": "response",
                "status": "ok",
                "response_bytes": result.response_bytes,
                "mode": result.mode,
                "truncated": result.truncated,
            },
        )
        if self._event_bus is not None:
            await self._event_bus.publish(
                EXTERNAL_USED_EVENT,
                {
                    "destination": normalized.url,
                    "provider": CONSULT_PROVIDER,
                    "phase": "response",
                    "response_bytes": result.response_bytes,
                    "mode": result.mode,
                    "truncated": result.truncated,
                },
            )
        return result

    async def _block(
        self, *, target: str, reason: str, payload: dict[str, Any]
    ) -> NoReturn:
        """Registra bloqueio auditado e levanta o erro 403 — sem rede.

        Raises:
            ExternalTransmissionBlockedError: sempre; o motivo fica em
                ``details["reason"]`` e no payload auditado (Q-T07).
        """
        await self._audit.record(
            actor="system",
            action=AUDIT_ACTION_EXTERNAL_BLOCKED,
            target=target,
            payload=payload,
        )
        logger.warning(
            "external_transmission_blocked",
            target=target,
            reason=reason,
        )
        raise ExternalTransmissionBlockedError(target, reason)

    async def _fetch_site(self, params: dict[str, Any]) -> object:
        """Fetch da allowlist de sites permitidos (REQ-025..027).

        Ordem defensiva (plano §4.3): ``site_id`` ausente/inválido,
        lookup da allowlist, estado ``enabled`` e revalidação SSRF do IP
        imediatamente antes do GET (RNF-005/Q-T01) — todos os bloqueios
        auditados **sem rede**. Divulgação com ``site_id`` + URL
        normalizada, nunca corpo de resposta (RN-017/Q-T07).
        """
        raw_site_id = params.get("site_id")
        site_id: UUID | None = None
        if isinstance(raw_site_id, str):
            try:
                site_id = UUID(raw_site_id)
            except ValueError:
                site_id = None
        if site_id is None or self._site_resolver is None:
            await self._block(
                target=SITE_PROVIDER,
                reason=BLOCK_REASON_SITE_NOT_FOUND,
                payload={
                    "reason": BLOCK_REASON_SITE_NOT_FOUND,
                    "provider": SITE_PROVIDER,
                    "site_id": raw_site_id if isinstance(raw_site_id, str) else None,
                },
            )

        site = await self._site_resolver.get(site_id)
        if site is None:
            await self._block(
                target=SITE_PROVIDER,
                reason=BLOCK_REASON_SITE_NOT_FOUND,
                payload={
                    "reason": BLOCK_REASON_SITE_NOT_FOUND,
                    "provider": SITE_PROVIDER,
                    "site_id": str(site_id),
                },
            )
        if not site.enabled:
            await self._block(
                target=site.url,
                reason=BLOCK_REASON_SITE_DISABLED,
                payload={
                    "reason": BLOCK_REASON_SITE_DISABLED,
                    "provider": SITE_PROVIDER,
                    "site_id": str(site_id),
                    "url": site.url,
                },
            )

        # Revalidação SSRF imediatamente antes do GET (RNF-005/Q-T01);
        # a URL já validada no cadastro é tratada como não confiável.
        target = site.url
        try:
            normalized = normalize_url(site.url)
            target = normalized.url
            await assert_public_addresses(self._host_resolver, normalized.host)
        except SsrfValidationError as exc:
            await self._block(
                target=target,
                reason=BLOCK_REASON_SSRF_BLOCKED,
                payload={
                    "reason": BLOCK_REASON_SSRF_BLOCKED,
                    "provider": SITE_PROVIDER,
                    "site_id": str(site_id),
                    "url": site.url,
                    "ssrf_code": exc.code,
                },
            )

        # Divulgação ANTES da requisição (AC-020/AC-037) — sem corpo (RN-017).
        await self._audit.record(
            actor="system",
            action=AUDIT_ACTION_EXTERNAL_USED,
            target=normalized.url,
            payload={
                "provider": SITE_PROVIDER,
                "site_id": str(site_id),
                "url": normalized.url,
                "phase": "request",
            },
        )
        if self._event_bus is not None:
            await self._event_bus.publish(
                EXTERNAL_USED_EVENT,
                {
                    "destination": normalized.url,
                    "provider": SITE_PROVIDER,
                    "site_id": str(site_id),
                    "phase": "request",
                },
            )
        logger.info(
            "external_fetch_request", provider=SITE_PROVIDER, site_id=str(site_id)
        )

        # SDD: REQ-036 — caminho site aceita conteúdo livre (content-type
        # decide JSON ou texto); controles acima permanecem (RN-020).
        result = await self._fetch_with_limits(
            normalized.url, {}, provider=SITE_PROVIDER, expect="auto"
        )
        payload = result.payload

        # Resultado registrado DEPOIS da resposta — sem corpo (RN-017);
        # o comprimento da resposta é registrado (RN-017/S-02) e os flags
        # aditivos mode/truncated indicam como o conteúdo foi tratado
        # (REQ-038; corpo nunca é registrado).
        await self._audit.record(
            actor="system",
            action=AUDIT_ACTION_EXTERNAL_USED,
            target=normalized.url,
            payload={
                "provider": SITE_PROVIDER,
                "site_id": str(site_id),
                "url": normalized.url,
                "phase": "response",
                "status": "ok",
                "response_bytes": result.response_bytes,
                "mode": result.mode,
                "truncated": result.truncated,
            },
        )
        if self._event_bus is not None:
            await self._event_bus.publish(
                EXTERNAL_USED_EVENT,
                {
                    "destination": normalized.url,
                    "provider": SITE_PROVIDER,
                    "site_id": str(site_id),
                    "phase": "response",
                    "response_bytes": result.response_bytes,
                    "mode": result.mode,
                    "truncated": result.truncated,
                },
            )
        return payload

    async def _fetch_with_limits(
        self,
        url: str,
        query: dict[str, str],
        *,
        provider: str,
        expect: Literal["json", "auto"] = "json",
    ) -> FetchResult:
        """Executa o GET com rate limit, retry limitado e teto de bytes.

        ``expect="json"`` mantém o comportamento vigente (teto estrito +
        ``json.loads`` — registro fechado, AC-054). ``expect="auto"``
        (caminho ``site``, REQ-036): o content-type decide — JSON é
        parseado como hoje; qualquer outro content-type entra em modo
        texto, em que o corpo acima do teto é **truncado no teto** (não
        mais erro — REQ-038/AC-053), HTML passa por
        :func:`extract_visible_text` (REQ-037) e o texto final é cortado
        em :data:`MAX_PROMPT_CONTENT_CHARS`. Em ambos os modos o corpo
        nunca sai daqui sem processamento e nunca é persistido (RN-017).

        Returns:
            :class:`FetchResult` — payload, ``response_bytes``
            (pós-abort), ``mode`` e ``truncated``.
        """
        limits = self._limits
        host = httpx.URL(url).host or url
        attempts = limits.max_retries + 1
        timeout = httpx.Timeout(
            limits.timeout_seconds, connect=limits.connect_timeout_seconds
        )
        async with self._host_lock:
            last = self._last_request_at.get(host)
            if last is not None:
                elapsed = time.monotonic() - last
                wait = limits.min_request_interval_seconds - elapsed
                if wait > 0:
                    await asyncio.sleep(wait)
            self._last_request_at[host] = time.monotonic()

            async with httpx.AsyncClient(
                timeout=timeout,
                transport=self._transport,
                # Q-T02: redirects nunca seguidos (elimina a classe
                # "redirect para alvo privado"); mudança futura exige
                # reverificação SSRF por hop + teste (risk R-07).
                follow_redirects=False,
            ) as client:
                last_error: Exception | None = None
                for _attempt in range(attempts):
                    try:
                        async with client.stream("GET", url, params=query) as response:
                            status = response.status_code
                            if status in _RETRYABLE_STATUSES:
                                last_error = ExternalFetchError(f"status {status}")
                                continue
                            if status >= 300:
                                # 3xx nunca é seguido (Q-T02) nem repetido:
                                # resposta 3xx de um site é falha, não
                                # condição transitória de rede.
                                raise _NonRetryableFetchError(f"status {status}")
                            is_json = expect == "json"
                            content_type = response.headers.get("content-type", "")
                            if expect == "auto":
                                is_json = _content_type_is_json(content_type)
                            body = bytearray()
                            truncated = False
                            async for chunk in response.aiter_bytes(65_536):
                                body.extend(chunk)
                                if len(body) > limits.max_response_bytes:
                                    if expect == "auto" and not is_json:
                                        # Modo texto: corta no teto e
                                        # segue (REQ-038); o corte UTF-8
                                        # parcial é resolvido na decodificação
                                        # com ``errors="replace"`` (V-02).
                                        del body[limits.max_response_bytes :]
                                        truncated = True
                                        break
                                    raise _NonRetryableFetchError(
                                        "resposta acima do teto configurado"
                                    )
                            if is_json:
                                try:
                                    payload: object = json.loads(bytes(body))
                                except json.JSONDecodeError as exc:
                                    raise ExternalFetchError(
                                        "resposta não é JSON"
                                    ) from exc
                                return FetchResult(
                                    payload, len(body), "json", False
                                )
                            # SDD: REQ-037, REQ-038 — modo texto.
                            text = bytes(body).decode("utf-8", errors="replace")
                            if "html" in content_type.lower():
                                text = extract_visible_text(text)
                            if len(text) > MAX_PROMPT_CONTENT_CHARS:
                                text = text[:MAX_PROMPT_CONTENT_CHARS]
                                truncated = True
                            return FetchResult(text, len(body), "text", truncated)
                    except _NonRetryableFetchError:
                        raise
                    except (httpx.TransportError, ExternalFetchError) as exc:
                        last_error = exc
                raise ExternalFetchError(
                    f"fetch externo falhou após {attempts} tentativa(s): {last_error}"
                ) from last_error
