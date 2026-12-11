"""Serviços da feature MCP: tokens e configuração do servidor.

``McpTokenService`` — regras de tokens bearer do servidor MCP (REQ-062):
- geração com segredo ``secrets.token_urlsafe(32)``, exibido **uma única
  vez** na criação; o banco guarda apenas o hash SHA-256;
- validação em tempo constante (hash primeiro; confirmação final com
  ``hmac.compare_digest``); token desconhecido/revogado → ``None``;
- revogação pelo dono (idempotente) e auditoria de criação/revogação —
  **sem** token nem hash nos payloads/logs (REQ-063, RNF-015).

``McpServerAdminService`` — toggle do servidor no app (REQ-064): linha
única de ``mcp_server_config``, auditada como ``mcp_server_config_updated``
(sem segredos); o servidor só responde com este toggle **e** o env
``HANNA_MCP_SERVER_ENABLED`` ligados (decisão 1 do plano).

``McpConnectorService`` — CRUD de servidores MCP externos (REQ-065):
validação de URL http/https (V-07), credencial no vault Fernet
(fail-closed sem chave — REQ-068), teste de conexão e importação de
ferramentas com classificação por annotation (decisão 8:
``read_only_hint`` → ``CONDICIONADA``; demais → ``PROTEGIDA``; grant
ajustável pelo dono via ``PATCH /api/v1/tools/{id}/permission`` — V-09).

# SDD: REQ-062, REQ-063, REQ-064, RNF-015, AC-076, AC-077, AC-078,
#      REQ-065, REQ-066, REQ-068, RN-029, AC-079, AC-083
"""

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

import asyncpg
import httpx2

from hanna.features.activities.repository import AuditLogRepository
from hanna.features.mcp.connector import (
    DEFAULT_TIMEOUT_SECONDS,
    ConnectorCallResult,
    DiscoveredTool,
    McpConnectorError,
    call_connector_tool,
    discover_tools,
    validate_connector_url,
)
from hanna.features.mcp.models import McpServer, McpServerConfigState, McpToken
from hanna.features.mcp.naming import mcp_tool_name
from hanna.features.mcp.repository import (
    UNSET,
    McpServerConfigRepository,
    McpServerRepository,
    McpTokenRepository,
    _Unset,
)
from hanna.features.mcp.vault import McpVault, McpVaultError
from hanna.features.permissions.repository import (
    ToolPermissionRepository,
    ToolRepository,
)
from hanna.shared.db import DatabasePool
from hanna.shared.exceptions import ConflictError, NotFoundError
from hanna.shared.logging import get_logger

logger = get_logger(__name__)

#: Bytes do segredo do token bearer (32 bytes → ~43 chars urlsafe).
_TOKEN_BYTES = 32


def generate_token() -> str:
    """Gera o segredo do token bearer (exibido uma única vez na criação)."""
    return secrets.token_urlsafe(_TOKEN_BYTES)


