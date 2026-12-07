"""Testes do splitter de SQL usado pelo runner de migrations (V001–V009).

O asyncpg não aceita múltiplos comandos em prepared statements; cada
arquivo ``.sql`` é dividido em statements individuais antes da execução.
"""

from hanna.migrations.sqlsplit import split_sql_statements


def test_empty_script_yields_no_statements() -> None:
    """Script vazio (ou só brancos) não produz statements."""
    assert split_sql_statements("") == []
    assert split_sql_statements("   \n\t ") == []


def test_simple_statements_are_split_and_trimmed() -> None:
    """Statements simples são divididos no ``;`` e recebidos sem ele."""
    result = split_sql_statements(
        "CREATE TABLE a (id int);\nCREATE TABLE b (id int);\n"
    )
    assert result == ["CREATE TABLE a (id int)", "CREATE TABLE b (id int)"]


def test_trailing_statement_without_semicolon_is_kept() -> None:
    """Statement final sem ``;`` ainda é incluído (tail não descartado)."""
    result = split_sql_statements("SELECT 1; SELECT 2")
    assert result == ["SELECT 1", "SELECT 2"]


def test_line_comments_are_ignored() -> None:
    """Comentários de linha ``--`` não interferem na divisão."""
    sql = (
        "-- cabeçalho do arquivo\n"
        "CREATE EXTENSION vector;  -- comentário na linha\n"
        "-- só comentário\n"
        "SELECT 1;\n"
    )
    assert split_sql_statements(sql) == ["CREATE EXTENSION vector", "SELECT 1"]


def test_semicolon_inside_single_quotes_is_not_a_separator() -> None:
    """``;`` dentro de string entre aspas simples não divide o statement."""
    sql = "INSERT INTO t (v) VALUES ('a;b'); SELECT 1;"
    assert split_sql_statements(sql) == [
        "INSERT INTO t (v) VALUES ('a;b')",
        "SELECT 1",
    ]


def test_multiline_string_with_comment_like_content() -> None:
    """Conteúdo parecido com comentário dentro de string é preservado."""
    sql = "INSERT INTO t (v) VALUES ('-- não sou comentário'); SELECT 2;"
    assert split_sql_statements(sql) == [
        "INSERT INTO t (v) VALUES ('-- não sou comentário')",
        "SELECT 2",
    ]


def test_empty_statements_between_semicolons_are_dropped() -> None:
    """``;;`` e statements vazios não geram entradas vazias."""
    assert split_sql_statements("SELECT 1;; ; SELECT 2;") == ["SELECT 1", "SELECT 2"]
