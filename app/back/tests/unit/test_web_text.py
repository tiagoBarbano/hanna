"""Testes do extrator de texto visível (plano passo 1).

SDD: REQ-037, AC-052
"""

from hanna.integrations.web_text import extract_visible_text


class TestExtractVisibleText:
    def test_strips_script_and_style_blocks(self) -> None:
        html = (
            "<html><head>"
            "<script>var x = '<nao visivel>'; alert('trap');</script>"
            "<style>body { color: red; }</style>"
            "</head><body><p>Dolar hoje: 5,42</p></body></html>"
        )
        text = extract_visible_text(html)
        assert "Dolar hoje: 5,42" in text
        assert "nao visivel" not in text
        assert "alert" not in text
        assert "color" not in text

    def test_removes_tags_keeps_visible_text(self) -> None:
        html = (
            "<div><h1>Título</h1>"
            "<p>Parágrafo com <strong>negrito</strong>.</p></div>"
        )
        text = extract_visible_text(html)
        assert "Título" in text
        assert "Parágrafo" in text
        assert "negrito" in text
        assert "<" not in text

    def test_removes_comments(self) -> None:
        html = "<!-- comentário oculto -->Visível<!-- outro -->"
        text = extract_visible_text(html)
        assert text == "Visível"

    def test_unescapes_entities(self) -> None:
        html = "<p>5 &lt; 6 &amp; 7 &gt; 4</p>"
        assert extract_visible_text(html) == "5 < 6 & 7 > 4"

    def test_normalizes_whitespace_and_blank_lines(self) -> None:
        html = "<p>  linha um  \n\n\n\n  linha dois\t\t com tab </p>"
        text = extract_visible_text(html)
        assert text == "linha um\n\nlinha dois com tab"

    def test_multiline_script_with_nested_quotes(self) -> None:
        html = (
            "<body><script>\nif (a) { b('</script>'); }\n</script>"
            "<p>depois</p></body>"
        )
        text = extract_visible_text(html)
        assert "depois" in text

    def test_empty_and_plain_input(self) -> None:
        assert extract_visible_text("") == ""
        assert extract_visible_text("   \n  ") == ""
