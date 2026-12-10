# SDD: REQ-036, REQ-037, AC-052
"""Extração de texto visível de HTML — apenas recursos padrão (QO-016).

A limpeza é deliberadamente simples (comentários, blocos ``script``/
``style``, tags, entidades e espaços) porque o texto alimenta apenas a
inferência local de resumo; qualidade insuficiente motivaria avaliação de
biblioteca como evolução futura (analysis §2, Alternativa C).
"""

import html
import re

_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_SCRIPT_STYLE_RE = re.compile(
    r"<(script|style)\b[^>]*>.*?</\1\s*>", re.IGNORECASE | re.DOTALL
)
_TAG_RE = re.compile(r"<[^>]+>")
_HORIZONTAL_WS_RE = re.compile(r"[ \t\r\f\v]+")
_BLANK_LINES_RE = re.compile(r"\n{3,}")


def extract_visible_text(markup: str) -> str:
    """Extrai o texto visível de um fragmento/página HTML.

    Remove comentários e blocos ``script``/``style`` inteiros, substitui
    tags por espaço, desescapa entidades e normaliza espaços em branco
    (linhas sem espaços nas bordas; no máximo uma linha em branco entre
    blocos). Retorna string sem espaços nas extremidades.
    """
    text = _COMMENT_RE.sub(" ", markup)
    text = _SCRIPT_STYLE_RE.sub(" ", text)
    text = _TAG_RE.sub(" ", text)
    text = html.unescape(text)
    text = _HORIZONTAL_WS_RE.sub(" ", text)
    lines = (line.strip() for line in text.split("\n"))
    text = "\n".join(lines)
    return _BLANK_LINES_RE.sub("\n\n", text).strip()