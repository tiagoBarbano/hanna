"""Divisão de SQL em statements individuais.

O driver asyncpg (via dialect SQLAlchemy) não aceita múltiplos comandos em
prepared statements; por isso cada arquivo ``.sql`` de migration é dividido
em statements e executados um a um.

O splitter é intencionalmente simples: trata comentários de linha ``--`` e
strings entre aspas simples (sem escapes embutidos, não usados no SQL do
MVP). Sem suporte a dollar-quoting — os SQLs do projeto não o utilizam.
"""


def split_sql_statements(sql: str) -> list[str]:
    """Divide um script SQL em statements individuais.

    Args:
        sql: Texto completo do script SQL.

    Returns:
        Lista de statements sem o ``;`` final e sem vazios.
    """
    statements: list[str] = []
    buffer: list[str] = []
    in_line_comment = False
    in_single_quote = False
    index = 0
    while index < len(sql):
        char = sql[index]
        if in_line_comment:
            if char == "\n":
                in_line_comment = False
                buffer.append(char)
            index += 1
            continue
        if in_single_quote:
            buffer.append(char)
            if char == "'":
                in_single_quote = False
            index += 1
            continue
        if char == "-" and sql.startswith("--", index):
            in_line_comment = True
            index += 2
            continue
        if char == "'":
            in_single_quote = True
            buffer.append(char)
            index += 1
            continue
        if char == ";":
            statement = "".join(buffer).strip()
            if statement:
                statements.append(statement)
            buffer = []
            index += 1
            continue
        buffer.append(char)
        index += 1
    tail = "".join(buffer).strip()
    if tail:
        statements.append(tail)
    return statements