def hash_token(token: str) -> str:
    """SHA-256 (hexdigest) do token — o banco nunca guarda o token cru."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class CreatedMcpToken:
    """Resultado da criação: token persistido + segredo (exibido 1×)."""

    token: McpToken
    plaintext: str


@dataclass(frozen=True)
class McpTokenSummary:
    """Projeção segura para listagem — **sem** hash (AC-076/RNF-015)."""

    id: UUID
    label: str
    created_at: datetime
    revoked: bool


class McpTokenService:
    """Regras de tokens bearer do servidor MCP (REQ-062)."""

    def __init__(
        self,
        pool: DatabasePool,
        tokens: McpTokenRepository,
        audit: AuditLogRepository,
    ) -> None:
        self._pool = pool
        self._tokens = tokens
        self._audit = audit

    async def create(self, *, label: str, actor: str = "user") -> CreatedMcpToken:
        """Gera e persiste um token (hash only); retorna o segredo 1×.

        A criação e a auditoria são atômicas (mesma transação). O payload
        de auditoria leva apenas o ``label`` — nunca o token nem o hash
        (REQ-063/RNF-015).
        """
        plaintext = generate_token()
        token_hash = hash_token(plaintext)
        async with self._pool.transaction() as conn:
            token = await self._tokens.create(conn, label=label, token_hash=token_hash)
            await self._audit.record(
                actor=actor,
                action="mcp_token_created",
                target=str(token.id),
                payload={"label": label},
                conn=conn,
            )
        logger.info("mcp_token_created", token_id=str(token.id))
        return CreatedMcpToken(token=token, plaintext=plaintext)

    async def list_tokens(
        self, *, limit: int = 100, offset: int = 0
    ) -> list[McpTokenSummary]:
        """Lista tokens (id/label/created/revoked) — sem hash (AC-076)."""
        tokens, _total = await self._tokens.list_page(limit=limit, offset=offset)
        return [
            McpTokenSummary(
                id=token.id,
                label=token.label,
                created_at=token.created_at,
                revoked=token.revoked_at is not None,
            )
            for token in tokens
        ]

    async def verify(self, plaintext: str) -> McpToken | None:
        """Valida um bearer apresentado (tempo constante; RNF-015).

        O token é hasheado antes da comparação (o segredo nunca é comparado
        em claro) e a confirmação final usa :func:`hmac.compare_digest`.

        Returns:
            O token quando ativo; ``None`` quando desconhecido/revogado/vazio.
        """
        if not plaintext:
            return None
        token_hash = hash_token(plaintext)
        token = await self._tokens.find_by_token_hash(token_hash)
        if token is None or token.revoked_at is not None:
            return None
        if not hmac.compare_digest(token.token_hash, token_hash):
            return None
        return token

    async def revoke(self, token_id: UUID, *, actor: str = "user") -> bool:
        """Revoga um token pelo dono (AC-076); idempotente.

        Returns:
            True quando o token transicionou de ativo para revogado.
        """
        async with self._pool.transaction() as conn:
            revoked = await self._tokens.revoke(conn, token_id)
            if revoked:
                await self._audit.record(
                    actor=actor,
                    action="mcp_token_revoked",
                    target=str(token_id),
                    conn=conn,
                )
        logger.info("mcp_token_revoked", token_id=str(token_id), revoked=revoked)
        return revoked


class McpServerAdminService:
    """Toggle do servidor MCP da HANNA no app (REQ-064).

    O toggle é a camada de app; a camada de deployment é o env
    ``HANNA_MCP_SERVER_ENABLED``. O mount MCP só responde com ambas
    ligadas (decisão 1 do plano); toda alteração é auditada
    (``mcp_server_config_updated`` — sem segredos no payload).
    """

    def __init__(
        self,
        pool: DatabasePool,
        config: McpServerConfigRepository,
        audit: AuditLogRepository,
    ) -> None:
        self._pool = pool
        self._config = config
        self._audit = audit

    async def get_state(self) -> McpServerConfigState:
        """Estado atual do toggle no app."""
        return McpServerConfigState(enabled=await self._config.get_enabled())

    async def set_enabled(
        self, enabled: bool, *, actor: str = "user"
    ) -> McpServerConfigState:
        """Liga/desliga o servidor no app (toggle do dono) e audita."""
        async with self._pool.transaction() as conn:
            await self._config.set_enabled(conn, enabled)
            await self._audit.record(
                actor=actor,
                action="mcp_server_config_updated",
                target="1",
                payload={"enabled": enabled},
                conn=conn,
            )
        logger.info("mcp_server_config_updated", enabled=enabled)
        return McpServerConfigState(enabled=enabled)


@dataclass(frozen=True)
class McpServerSummary:
    """Projeção segura de um servidor externo — **sem** credencial."""

    id: UUID
    name: str
    url: str
    enabled: bool
    has_credential: bool
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class ImportedTool:
    """Resultado da importação de uma ferramenta externa (decisão 8)."""

    tool_id: UUID
    name: str
    external_name: str
    permission: str


@dataclass(frozen=True)
class ConnectorConnection:
    """Conexão resolvida para o runner de execução (passo 5).

    Attributes:
        url: Endpoint Streamable HTTP normalizado.
        bearer: Credencial descriptografada **in-memory** (``None`` =
            servidor sem auth); nunca logada/auditada (REQ-068/RNF-015).
        server_name: Nome do servidor (contexto de auditoria/mensagem).
    """

    url: str
    bearer: str | None
    server_name: str


@dataclass(frozen=True)
class ServerToolView:
    """Ferramenta importada de um servidor externo (visão da API)."""

    tool_id: UUID
    name: str
    external_name: str
    enabled: bool
    permission: str | None


class McpConnectorService:
    """CRUD + descoberta/importação de servidores MCP externos (REQ-065).

    Regras:
    - URL validada (http/https — V-07) no cadastro/edição;
    - credencial criptografada no vault (fail-closed sem chave — REQ-068);
      a API nunca a retorna após salva (``has_credential`` apenas);
    - importação classifica por annotation (decisão 8) e preserva grants
      já ajustados pelo dono (reimportação não sobrescreve);
    - toda alteração é auditada sem segredos (``mcp_server_*``,
      ``mcp_tools_imported``).
    """

    def __init__(
        self,
        pool: DatabasePool,
        servers: McpServerRepository,
        tools: ToolRepository,
        permissions: ToolPermissionRepository,
        vault: McpVault,
        audit: AuditLogRepository,
        transport: httpx2.AsyncBaseTransport | None = None,
    ) -> None:
        self._pool = pool
        self._servers = servers
        self._tools = tools
        self._permissions = permissions
        self._vault = vault
        self._audit = audit
        # Seam de transporte HTTP (testes: ASGITransport contra um servidor
        # MCP mock in-process); ``None`` usa a rede real (produção).
        self._transport = transport

    async def create_server(
        self,
        name: str,
        url: str,
        credential: str | None = None,
        *,
        actor: str = "user",
    ) -> McpServerSummary:
        """Cadastra um servidor externo (ação explícita do dono — RN-029).

        Raises:
            McpConnectorError: URL inválida (V-07) ou vault indisponível
                com credencial informada (fail-closed — REQ-068).
            ConflictError: nome já em uso (``UNIQUE``).
        """
        clean_name = name.strip()
        if not clean_name:
            raise McpConnectorError(
                "Nome do servidor MCP é obrigatório.", code="invalid_name"
            )
        normalized = validate_connector_url(url)
        encrypted = self._encrypt_credential(credential)
        try:
            async with self._pool.transaction() as conn:
                server = await self._servers.create(
                    conn,
                    name=clean_name,
                    url=normalized.url,
                    credential_encrypted=encrypted,
                )
                await self._audit.record(
                    actor=actor,
                    action="mcp_server_created",
                    target=str(server.id),
                    payload={"name": clean_name, "url": normalized.url},
                    conn=conn,
                )
        except asyncpg.UniqueViolationError as exc:
            raise ConflictError(
                f"Já existe um servidor MCP com o nome '{clean_name}'.",
                code="mcp_server_name_taken",
            ) from exc
        logger.info("mcp_server_created", server_id=str(server.id))
        return self._summary(server)

    async def list_servers(self) -> list[McpServerSummary]:
        """Lista servidores externos (sem credencial — RNF-015)."""
        return [self._summary(s) for s in await self._servers.list_all()]

    async def get_server(self, server_id: UUID) -> McpServer:
        """Busca servidor; inexistente → ``NotFoundError`` (404)."""
        server = await self._servers.find_by_id(server_id)
        if server is None:
            raise NotFoundError(
                "Servidor MCP não encontrado.", code="mcp_server_not_found"
            )
        return server

    async def update_server(
        self,
        server_id: UUID,
        *,
        url: str | None = None,
        credential: str | None | object = UNSET,
        enabled: bool | None = None,
        actor: str = "user",
    ) -> McpServerSummary:
        """Atualização parcial (apenas campos informados; auditada).

        ``credential=None`` explícito remove a credencial (servidor passa
        a sem auth); string criptografa no vault.
        """
        await self.get_server(server_id)  # 404 quando inexistente
        new_url: str | _Unset = UNSET
        new_credential: str | None | _Unset = UNSET
        new_enabled: bool | _Unset = UNSET
        changes: dict[str, object] = {}
        if url is not None:
            normalized = validate_connector_url(url)
            new_url = normalized.url
            changes["url"] = normalized.url
        if credential is not UNSET:
            new_credential = (
                None
                if credential is None
                else self._encrypt_credential(str(credential))
            )
            changes["credential_changed"] = True
        if enabled is not None:
            new_enabled = enabled
            changes["enabled"] = enabled
        if (
            isinstance(new_url, _Unset)
            and isinstance(new_credential, _Unset)
            and isinstance(new_enabled, _Unset)
        ):
            raise McpConnectorError(
                "Nenhum campo informado para atualização.", code="no_changes"
            )
        async with self._pool.transaction() as conn:
            updated = await self._servers.update(
                conn,
                server_id,
                url=new_url,
                credential_encrypted=new_credential,
                enabled=new_enabled,
            )
            await self._audit.record(
                actor=actor,
                action="mcp_server_updated",
                target=str(server_id),
                payload=changes,
                conn=conn,
            )
        assert updated is not None  # linha existiu (get_server acima)
        logger.info("mcp_server_updated", server_id=str(server_id))
        return self._summary(updated)

    async def delete_server(self, server_id: UUID, *, actor: str = "user") -> None:
        """Remove o servidor; ferramentas/grants/execuções cascateiam
        (V014 — decisão 8). Auditado antes da remoção."""
        server = await self.get_server(server_id)
        async with self._pool.transaction() as conn:
            await self._audit.record(
                actor=actor,
                action="mcp_server_deleted",
                target=str(server_id),
                payload={"name": server.name},
                conn=conn,
            )
            await self._servers.delete(conn, server_id)
        logger.info("mcp_server_deleted", server_id=str(server_id))

    async def test_connection(self, server_id: UUID) -> list[str]:
        """Testa conexão + listagem de ferramentas (descoberta real).

        Returns:
            Nomes das ferramentas ofertadas pelo servidor.

        Raises:
            McpConnectorError: servidor inatingível/falha de handshake.
        """
        server = await self.get_server(server_id)
        tools = await self._discover(server)
        await self._audit.record(
            actor="user",
            action="mcp_server_connection_tested",
            target=str(server_id),
            payload={"tool_count": len(tools)},
        )
        return [tool.name for tool in tools]

    async def import_tools(self, server_id: UUID) -> list[ImportedTool]:
        """Descobre e importa as ferramentas do servidor (decisão 8).

        Cada ferramenta vira ``tools.name = <server_slug>__<tool>`` com
        ``external_name``/``mcp_server_id`` (V014) e grant global:
        ``read_only_hint`` → ``CONDICIONADA``; demais → ``PROTEGIDA``.
        Reimportação atualiza descrições e **preserva** grants já
        ajustados pelo dono. Auditada como ``mcp_tools_imported`` (sem
        segredos).

        Raises:
            ConflictError: colisão de nome composto com outro servidor.
            McpConnectorError: falha de descoberta.
        """
        server = await self.get_server(server_id)
        discovered = await self._discover(server)
        imported: list[ImportedTool] = []
        async with self._pool.transaction() as conn:
            for tool in discovered:
                internal_name = mcp_tool_name(server.name, tool.name)
                tool_id = await self._upsert_tool(conn, server, tool, internal_name)
                permission = "CONDICIONADA" if tool.read_only else "PROTEGIDA"
                existing = await self._permissions.find(tool_id, None, conn=conn)
                if existing is None:
                    grant = await self._permissions.upsert(
                        tool_id,
                        None,
                        permission,
                        conn=conn,
                    )
                    permission = grant.permission
                else:
                    # Grant já existe: preserva o ajuste do dono (V-09) e
                    # reporta o nível persistido, não a classificação.
                    permission = existing.permission
                imported.append(
                    ImportedTool(
                        tool_id=tool_id,
                        name=internal_name,
                        external_name=tool.name,
                        permission=permission,
                    )
                )
            await self._audit.record(
                actor="user",
                action="mcp_tools_imported",
                target=str(server_id),
                payload={
                    "count": len(imported),
                    "tools": [item.name for item in imported],
                },
                conn=conn,
            )
        logger.info("mcp_tools_imported", server_id=str(server_id), count=len(imported))
        return imported

    async def connection_for(self, server_id: UUID) -> ConnectorConnection:
        """Resolve a conexão (url + bearer descriptografado) para execução.

        Usado pelo runner ``external_tool_call`` (passo 5) e pela chamada
        manual de ferramenta; o bearer existe apenas in-memory (REQ-068).
        """
        server = await self.get_server(server_id)
        bearer: str | None = None
        if server.credential_encrypted is not None:
            bearer = self._vault.decrypt(server.credential_encrypted)
        return ConnectorConnection(
            url=server.url, bearer=bearer, server_name=server.name
        )

    async def call_tool(
        self,
        connection: ConnectorConnection,
        tool_name: str,
        arguments: dict[str, Any] | None,
        *,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    ) -> ConnectorCallResult:
        """Chama uma ferramenta externa na conexão resolvida (passo 5).

        O bearer existe apenas in-memory (``connection.bearer``) e é
        informado a ``redact`` como segredo conhecido — defesa em
        profundidade contra vazamento em texto livre (RNF-015/AC-081).
        ``self._transport`` é o seam de testes (mock in-process);
        produção usa ``None`` (rede real).

        Raises:
            McpConnectorError: falha de conexão/handshake/timeout
                (erro remoto de ferramenta vira ``ok=False``, não
                exceção — ver :func:`call_connector_tool`).
        """
        known_secrets = (connection.bearer,) if connection.bearer else ()
        return await call_connector_tool(
            connection.url,
            tool_name,
            arguments,
            bearer=connection.bearer,
            timeout_seconds=timeout_seconds,
            transport=self._transport,
            secrets_to_hide=known_secrets,
        )

    async def server_tools(self, server_id: UUID) -> list[ServerToolView]:
        """Ferramentas importadas do servidor + grant global atual.

        ``permission`` é ``None`` quando o grant foi revogado (a
        ferramenta continua na allowlist até o servidor ser removido —
        o cascade da V014 cuida disso; RN-001).
        """
        server = await self.get_server(server_id)
        rows = await self._tools.list_mcp_tools(server.id)
        result: list[ServerToolView] = []
        for tool, external_name in rows:
            grant = await self._permissions.find(tool.id, None)
            result.append(
                ServerToolView(
                    tool_id=tool.id,
                    name=tool.name,
                    external_name=external_name or tool.name,
                    enabled=tool.enabled,
                    permission=grant.permission if grant is not None else None,
                )
            )
        return result

    async def _discover(self, server: McpServer) -> list[DiscoveredTool]:
        """Descoberta com a credencial descriptografada in-memory."""
        bearer: str | None = None
        if server.credential_encrypted is not None:
            bearer = self._vault.decrypt(server.credential_encrypted)
        return await discover_tools(
            server.url, bearer=bearer, transport=self._transport
        )

    def _encrypt_credential(self, credential: str | None) -> str | None:
        """Criptografa a credencial informada (``None``/vazia → ``None``).

        Raises:
            McpConnectorError: credencial informada sem vault disponível
                (fail-closed — REQ-068).
        """
        if credential is None or not credential.strip():
            return None
        try:
            return self._vault.encrypt(credential.strip())
        except McpVaultError as exc:
            raise McpConnectorError(
                f"Credencial não pode ser salva: {exc}",
                code="mcp_vault_unavailable",
            ) from exc

    def _summary(self, server: McpServer) -> McpServerSummary:
        return McpServerSummary(
            id=server.id,
            name=server.name,
            url=server.url,
            enabled=server.enabled,
            has_credential=server.credential_encrypted is not None,
            created_at=server.created_at,
            updated_at=server.updated_at,
        )

    async def _upsert_tool(
        self,
        conn: asyncpg.Connection,
        server: McpServer,
        tool: DiscoveredTool,
        internal_name: str,
    ) -> UUID:
        """Insere/atualiza a ferramenta importada; retorna o ``tool_id``.

        Raises:
            ConflictError: nome composto já pertence a outro servidor
                (dois servidores com o mesmo slug — renomear um deles).
        """
        origin = await self._tools.find_with_origin(conn, internal_name)
        if origin is not None:
            tool_id, owner_server_id = origin
            if owner_server_id is not None and owner_server_id != server.id:
                raise ConflictError(
                    f"A ferramenta '{internal_name}' já pertence a outro "
                    "servidor MCP; renomeie um dos servidores.",
                    code="mcp_tool_name_conflict",
                )
            await self._tools.update_description(conn, tool_id, tool.description)
            return tool_id
        created = await self._tools.create(
            conn,
            name=internal_name,
            description=tool.description,
            mcp_server_id=server.id,
            external_name=tool.name,
        )
        return created.id
