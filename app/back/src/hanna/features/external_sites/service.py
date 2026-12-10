"""Serviço de sites permitidos (REQ-022..027, plano §4.1).

Regras do domínio:
- cadastro validado (normalização estrita + SSRF — REQ-024): violações
  resultam em 422 com mensagem clara e codes distintos
  (``invalid_url``/``forbidden_host``/``unresolvable_host``);
- edição de URL exige revalidação completa (P4 — REQ-024 cobre
  "cadastro/edição"); desativação/reativação via ``enabled``;
- remoção física (Q-T03): sem FK de entrada, histórico intacto (RN-019);
- lookup do gateway/schedules usa ``repository.get_by_id`` (P2 —
  ownership garantida na criação/edição do agendamento).
"""

# SDD: REQ-022, REQ-023, REQ-024, RN-019, AC-035, AC-036
from uuid import UUID

from hanna.features.external_sites.repository import (
    ExternalSite,
    ExternalSiteRepository,
)
from hanna.integrations.ssrf import (
    HostResolver,
    NormalizedUrl,
    SsrfValidationError,
    assert_public_addresses,
    normalize_url,
    system_host_resolver,
)
from hanna.shared.db import DatabasePool
from hanna.shared.exceptions import DomainError, NotFoundError
from hanna.shared.logging import get_logger

logger = get_logger(__name__)


class ExternalSiteValidationError(DomainError):
    """Payload de site permitido inválido (URL/host — REQ-024)."""

    status_code = 422

    def __init__(self, message: str, code: str) -> None:
        super().__init__(message, code=code)


class ExternalSiteService:
    """Regras da allowlist de acesso externo (plano §4.1)."""

    def __init__(
        self,
        pool: DatabasePool,
        sites: ExternalSiteRepository,
        *,
        host_resolver: HostResolver | None = None,
    ) -> None:
        self._pool = pool
        self._sites = sites
        self._resolver: HostResolver = host_resolver or system_host_resolver

    async def create(self, *, user_id: UUID, name: str, url: str) -> ExternalSite:
        """Cadastra site permitido após normalização + SSRF (REQ-022/024)."""
        normalized = await self._validate_url(url)
        async with self._pool.transaction() as conn:
            site = await self._sites.create(
                conn, user_id=user_id, name=name, url=normalized.url
            )
        logger.info("external_site_created", site_id=str(site.id), host=normalized.host)
        return site

    async def list_page(
        self, *, user_id: UUID, limit: int = 50, offset: int = 0
    ) -> tuple[list[ExternalSite], int]:
        return await self._sites.list_page(user_id=user_id, limit=limit, offset=offset)

    async def find_enabled_by_host(
        self, *, user_id: UUID, host: str
    ) -> ExternalSite | None:
        """Site habilitado da allowlist cujo host normalizado coincide (V-02).

        Usado pelo fast path da consulta web (QO-020): o host do URL
        proposto é comparado com o host **normalizado** de cada site
        (mesmo padrão de ``normalize_url`` — sem ambiguidade de
        subdomínio/caixa); sites desabilitados nunca contam como
        autorização.
        """
        sites, _total = await self._sites.list_page(user_id=user_id, limit=500)
        for site in sites:
            if not site.enabled:
                continue
            try:
                normalized = normalize_url(site.url)
            except SsrfValidationError:
                continue
            if normalized.host == host:
                return site
        return None

    async def update(
        self,
        user_id: UUID,
        site_id: UUID,
        *,
        name: str | None = None,
        url: str | None = None,
        enabled: bool | None = None,
    ) -> ExternalSite:
        """Renomear, editar URL (revalida — P4) e desativar/reativar."""
        normalized: NormalizedUrl | None = None
        if url is not None:
            normalized = await self._validate_url(url)
        async with self._pool.transaction() as conn:
            site = await self._sites.get_for_update(
                conn, user_id=user_id, site_id=site_id
            )
            if site is None:
                raise NotFoundError("Site permitido não encontrado.")
            updated = await self._sites.update_fields(
                conn,
                site=site,
                name=name,
                url=normalized.url if normalized is not None else url,
                enabled=enabled,
            )
        return updated

    async def set_enabled(
        self, user_id: UUID, site_id: UUID, *, enabled: bool
    ) -> ExternalSite:
        """Desativa/reativa preservando nome/URL para auditoria (RN-019)."""
        return await self.update(user_id, site_id, enabled=enabled)

    async def delete(self, user_id: UUID, site_id: UUID) -> None:
        """Remoção física (Q-T03); agendamentos que o referenciem ficam
        intactos e o fetch futuro é bloqueado auditado (REQ-026)."""
        async with self._pool.transaction() as conn:
            site = await self._sites.get_for_update(
                conn, user_id=user_id, site_id=site_id
            )
            if site is None:
                raise NotFoundError("Site permitido não encontrado.")
            await self._sites.delete(conn, site=site)
        logger.info("external_site_deleted", site_id=str(site_id))

    async def _validate_url(self, raw: str) -> NormalizedUrl:
        """Normaliza + valida SSRF, convertendo violações em 422 (REQ-024)."""
        try:
            normalized = normalize_url(raw)
        except SsrfValidationError as exc:
            raise ExternalSiteValidationError(exc.message, exc.code) from exc
        try:
            await assert_public_addresses(self._resolver, normalized.host)
        except SsrfValidationError as exc:
            raise ExternalSiteValidationError(exc.message, exc.code) from exc
        return normalized
