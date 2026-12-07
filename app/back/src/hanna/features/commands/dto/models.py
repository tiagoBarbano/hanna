"""DTOs Pydantic v2 — comandos locais em sandbox (plano §4.3)."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

CommandStatus = Literal["SUCCEEDED", "FAILED"]


class CommandExecuteRequest(BaseModel):
    """Corpo de execução de comando local (RNF-002, AC-025)."""

    command: str = Field(
        min_length=1,
        max_length=4000,
        description="Comando shell a executar no sandbox Docker.",
    )
    tool_id: UUID | None = Field(
        default=None,
        description=("Ferramenta alvo na allowlist (default: ``comando_local``)."),
    )
    approval_request_id: UUID | None = Field(
        default=None,
        description=(
            "Solicitação de aprovação por operação a revalidar na borda de "
            "uso (RN-003). Sem aprovação válida a execução é bloqueada (403)."
        ),
    )


class CommandExecuteResponse(BaseModel):
    """Resultado de uma execução de comando local (AC-018)."""

    execution_id: UUID = Field(description="Registro em ``tool_executions``.")
    status: CommandStatus = Field(description="Estado do registro de utilização.")
    output: str | None = Field(default=None, description="Saída capturada (stdout).")
    error: str | None = Field(
        default=None, description="Erro capturado (stderr), quando houve."
    )
    exit_code: int | None = Field(
        default=None, description="Código de saída do comando no sandbox."
    )
    timed_out: bool = Field(
        default=False, description="Se a execução excedeu o timeout obrigatório."
    )
