"""Conectores MCP externos: validação de URL, descoberta e chamada.

Camada de transporte do cliente SDK oficial (``mcp`` v2) contra servidores
MCP externos (REQ-065): cada operação abre uma sessão Streamable HTTP
(:func:`streamable_http_client` + ``ClientSession``) com bearer opcional
via ``httpx2.AsyncClient`` (V-01 — a v2 usa ``httpx2``, não ``httpx``).

Validação de URL (V-07): esquema restrito a ``http``/``https``, sem
credenciais (``user:pass@``) nem fragmento, host obrigatório e canônico em
minúsculas; **sem allowlist de hosts nem checagem de IP** — justificado
por single-user local + cadastro explícito do dono (RN-029), diferente
da guarda SSRF de sites permitidos (``integrations/ssrf.py``, que exige
``https://`` + porta 443 e serve a outro produto). O guia Figma local
(``http://127.0.0.1:3845/mcp`` — decisão 3/V-05) exige http + porta.

A descoberta/importação classifica ferramentas por annotation (decisão 8):
``read_only_hint=true`` → grant ``CONDICIONADA``; demais → ``PROTEGIDA``
(ajustável pelo dono via ``PATCH /api/v1/tools/{id}/permission`` — V-09).
Na API Python v2 os annotations são snake_case (V-08).

Sanitização de schema (tabela de riscos §5 — padrão Nod):
``sanitize_input_schema`` remove ``pattern``/``patternProperties`` antes
de qualquer validação local do schema importado, reduzindo a superfície
de injeção via servidor externo malicioso.

# SDD: REQ-065, REQ-066, REQ-068, RN-027, RN-029, AC-079, AC-083
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

import httpx2
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp_types import CallToolResult

from hanna.features.mcp.vault import redact
from hanna.shared.exceptions import DomainError
from hanna.shared.logging import get_logger

logger = get_logger(__name__)

#: Timeout padrão (s) das operações de conector (descoberta/chamada).
DEFAULT_TIMEOUT_SECONDS = 30.0

#: Chaves removidas do schema importado antes de uso local (padrão Nod).
_SCHEMA_STRIP_KEYS = frozenset({"pattern", "patternProperties"})


class McpConnectorError(DomainError):
    """Falha de conector MCP com mensagem segura para o cliente (422).

    Usada para URL inválida (V-07 — recusa com mensagem clara), servidor
    inatingível, handshake falho e erro remoto de ferramenta.
    """

    status_code = 422


@dataclass(frozen=True)
class NormalizedConnectorUrl:
    """URL de conector normalizada (esquema, host e forma canônica)."""

    url: str
    host: str
    scheme: str


@dataclass(frozen=True)
class DiscoveredTool:
    """Ferramenta ofertada por um servidor externo na descoberta.

    Attributes:
        name: Nome original ofertado pelo servidor (``tools.external_name``).
        description: Descrição ofertada (``tools.description``).
        input_schema: Schema JSON-Schema **sanitizado** (sem
            ``pattern``/``patternProperties`` — padrão Nod).
        read_only: ``True`` quando ``annotations.read_only_hint`` é
            ``True`` (na v2 snake_case — V-08); base da classificação do
            grant na importação (decisão 8).
    """

    name: str
    description: str
    input_schema: dict[str, Any]
    read_only: bool


@dataclass(frozen=True)
class ConnectorCallResult:
    """Resultado de uma chamada de ferramenta externa.

    Attributes:
        ok: ``True`` quando a chamada retornou sem erro remoto.
        text: Conteúdo textual (resultado ou mensagem de erro) já com
            segredos conhecidos redigidos (defesa em profundidade —
            RNF-015/AC-081).
    """

    ok: bool
    text: str


def validate_connector_url(raw: str) -> NormalizedConnectorUrl:
    """Valida e normaliza a URL de um servidor MCP externo (V-07).

    Regras (espelho estrito de ``integrations/ssrf.normalize_url``, com
    esquema ``http``/``https`` e portas livres — o guia Figma local usa
    ``http://127.0.0.1:3845/mcp``):

    - esquema somente ``http`` ou ``https``;
    - sem credenciais (``user:pass@``) e sem fragmento;
    - host obrigatório, canônico em minúsculas, sem espaços;
    - path/query preservados como informados.

    Raises:
        McpConnectorError: violação qualquer (``invalid_url``) — o dono
            recebe mensagem clara e o cadastro não prossegue.
    """
    if not isinstance(raw, str) or not raw.strip():
        raise McpConnectorError(
            "URL do servidor MCP é obrigatória.", code="invalid_url"
        )
    raw = raw.strip()
    if "://" not in raw:
        raise McpConnectorError(
            "URL do servidor MCP deve começar com http:// ou https://.",
            code="invalid_url",
        )
    scheme, _, rest = raw.partition("://")
    scheme = scheme.lower()
    if scheme not in ("http", "https"):
        raise McpConnectorError(
            f"Esquema '{scheme}' não é aceito; use http:// ou https:// (V-07).",
            code="invalid_url",
        )
    if "#" in raw:
        raise McpConnectorError(
            "Fragmento (#) não é aceito na URL do servidor MCP.",
            code="invalid_url",
        )
    try:
        parsed = urlparse(raw)
    except ValueError as exc:
        raise McpConnectorError(f"URL malformada: {exc}", code="invalid_url") from exc
    if not parsed.netloc:
        raise McpConnectorError(
            "Host ausente na URL do servidor MCP.", code="invalid_url"
        )
    if "@" in parsed.netloc:
        raise McpConnectorError(
            "Credenciais (user:pass@) não são aceitas na URL; informe a "
            "credencial no campo próprio (criptografada — REQ-068).",
            code="invalid_url",
        )
    try:
        parsed.port  # noqa: B018 — valida a porta (lança ValueError se inválida)
    except ValueError as exc:
        raise McpConnectorError(
            f"Porta inválida na URL: {exc}", code="invalid_url"
        ) from exc
    host = parsed.hostname
    if not host:
        raise McpConnectorError(
            "Host ausente na URL do servidor MCP.", code="invalid_url"
        )
    host = host.lower()
    if any(char.isspace() for char in host):
        raise McpConnectorError("Host com espaços não é aceito.", code="invalid_url")
    normalized_host = f"[{host}]" if ":" in host else host
    port_part = f":{parsed.port}" if parsed.port is not None else ""
    query = f"?{parsed.query}" if parsed.query else ""
    url = f"{scheme}://{normalized_host}{port_part}{parsed.path}{query}"
    return NormalizedConnectorUrl(url=url, host=host, scheme=scheme)


def sanitize_input_schema(schema: object) -> dict[str, Any]:
    """Remove ``pattern``/``patternProperties`` recursivamente (padrão Nod).

    Defesa contra schema hostil de servidor externo malicioso (§5 da
    tabela de riscos): chaves de expressão regular não são confiadas para
    validação local. Estruturas não-dicionário são devolvidas como estão.
    """
    if not isinstance(schema, dict):
        return {}
    sanitized: dict[str, Any] = {}
    for key, value in schema.items():
        if key in _SCHEMA_STRIP_KEYS:
            continue
        if isinstance(value, dict):
            sanitized[key] = sanitize_input_schema(value)
        elif isinstance(value, list):
            sanitized[key] = [sanitize_input_schema(item) for item in value]
        else:
            sanitized[key] = value
    return sanitized


async def discover_tools(
    url: str,
    *,
    bearer: str | None = None,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    transport: httpx2.AsyncBaseTransport | None = None,
) -> list[DiscoveredTool]:
    """Descobre as ferramentas ofertadas por um servidor MCP externo.

    Args:
        url: Endpoint Streamable HTTP do servidor.
        bearer: Token bearer opcional (descriptografado in-memory pelo
            chamador — o vault nunca expõe o valor em repouso/log).
        timeout_seconds: Timeout da operação.
        transport: Seam de transporte HTTP para testes (ex.:
            ``httpx2.ASGITransport``); ``None`` usa a rede real.

    Raises:
        McpConnectorError: falha de conexão/handshake/listagem.
    """
    headers = {"Authorization": f"Bearer {bearer}"} if bearer else {}
    try:
        async with (
            _client(
                headers=headers,
                timeout_seconds=timeout_seconds,
                transport=transport,
            ) as client,
            streamable_http_client(url, http_client=client) as (
                read_stream,
                write_stream,
            ),
            ClientSession(read_stream, write_stream) as session,
        ):
            await session.initialize()
            result = await session.list_tools()
    except McpConnectorError:
        raise
    except Exception as exc:
        raise _connection_error(url, exc) from exc
    tools: list[DiscoveredTool] = []
    for tool in result.tools:
        annotations = tool.annotations
        read_only = bool(getattr(annotations, "read_only_hint", False))
        tools.append(
            DiscoveredTool(
                name=tool.name,
                description=tool.description or "",
                input_schema=sanitize_input_schema(tool.input_schema),
                read_only=read_only,
            )
        )
    return tools


async def call_connector_tool(
    url: str,
    tool_name: str,
    arguments: dict[str, Any] | None,
    *,
    bearer: str | None = None,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    transport: httpx2.AsyncBaseTransport | None = None,
    secrets_to_hide: Sequence[str] = (),
) -> ConnectorCallResult:
    """Chama uma ferramenta em um servidor MCP externo.

    Resultados e mensagens de erro passam por :func:`redact` com os
    segredos conhecidos do chamador (credencial do servidor) — defesa em
    profundidade contra vazamento em texto livre (RNF-015/AC-081).

    Raises:
        McpConnectorError: falha de conexão/handshake (erro remoto de
            ferramenta vira ``ConnectorCallResult(ok=False)``, não exceção).
    """
    headers = {"Authorization": f"Bearer {bearer}"} if bearer else {}
    try:
        async with (
            _client(
                headers=headers,
                timeout_seconds=timeout_seconds,
                transport=transport,
            ) as client,
            streamable_http_client(url, http_client=client) as (
                read_stream,
                write_stream,
            ),
            ClientSession(read_stream, write_stream) as session,
        ):
            await session.initialize()
            result = await session.call_tool(tool_name, arguments)
    except McpConnectorError:
        raise
    except Exception as exc:
        raise _connection_error(url, exc) from exc

    if isinstance(result, CallToolResult) and result.is_error:
        text = _result_text(result) or f"Ferramenta '{tool_name}' reportou erro."
        return ConnectorCallResult(ok=False, text=redact(text, secrets_to_hide))
    text = _result_text(result)
    return ConnectorCallResult(
        ok=True, text=redact(text or "(sem conteúdo)", secrets_to_hide)
    )


def _client(
    *,
    headers: dict[str, str],
    timeout_seconds: float,
    transport: httpx2.AsyncBaseTransport | None,
) -> httpx2.AsyncClient:
    """Cliente httpx2 com o bearer e o timeout da operação (V-01)."""
    return httpx2.AsyncClient(
        headers=headers,
        timeout=httpx2.Timeout(timeout_seconds),
        transport=transport,
    )


def _connection_error(url: str, exc: Exception) -> McpConnectorError:
    """Erro de conexão com mensagem segura (sem stack/segredos)."""
    logger.warning("mcp_connector_connection_failed", url=url, error=type(exc).__name__)
    return McpConnectorError(
        f"Não foi possível conectar ao servidor MCP em {url}: {type(exc).__name__}.",
        code="connector_unreachable",
    )


def _result_text(result: object) -> str:
    """Concatena os blocos de texto de um resultado de ferramenta."""
    blocks = getattr(result, "content", None)
    if not isinstance(blocks, list):
        return ""
    texts = [
        str(getattr(block, "text", ""))
        for block in blocks
        if getattr(block, "type", None) == "text"
    ]
    return "\n".join(text for text in texts if text)
