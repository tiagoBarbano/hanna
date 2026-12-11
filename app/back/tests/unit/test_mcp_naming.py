"""Testes unitários da convenção de nomes ``server__tool`` (decisão 8).

Cobre a sanitização de slug (lower-ascii), a preservação de nomes de
ferramenta típicos e a composição ``<server_slug>__<tool_name>`` com
nomes distintos para servidores distintos (evita colisão na ``UNIQUE``).

# SDD: REQ-066, RN-027
"""

from hanna.features.mcp.naming import (
    SEPARATOR,
    mcp_tool_name,
    slugify,
    tool_slug,
)


class TestSlugify:
    """Slug do servidor: lower-ascii, runs viram ``-``, fallback estável."""

    def test_lowercases_and_dashes_spaces(self) -> None:
        assert slugify("Meu Servidor") == "meu-servidor"

    def test_strips_accents(self) -> None:
        assert slugify("Ação GitHub") == "acao-github"

    def test_collapses_runs_to_single_dash(self) -> None:
        assert slugify("a___b") == "a-b"

    def test_strips_leading_trailing_dashes(self) -> None:
        assert slugify("--github--") == "github"

    def test_empty_falls_back_to_server(self) -> None:
        assert slugify("   ") == "server"
        assert slugify("!!!") == "server"


class TestToolSlug:
    """Parte da ferramenta: preserva ``_``/``-`` (nomes MCP típicos)."""

    def test_preserves_underscore(self) -> None:
        assert tool_slug("get_x") == "get_x"

    def test_lowercases(self) -> None:
        assert tool_slug("ListItems") == "listitems"

    def test_replaces_invalid_with_dash(self) -> None:
        assert tool_slug("get x!") == "get-x"

    def test_strips_leading_trailing_separators(self) -> None:
        assert tool_slug("_get_x_") == "get_x"
        assert tool_slug("-list-") == "list"

    def test_empty_falls_back_to_tool(self) -> None:
        assert tool_slug("___") == "tool"


class TestMcpToolName:
    """Composição ``<server_slug>__<tool_slug>`` e unicidade entre servidores."""

    def test_composes_server_and_tool(self) -> None:
        assert mcp_tool_name("srv1", "get_x") == "srv1__get_x"

    def test_separator_is_double_underscore(self) -> None:
        assert SEPARATOR == "__"
        assert mcp_tool_name("github", "list").startswith("github__")

    def test_distinct_servers_produce_distinct_names(self) -> None:
        # Dois servidores importando a mesma ferramenta → nomes distintos.
        assert mcp_tool_name("srv1", "get_x") != mcp_tool_name("srv2", "get_x")

    def test_slugs_special_chars_in_server_name(self) -> None:
        assert mcp_tool_name("Meu Servidor", "list-itens") == "meu-servidor__list-itens"
