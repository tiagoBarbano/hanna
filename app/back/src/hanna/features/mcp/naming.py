"""Convenção de nomes das ferramentas MCP importadas (decisão 8 do plano).

``tools.name`` interno segue ``<server_slug>__<tool_name>`` (a ``UNIQUE``
de ``tools.name`` é preservada; o nome original ofertado pelo servidor é
preservado em ``tools.external_name``). O slug do servidor é sanitizado
para lower-ascii; a remoção de um servidor cascateia as ferramentas
(``mcp_server_id`` com ``ON DELETE CASCADE`` — V014).

# SDD: REQ-066, RN-027
"""

import re
import unicodedata

#: Separador entre o slug do servidor e o nome da ferramenta.
SEPARATOR = "__"

#: Runs de caracteres fora de ``[a-z0-9]`` viram um único ``-`` (slug).
_SLUG_PATTERN = re.compile(r"[^a-z0-9]+")

#: Nomes de ferramenta MCP típicos usam ``[A-Za-z0-9_-]``; preservamos
#: ``_``/``-`` internos e normalizamos o restante.
_TOOL_PATTERN = re.compile(r"[^a-z0-9_-]+")


def slugify(value: str) -> str:
    """Sanitiza um nome de servidor para slug lower-ascii.

    Normaliza unicódigo (NFKD → ascii), converte runs de caracteres não
    alfanuméricos em um único ``-`` e aplica lowercase. Entradas vazias ou
    sem conteúdo alfanumérico caem em ``"server"``.

    Args:
        value: Nome do servidor MCP externo (``mcp_servers.name``).

    Returns:
        Slug seguro para compor ``tools.name``.
    """
    normalized = unicodedata.normalize("NFKD", value)
    ascii_value = normalized.encode("ascii", "ignore").decode("ascii")
    slug = _SLUG_PATTERN.sub("-", ascii_value.lower()).strip("-")
    return slug or "server"


def tool_slug(value: str) -> str:
    """Sanitiza o nome de uma ferramenta preservando ``_`` e ``-``.

    Nomes típicos de ferramenta MCP (``get_x``, ``list-items``) permanecem
    legíveis; caracteres fora de ``[a-z0-9_-]`` viram ``-``. Entradas sem
    conteúdo caem em ``"tool"``.

    Args:
        value: Nome da ferramenta ofertada pelo servidor externo.

    Returns:
        Parte de ferramenta segura para compor ``tools.name``.
    """
    slug = _TOOL_PATTERN.sub("-", value.lower()).strip("-_")
    return slug or "tool"


def mcp_tool_name(server_name: str, tool_name: str) -> str:
    """Compõe o ``tools.name`` interno: ``<server_slug>__<tool_slug>``.

    Dois servidores distintos produzem nomes distintos para a mesma
    ferramenta (``srv1__get_x`` / ``srv2__get_x``), evitando colisão na
    ``UNIQUE`` de ``tools.name``. O nome original da ferramenta é
    preservado em ``tools.external_name`` (não nesta composição).

    Args:
        server_name: Nome do servidor MCP externo.
        tool_name: Nome da ferramenta ofertada pelo servidor externo.

    Returns:
        Nome interno único composto.
    """
    return f"{slugify(server_name)}{SEPARATOR}{tool_slug(tool_name)}"
