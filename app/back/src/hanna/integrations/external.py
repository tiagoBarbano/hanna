"""Ponto único de divulgação/controle de dados externos (RNF-004/RN-009).

Regras aprovadas:
- **Nenhum envio por padrão** (RN-009/AC-026): sem opt-in explícito,
  qualquer operação que dependa de envio fora do ambiente local falha
  ANTES de enviar qualquer dado.
- **Opt-in explícito** via configuração (``HANNA_EXTERNAL_ENABLED``).
- **Divulgação obrigatória** (RNF-004/AC-020): toda transmissão externa
  registrada em ``audit_logs`` (``ExternalDataUsed``) e emitida como
  evento ``ExternalDataUsed`` no barramento in-process.

O gateway não possui cliente HTTP: no MVP não existe serviço externo
implementado (plano §4.7 — "interface sem implementação de serviço
externo"); a "transmissão" é o registro auditável da decisão. Qualquer
integração futura passa por este mesmo ponto.
"""

# SDD: RNF-004, RN-009, AC-020, AC-026
# SDD: REQ-018, RN-011, AC-028, AC-029 (fetch_json — agendamentos)
import asyncio
import json
import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import httpx

from hanna.features.activities.repository import AuditLogRepository
from hanna.integrations.providers import ProviderSpec
from hanna.shared.events import InProcessEventBus
from hanna.shared.exceptions import DomainError
from hanna.shared.logging import get_logger

logger = get_logger(__name__)

#: Evento de domínio emitido quando há divulgação de uso externo (plano §4.8).
EXTERNAL_USED_EVENT = "ExternalDataUsed"

#: Ações auditadas no ponto único de divulgação.
AUDIT_ACTION_EXTERNAL_USED = "ExternalDataUsed"
AUDIT_ACTION_EXTERNAL_BLOCKED = "ExternalDataBlocked"

#: Statuses que motivam retry limitado do fetch externo (plano §4.3).
_RETRYABLE_STATUSES = frozenset({429, 500, 502, 503, 504})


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


class ExternalTransmissionBlockedError(DomainError):
    """Envio externo bloqueado: sem opt-in ou sem declaração ``external``."""

    status_code = 403

    def __init__(self, destination: str) -> None:
        super().__init__(
            "External transmission is disabled by default (RN-009)",
            code="external_transmission_blocked",
            details={"destination": destination},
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
    ) -> None:
        self._policy = policy
        self._audit = audit_repository
        self._event_bus = event_bus
        self._providers: Mapping[str, ProviderSpec] = providers or {}
        self._limits = limits or ExternalFetchLimits()
        self._transport = transport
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
            ExternalTransmissionBlockedError: sem opt-in ou provedor
                desconhecido (registro fechado — nada sai sem declaração).
            ExternalFetchError: falha de rede/resposta após tentativas.
        """
        spec = self._providers.get(provider)
        destination = spec.base_url if spec is not None else provider
        if spec is None or not self._policy.enabled:
            reason = "unknown_provider" if spec is None else "no_explicit_opt_in"
            await self._audit.record(
                actor="system",
                action=AUDIT_ACTION_EXTERNAL_BLOCKED,
                target=destination,
                payload={"reason": reason, "provider": provider},
            )
            logger.warning(
                "external_transmission_blocked",
                destination=destination,
                provider=provider,
            )
            raise ExternalTransmissionBlockedError(destination)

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
        payload = await self._fetch_with_limits(url, query, provider=provider)

        # Resultado registrado DEPOIS da resposta (nunca segredos).
        await self._audit.record(
            actor="system",
            action=AUDIT_ACTION_EXTERNAL_USED,
            target=destination,
            payload={
                "provider": provider,
                "phase": "response",
                "status": "ok",
            },
        )
        if self._event_bus is not None:
            await self._event_bus.publish(
                EXTERNAL_USED_EVENT,
                {"destination": destination, "provider": provider, "phase": "response"},
            )
        return payload

    async def _fetch_with_limits(
        self, url: str, query: dict[str, str], *, provider: str
    ) -> object:
        """Executa o GET com rate limit, retry limitado e teto de bytes."""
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
                timeout=timeout, transport=self._transport
            ) as client:
                last_error: Exception | None = None
                for _attempt in range(attempts):
                    try:
                        async with client.stream("GET", url, params=query) as response:
                            status = response.status_code
                            if status in _RETRYABLE_STATUSES:
                                last_error = ExternalFetchError(f"status {status}")
                                continue
                            if status >= 400:
                                raise _NonRetryableFetchError(f"status {status}")
                            body = bytearray()
                            async for chunk in response.aiter_bytes(65_536):
                                body.extend(chunk)
                                if len(body) > limits.max_response_bytes:
                                    raise _NonRetryableFetchError(
                                        "resposta acima do teto configurado"
                                    )
                            try:
                                return json.loads(bytes(body))
                            except json.JSONDecodeError as exc:
                                raise ExternalFetchError("resposta não é JSON") from exc
                    except _NonRetryableFetchError:
                        raise
                    except (httpx.TransportError, ExternalFetchError) as exc:
                        last_error = exc
                raise ExternalFetchError(
                    f"fetch externo falhou após {attempts} tentativa(s): {last_error}"
                ) from last_error
