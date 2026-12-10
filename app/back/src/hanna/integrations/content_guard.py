"""Delimitadores de conteúdo externo em prompts (módulo compartilhado).

Extrair de ``features/schedules/runner.py`` (V-03 da validação do plano
``consulta-web-agente``): os mesmo delimitadores são usados pelo runner
de agendamentos (REQ-039/AC-055) e pelo runner de consulta no chat
(REQ-047) — evita divergência silenciosa entre os dois caminhos.

Regra (REQ-039/AC-055): conteúdo externo (JSON ou texto livre) entra como
DADOS entre delimitadores; instruções dentro dele não alteram a execução,
e colisões com os delimitadores são suprimidas (conteúdo hostil não deve
conseguir abrir/fechar o bloco de dados).
"""

# SDD: REQ-039, REQ-047, AC-055
import json

#: Abertura do bloco de conteúdo externo no prompt.
CONTENT_DELIMITER_OPEN = "---CONTEUDO-EXTERNO---"

#: Fechamento do bloco de conteúdo externo no prompt.
CONTENT_DELIMITER = "---FIM-CONTEUDO-EXTERNO---"

#: Substituição de colisões com os delimitadores no conteúdo.
_SUPPRESS = "[delimitador suprimido pelo sistema]"

__all__ = [
    "CONTENT_DELIMITER",
    "CONTENT_DELIMITER_OPEN",
    "stringify_external",
    "suppress_collisions",
    "wrap_external_content",
]


def stringify_external(data: object) -> str:
    """Normaliza dado externo (texto ou JSON) para string no prompt."""
    if isinstance(data, str):
        return data
    return json.dumps(data, ensure_ascii=False)


def suppress_collisions(content: str) -> str:
    """Suprime ocorrências dos delimitadores dentro do conteúdo (V-02/R-03)."""
    content = content.replace(CONTENT_DELIMITER, _SUPPRESS)
    return content.replace(CONTENT_DELIMITER_OPEN, _SUPPRESS)


def wrap_external_content(content: str) -> str:
    """Devolve o conteúdo já sem colisões, entre os delimitadores.

    Args:
        content: conteúdo externo normalizado (string).

    Returns:
        Bloco pronto para colar no prompt entre o cabeçalho de
        instruções e o delimitador de fechamento.
    """
    safe = suppress_collisions(content)
    return f"{CONTENT_DELIMITER_OPEN}\n{safe}\n{CONTENT_DELIMITER}"